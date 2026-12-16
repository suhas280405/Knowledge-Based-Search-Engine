import unittest
from langchain_core.documents import Document
from langchain_core.runnables import RunnableLambda
from ragchallenge.api.rag import prompt_template
from ragchallenge.api.interfaces.ragmodelexpanded import QuestionAnsweringWithQueryExpansion
from test_r4_rag import FakeStore


class EvidenceTests(unittest.TestCase):
    def test_weak_repeated_topic_is_pruned_but_new_fact_kept(self):
        from ragchallenge.api.evidence import terms, weak_match
        query = terms('Compare production backup retention and analytics export expiry')
        covered = terms('Production backup retention is 35 days.')
        redundant_topic = Document(page_content='Review evidence is retained for 180 days, not production backup retention.')
        second_fact = Document(page_content='Analytics export expiry is 14 days.')
        self.assertTrue(weak_match(query, redundant_topic, .32, .17, .4, covered))
        self.assertFalse(weak_match(query, second_fact, .29, .17, .4, covered))

    def test_generic_company_word_cannot_rescue_near_threshold_noise(self):
        from ragchallenge.api.evidence import terms, weak_match
        doc = Document(page_content='This company procedure tracks local capacity planning.')
        self.assertTrue(weak_match(terms('Company revenue in 2025?'), doc, .398, .398, .4))
        # Strong semantic matches remain available without literal overlaps.
        self.assertFalse(weak_match(terms('Holiday entitlement?'), Document(page_content='Vacation allowance'), .22, .22, .4))

    def test_coverage_pruning_preserves_another_files_conflicting_policy(self):
        docs = [(Document(id='old', page_content='Production backup retention is 35 days.',
                          metadata={'document_id': 'a', 'section': 'Backups'}), .17),
                (Document(id='new', page_content='Production backup retention is 60 days.',
                          metadata={'document_id': 'b', 'section': 'Updated backups'}), .29)]
        model = QuestionAnsweringWithQueryExpansion(RunnableLambda(lambda _: ''), prompt_template, FakeStore(docs))
        _, _, sources, _ = model.retrieve_evidence('Production backup retention?')
        self.assertEqual(len(sources), 2)

    def test_table_chunks_repeat_column_labels_under_section(self):
        import tempfile
        from pathlib import Path
        from docx import Document as WordDocument
        from ragchallenge.api.config import settings
        from ragchallenge.api.document_processor import DocumentProcessor

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / 'limits.docx'
            doc = WordDocument()
            doc.add_heading('Approval rules', level=1)
            table = doc.add_table(rows=1, cols=2)
            table.cell(0, 0).text = 'Amount'
            table.cell(0, 1).text = 'Approver'
            for i in range(12):
                cells = table.add_row().cells
                cells[0].text = str(i)
                cells[1].text = f'Department {i}'
            doc.save(path)
            cfg = settings.model_copy(update={'storage_root':root, 'data_dir':root/'index',
                                              'document_chunk_size':100, 'document_chunk_overlap':10})
            segments = DocumentProcessor(cfg).extract_segments(path, '.docx')
            self.assertGreater(len(segments), 1)
            for segment in segments:
                self.assertTrue(segment.page_content.startswith('Approval rules\nAmount | Approver\n'))
                self.assertLessEqual(len(segment.page_content), 100)
            self.assertIn('11 | Department 11', segments[-1].page_content)

    def model(self, pairs):
        self.prompts = []
        def answer(value):
            self.prompts.append(value.to_messages()[-1].content)
            return 'Confirmed [S1]'
        docs = [(Document(id=str(i), page_content=text, metadata={'document_id':'internal-key',
                 'section':'Policy', 'file_type':'.docx'}), score) for i,(text,score) in enumerate(pairs)]
        return QuestionAnsweringWithQueryExpansion(RunnableLambda(answer), prompt_template, FakeStore(docs))

    def test_code_match_keeps_real_distance_and_hides_storage_keys(self):
        model = self.model([('PAY-0427 is a mismatch.', .2), ('PAY-0428 is settled.', .21)])
        result = model.answer_question('Explain PAY-0428')
        self.assertEqual(result['sources'][0]['distance'], .21)
        self.assertNotIn('internal-key', self.prompts[0])
        self.assertNotIn('"distance"', self.prompts[0])

    def test_filter_preserves_close_paraphrases_and_blocks_weak_noise(self):
        model = self.model([('Vacation allowance', .38)])
        self.assertFalse(model.answer_question('Company revenue?')['sources'])
        self.assertFalse(self.prompts)
        model = self.model([('Vacation allowance', .22)])
        self.assertTrue(model.answer_question('Holiday entitlement?')['sources'])

    def test_contained_duplicate_does_not_displace_exception(self):
        model = self.model([('Policy. Access expires after 4 hours.', .1),
                            ('Access expires after 4 hours.', .12),
                            ('Exceptions require approval.', .15)])
        trace = []
        _, _, sources, diag = model.retrieve_evidence('Access expiry?', trace=trace)
        self.assertEqual(len(trace), 3)
        self.assertEqual(diag['duplicate_count'], 1)
        self.assertIn('Exceptions', sources[1]['passage'])
        self.assertFalse(self.prompts)

    def test_large_gap_generic_match_filtered_but_second_fact_kept(self):
        model = self.model([('P1 acknowledgement target is 10 minutes.', .17),
                            ('The emergency access approval role is incident commander.', .27),
                            ('The equipment approval handles handovers.', .33)])
        _, _, sources, _ = model.retrieve_evidence('P1 acknowledgement target and emergency access approval role?')
        self.assertEqual(len(sources), 2)
        self.assertIn('incident commander', sources[1]['passage'])

    def test_low_scoring_exact_identifier_and_weak_semantic_anchor_are_preserved(self):
        model = self.model([('P1 response.', .18), ('PAY-0428 is settled.', .35)])
        _, _, sources, _ = model.retrieve_evidence('P1 and PAY-0428?')
        self.assertEqual(len(sources), 2)
        model = self.model([('Vacation allowance', .29)])
        _, _, sources, _ = model.retrieve_evidence('Holiday entitlement?')
        self.assertEqual(len(sources), 1)
