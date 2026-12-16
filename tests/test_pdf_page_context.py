"""Keep relevant PDF page context without relaxing unrelated document filtering."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from langchain_core.documents import Document
from langchain_core.runnables import RunnableLambda
from ragchallenge.api import rag
from ragchallenge.api.interfaces.ragmodelexpanded import QuestionAnsweringWithQueryExpansion, INSUFFICIENT
from test_r4_rag import FakeStore


class PDFPageContextTests(unittest.TestCase):
    def test_first_default_model_initialization_does_not_write_unicode_to_console(self):
        with patch.object(rag,'RAG_MODEL',None), patch.object(rag,'get_database',return_value=SimpleNamespace(vector_store=FakeStore([]))), \
             patch('builtins.print',side_effect=UnicodeEncodeError('ascii','checkmark',0,1,'fixture')):
            self.assertIsNotNone(rag.get_rag_model())

    def doc(self, text, ident='resume', page=1, owner='alice'):
        return Document(page_content=text, metadata=dict(document_id=ident, page=page,
                         owner_id=owner, source='resume.pdf', file_type='.pdf'))

    def answer(self, pairs, output='Certificate [S2]', additional=None):
        return QuestionAnsweringWithQueryExpansion(RunnableLambda(lambda _: output),
            rag.prompt_template, FakeStore(pairs), additional_stores=additional).answer_question('certifications of candidate?')

    def test_named_resume_question_keeps_certifications_and_second_job(self):
        pairs = [(self.doc('Candidate name and first internship.'), .2054),
                 (self.doc('CERTIFICATIONS: Cloud Architect, Database Administrator.'), .4116),
                 (self.doc('Second internship: backend developer.'), .4373)]
        with patch.object(rag.settings, 'rag_pdf_page_context', False):
            before = self.answer(pairs, INSUFFICIENT)
        self.assertEqual(len(before['sources']), 1)
        after = self.answer(pairs)
        self.assertEqual(len(after['sources']), 3)
        self.assertEqual(after['retrieval']['page_context_count'], 2)
        self.assertEqual(after['citations'], ['S2'])

    def test_expansion_does_not_cross_document_page_owner_or_collection(self):
        anchor = self.doc('Candidate name and experience.')
        for other in (self.doc('Other document.', ident='other'), self.doc('Other page.', page=2),
                      self.doc('Other owner.', owner='bob')):
            result = self.answer([(anchor,.2),(other,.45)], 'Supported [S1]')
            self.assertEqual(len(result['sources']),1)
        result = self.answer([(anchor,.2)], 'Supported [S1]', [('personal',FakeStore([(anchor,.45)]))])
        self.assertEqual(len(result['sources']),1)

    def test_all_filtered_and_empty_still_skip_generation(self):
        for pairs, status in [([], 'no_candidates'), ([(self.doc('Unrelated.'), .8)], 'filtered_out')]:
            result = self.answer(pairs, 'Must not be used')
            self.assertEqual(result['answer'], INSUFFICIENT)
            self.assertEqual(result['retrieval']['status'],status)

    def test_abstention_and_context_bounds_are_preserved(self):
        pairs = [(self.doc('a'*1000), .2),(self.doc('b'*1000), .45)]
        with patch.object(rag.settings,'rag_context_chars',100):
            result = self.answer(pairs, INSUFFICIENT)
        self.assertEqual(sum(len(s['passage']) for s in result['sources']),100)
        self.assertEqual(result['retrieval']['status'],'provider_abstained')
        self.assertEqual(result['citations'],[])
