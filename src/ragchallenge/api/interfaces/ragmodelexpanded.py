"""Retrieval and citation validation for question answering."""
import json
import re
from langchain_core.output_parsers import StrOutputParser
from ragchallenge.api.config import settings
from ragchallenge.api.llm import ModelUnavailableError

INSUFFICIENT = "I don't have enough information to answer that question based on the provided documents."

class QuestionAnsweringWithQueryExpansion:
    def __init__(self, model, prompt_template, knowledge_vector_database=None, question_generator=None):
        self.prompt_template = prompt_template
        self.model = model
        self.question_generator = question_generator
        self.knowledge_vector_database = knowledge_vector_database
        self.retrieval_chain = self.prompt_template | self.model | StrOutputParser()

    def expand_query(self, question):
        # R5 owns query expansion.
        return [question]

    def retrieve_documents(self, questions, k=1):
        return [d.page_content for q in questions for d in self.knowledge_vector_database.similarity_search(q, k=k)]

    def answer_question(self, question, model=None):
        questions = self.expand_query(question)
        candidates = self.knowledge_vector_database.similarity_search_with_score(question, k=settings.rag_top_k)
        sources, remaining = [], settings.rag_context_chars
        for document, distance in candidates:
            if settings.rag_max_distance is not None and distance > settings.rag_max_distance:
                continue
            text = document.page_content.strip()[:remaining]
            if not text:
                continue
            meta = document.metadata
            sources.append(dict(citation_id=f'S{len(sources)+1}', document_id=meta.get('document_id'),
                filename=meta.get('source', 'Unknown'), chunk_id=str(document.id or meta.get('chunk_id', '')),
                page=meta.get('page'), section=meta.get('section'), passage=text, distance=float(distance)))
            remaining -= len(text)
            if remaining <= 0:
                break
        if not sources:
            return dict(answer=INSUFFICIENT, question=questions, documents=[], sources=[], citations=[])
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
        # An explicit development mock is clearly labeled and not presented as cited evidence.
        if model is None and settings.llm_provider == 'mock' and answer.startswith('[MOCK MODE]'):
            return dict(answer=answer, question=questions, documents=[s['passage'] for s in sources], sources=sources, citations=[])
        found = re.findall(r'\[S(\d+)\]', answer)
        valid = {s['citation_id'] for s in sources}
        citations = list(dict.fromkeys('S' + n for n in found))
        if answer.strip() != INSUFFICIENT and (not citations or any(c not in valid for c in citations)):
            raise ModelUnavailableError('The generated answer did not contain valid source citations; please retry.')
        if answer.strip() == INSUFFICIENT:
            citations = []
        return dict(answer=answer, question=questions, documents=[s['passage'] for s in sources], sources=sources, citations=citations)
