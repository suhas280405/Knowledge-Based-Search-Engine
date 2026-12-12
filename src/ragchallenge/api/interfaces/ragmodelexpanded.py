"""Retrieval and citation validation for question answering."""
import json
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

    def answer_question(self, question, model=None):
        questions, expansion_status = self._expanded_queries(question)
        candidates = []
        for query in questions:
            for store_name, store in self.stores:
                for document, distance in store.similarity_search_with_score(query, k=settings.rag_top_k):
                    candidates.append((document, float(distance), store_name))
        candidates.sort(key=lambda candidate: candidate[1])
        sources, remaining = [], settings.rag_context_chars
        seen = set()
        for document, distance, store_name in candidates:
            if settings.rag_max_distance is not None and distance > settings.rag_max_distance:
                continue
            # Exact passage duplicates across stores or expansion queries need only one citation.
            identity = ' '.join(document.page_content.split()).casefold()
            if not identity or identity in seen:
                continue
            seen.add(identity)
            text = document.page_content.strip()[:remaining]
            if not text:
                continue
            meta = document.metadata
            sources.append(dict(citation_id=f'S{len(sources)+1}', document_id=meta.get('document_id'),
                filename=meta.get('source', 'Unknown'), chunk_id=str(document.id or meta.get('chunk_id', '')),
                page=meta.get('page'), section=meta.get('section'), passage=text, distance=float(distance),
                knowledge_base=store_name))
            remaining -= len(text)
            if remaining <= 0 or len(sources) >= settings.rag_top_k:
                break
        if not sources:
            return dict(answer=INSUFFICIENT, question=questions, documents=[], sources=[], citations=[], expansion_status=expansion_status)
        context = json.dumps(sources, ensure_ascii=False)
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
            return dict(answer=answer, question=questions, documents=[s['passage'] for s in sources], sources=sources, citations=[], expansion_status=expansion_status)
        found = re.findall(r'\[S(\d+)\]', answer)
        valid = {s['citation_id'] for s in sources}
        citations = list(dict.fromkeys('S' + n for n in found))
        if answer.strip() != INSUFFICIENT and (not citations or any(c not in valid for c in citations)):
            raise ModelUnavailableError('The generated answer did not contain valid source citations; please retry.')
        if answer.strip() == INSUFFICIENT:
            citations = []
        return dict(answer=answer, question=questions, documents=[s['passage'] for s in sources], sources=sources, citations=citations, expansion_status=expansion_status)
