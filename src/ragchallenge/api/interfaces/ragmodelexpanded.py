"""Retrieval and citation validation for question answering."""
from ragchallenge.api.evidence import rerank, redundant, prompt_context, terms, weak_match
import re
from langchain_core.output_parsers import StrOutputParser
from ragchallenge.api.config import settings
from ragchallenge.api.llm import ModelUnavailableError

INSUFFICIENT = "I don't have enough information to answer that question based on the provided documents."

class QuestionAnsweringWithQueryExpansion:
    def __init__(self, model, prompt_template, knowledge_vector_database=None, question_generator=None,
                 additional_stores=None, store_name='default'):
        self.prompt_template = prompt_template
        self.model = model
        self.question_generator = question_generator
        self.knowledge_vector_database = knowledge_vector_database
        self.stores = [(store_name, knowledge_vector_database)] + (additional_stores or [])
        self.retrieval_chain = self.prompt_template | self.model | StrOutputParser()

    def expand_query(self, question):
        return self._expanded_queries(question)[0]

    def _expanded_queries(self, question):
        if not settings.rag_query_expansion:
            return [question], 'disabled'
        try:
            raw = self.question_generator.rephrase(question)
            if not isinstance(raw, list):
                raise ValueError('Invalid expansion output')
            queries, seen = [question], {question.strip().casefold()}
            for item in raw[:20]:
                if not isinstance(item, str):
                    continue
                item = re.sub(r'^\s*(?:[-*•]|\d+[.)])\s*', '', item).strip().strip('"')
                key = item.casefold()
                if not item.endswith('?') or len(item) > 500 or '\n' in item or key in seen:
                    continue
                queries.append(item)
                seen.add(key)
                if len(queries) > settings.rag_expansion_max_alternatives:
                    break
            return (queries, 'used') if len(queries) > 1 else ([question], 'no_valid_alternatives')
        except Exception:
            return [question], 'failed_original_only'

    def retrieve_documents(self, questions, k=1):
        return [d.page_content for q in questions for d in self.knowledge_vector_database.similarity_search(q, k=k)]

    def retrieve_evidence(self, question, *, trace=None):
        questions, expansion_status = self._expanded_queries(question)
        candidates = []
        for query in questions:
            for store_name, store in self.stores:
                for document, distance in store.similarity_search_with_score(query, k=settings.rag_top_k * 2):
                    candidates.append((document, float(distance), store_name))
        candidates.sort(key=lambda candidate: candidate[1])
        def page_key(document, store_name):
            meta = document.metadata
            if meta.get('file_type') == '.pdf' and meta.get('document_id') and meta.get('page') is not None:
                return store_name, meta.get('owner_id'), meta['document_id'], meta['page']
            return None
        anchored_pages = {page_key(doc, name) for doc, distance, name in candidates
                          if settings.rag_max_distance is None or distance <= settings.rag_max_distance}
        anchored_pages.discard(None)
        expanded, filtered = 0, 0
        sources, remaining = [], settings.rag_context_chars
        seen = set()
        duplicates = 0
        ranked = rerank(question, candidates)
        query_terms = terms(question)
        if trace is not None:
            trace.extend(dict(section=d.metadata.get('section'), distance=score, passage=d.page_content,
                              store=name, chunk_id=d.id) for d, score, name in ranked)
        for document, distance, store_name in ranked:
            page_context = False
            if settings.rag_max_distance is not None and distance > settings.rag_max_distance:
                if not settings.rag_pdf_page_context or page_key(document, store_name) not in anchored_pages:
                    filtered += 1
                    continue
                page_context = True
            # Preserve same-location table/context chunks. Only prune weak
            # cross-location additions that bring no new query terms.
            meta = document.metadata
            same_location = meta.get('document_id') and any(
                s['knowledge_base'] == store_name and
                all(s[k] == meta.get(k) for k in ('document_id', 'section', 'page'))
                for s in sources)
            same_document = [s for s in sources if meta.get('document_id') and
                             s['document_id'] == meta['document_id'] and s['knowledge_base'] == store_name]
            # A second file may contain a changed or conflicting policy using
            # the same terms. Do not prune it as repetition of the first file.
            covered = set().union(*(terms(s['passage']) for s in same_document)) if same_document and not same_location else None
            if weak_match(query_terms, document, distance, candidates[0][1], settings.rag_max_distance, covered):
                filtered += 1
                continue
            # Exact passage duplicates across stores or expansion queries need only one citation.
            identity = ' '.join(document.page_content.split()).casefold()
            if not identity or identity in seen or redundant(document, store_name, sources):
                duplicates += 1
                continue
            seen.add(identity)
            text = document.page_content.strip()[:remaining]
            if not text:
                continue
            meta = document.metadata
            expanded += int(page_context)
            sources.append(dict(citation_id=f'S{len(sources)+1}', document_id=meta.get('document_id'),
                filename=meta.get('source', 'Unknown'), chunk_id=str(document.id or meta.get('chunk_id', '')),
                page=meta.get('page'), section=meta.get('section'), passage=text, distance=float(distance),
                knowledge_base=store_name))
            remaining -= len(text)
            if remaining <= 0 or len(sources) >= settings.rag_top_k:
                break
        diagnostics = dict(status='retrieved' if sources else 'filtered_out' if candidates else 'no_candidates',
                           candidate_count=len(candidates), filtered_count=filtered, page_context_count=expanded,
                           duplicate_count=duplicates)
        return questions, expansion_status, sources, diagnostics

    def answer_question(self, question, model=None):
        questions, expansion_status, sources, diagnostics = self.retrieve_evidence(question)
        if not sources:
            return dict(answer=INSUFFICIENT, question=questions, documents=[], sources=[], citations=[], expansion_status=expansion_status, retrieval=diagnostics)
        context = prompt_context(sources)
        try:
            chain = self.retrieval_chain if model is None else self.prompt_template | model | StrOutputParser()
            answer = chain.invoke({'context': context, 'question': question})
        except ModelUnavailableError:
            raise
        except Exception:
            raise ModelUnavailableError('Answer generation failed; please retry.') from None
        # Providers sometimes use typographic brackets/spaces for the same source label.
        answer = re.sub(r'【S(\d+)】|［S(\d+)］', lambda match: f'[S{match.group(1) or match.group(2)}]', answer)
        answer = answer.replace('\u202f', ' ').replace('\u00a0', ' ')
        # Normalize grouped source labels while keeping every label for validation.
        answer = re.sub(r'\[(S\d+(?:\s*,\s*S\d+)+)\]',
            lambda match: ' '.join(f'[{label.strip()}]' for label in match.group(1).split(',')), answer)
        # An explicit development mock is clearly labeled and not presented as cited evidence.
        if model is None and settings.llm_provider == 'mock' and answer.startswith('[MOCK MODE]'):
            return dict(answer=answer, question=questions, documents=[s['passage'] for s in sources], sources=sources, citations=[], expansion_status=expansion_status, retrieval=diagnostics)
        found = re.findall(r'\[S(\d+)\]', answer)
        valid = {s['citation_id'] for s in sources}
        citations = list(dict.fromkeys('S' + n for n in found))
        if answer.strip() != INSUFFICIENT and (not citations or any(c not in valid for c in citations)):
            raise ModelUnavailableError('The generated answer did not contain valid source citations; please retry.')
        if answer.strip() == INSUFFICIENT:
            citations = []
            diagnostics['status'] = 'provider_abstained'
        return dict(answer=answer, question=questions, documents=[s['passage'] for s in sources], sources=sources, citations=citations, expansion_status=expansion_status, retrieval=diagnostics)
