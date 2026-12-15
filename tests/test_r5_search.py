"""Search routing and optional expansion with synthetic documents; no network."""
import gc
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'tests'))

from session_client import TestClient
from langchain_core.documents import Document
from langchain_core.runnables import RunnableLambda
from ragchallenge.api import api, rag, storage, paraphraser
from ragchallenge.api.config import Settings
from ragchallenge.api.interfaces.ragmodelexpanded import INSUFFICIENT, QuestionAnsweringWithQueryExpansion
from ragchallenge.api.routers import qa_service
from test_r3_documents import FixtureEmbeddings


class SearchModeTests(unittest.TestCase):
    def setUp(self):
        (ROOT / 'tmp').mkdir(exist_ok=True)
        self.tmp = tempfile.TemporaryDirectory(prefix='r5-test-', dir=ROOT / 'tmp')
        self.config = Settings(_env_file=None, storage_root=Path(self.tmp.name) / 'data', llm_provider='mock')
        self.config.create_directories()
        self.embedding = patch.object(storage, '_load_embeddings', return_value=FixtureEmbeddings())
        self.embedding.start()
        self.default = storage.open_vectorstore(self.config.data_dir, self.config)
        self.personal = storage.open_vectorstore(self.config.user_vectorstore_path('alice'), self.config)
        self.default.add_documents([Document(page_content='Default-only fact: Falcon.', metadata={'source':'default.txt'}),
                                    Document(page_content='Shared fact: Cedar.', metadata={'source':'shared-default.txt'})])
        self.personal.add_documents([Document(page_content='Personal-only fact: Maple.', metadata={'source':'personal.txt'}),
                                     Document(page_content='Shared fact: Cedar.', metadata={'source':'shared-personal.txt'})])
        self.patches = [patch.object(rag, 'config', self.config),
            patch.object(rag, 'LLM', RunnableLambda(lambda _: 'Fixture answer [S1]')), patch.object(rag, 'get_rag_model',
            return_value=self.make_model(self.default)), patch.object(rag.settings, 'rag_max_distance', None),
            patch.object(rag.settings, 'rag_query_expansion', False)]
        for item in self.patches:
            item.start()

    def tearDown(self):
        for item in reversed(self.patches):
            item.stop()
        self.embedding.stop()
        from chromadb.api.shared_system_client import SharedSystemClient
        for identifier, system in list(SharedSystemClient._identifier_to_system.items()):
            if str(identifier).startswith(self.tmp.name):
                system.stop()
                del SharedSystemClient._identifier_to_system[identifier]
        gc.collect()
        self.tmp.cleanup()

    def make_model(self, store, generator=None):
        return QuestionAnsweringWithQueryExpansion(RunnableLambda(lambda _: 'Fixture answer [S1]'),
            rag.prompt_template, store, generator)

    def test_real_stores_modes_merge_and_deduplicate(self):
        default = rag.get_rag_model().answer_question('fact')
        personal = rag.get_user_rag_model('alice').answer_question('fact')
        combined = rag.get_combined_rag_model('alice').answer_question('fact')
        self.assertEqual({s['filename'] for s in default['sources']}, {'default.txt', 'shared-default.txt'})
        self.assertEqual({s['filename'] for s in personal['sources']}, {'personal.txt', 'shared-personal.txt'})
        self.assertEqual({s['knowledge_base'] for s in combined['sources']}, {'default', 'personal'})
        self.assertEqual(len(combined['sources']), 3)
        self.assertEqual([s['distance'] for s in combined['sources']], sorted(s['distance'] for s in combined['sources']))
        self.assertEqual(sum('Shared fact' in s['passage'] for s in combined['sources']), 1)
        self.assertEqual(rag.get_user_rag_model('missing').answer_question('fact')['answer'], INSUFFICIENT)
        missing_combined = rag.get_combined_rag_model('missing').answer_question('fact')
        self.assertEqual({s['knowledge_base'] for s in missing_combined['sources']}, {'default'})

    def test_store_failure_does_not_fall_back(self):
        with patch.object(rag, 'open_vectorstore', side_effect=OSError('private storage details')):
            with self.assertRaises(OSError):
                rag.get_user_rag_model('alice')
        with patch.object(qa_service, 'get_user_rag_model', side_effect=OSError('private storage details')):
            with TestClient(api.create_app(self.config)) as client:
                result = client.post('/generate-answer', params={'user_id':'alice'},
                    json={'messages':[{'role':'user','content':'fact'}]})
                self.assertEqual(result.status_code, 503)
                self.assertNotIn('private storage details', result.text)
                self.assertEqual(client.post('/generate-answer', params={'use_combined':'true'},
                    json={'messages':[{'role':'user','content':'fact'}]}).status_code, 422)

    def test_empty_default_and_empty_combined(self):
        self.default.delete(ids=self.default.get()['ids'])
        self.assertEqual(rag.get_rag_model().answer_question('fact')['answer'], INSUFFICIENT)
        self.assertEqual(rag.get_combined_rag_model('missing').answer_question('fact')['answer'], INSUFFICIENT)
        only_personal = rag.get_combined_rag_model('alice').answer_question('fact')
        self.assertEqual({s['knowledge_base'] for s in only_personal['sources']}, {'personal'})

    def test_api_selects_and_reports_each_mode(self):
        with patch.object(qa_service, 'get_rag_model', return_value=rag.get_rag_model()):
            with TestClient(api.create_app(self.config)) as client:
                request = {'messages':[{'role':'user','content':'fact'}]}
                for params, mode, allowed in [({}, 'default', {'default'}),
                    ({'user_id':'alice'}, 'personal', {'personal'}),
                    ({'user_id':'alice', 'use_combined':'true'}, 'combined', {'personal', 'default'})]:
                    with self.subTest(mode=mode):
                        result = client.post('/generate-answer', params=params, json=request)
                        self.assertEqual(result.status_code, 200, result.text)
                        body = result.json()
                        self.assertEqual(body['knowledge_base_type'], mode)
                        self.assertEqual(body['expansion_status'], 'disabled')
                        self.assertEqual({s['knowledge_base'] for s in body['sources']}, allowed)

    def test_expansion_queries_are_validated_bounded_and_searched(self):
        generator = Mock()
        generator.rephrase.return_value = ['1. What is Maple?', 'What is Maple?', 'x'*501+'?',
                                           'Not a question', 'Where is Falcon?', 'Extra question?']
        store = Mock()
        store.similarity_search_with_score.side_effect = lambda q, k: [(Document(id=q, page_content=q,
            metadata={'source':q}), 0.1)]
        model = self.make_model(store, generator)
        with patch.object(rag.settings, 'rag_query_expansion', True):
            result = model.answer_question('Original?')
        self.assertEqual(result['question'], ['Original?', 'What is Maple?', 'Where is Falcon?'])
        self.assertEqual(result['expansion_status'], 'used')
        self.assertEqual([c.args[0] for c in store.similarity_search_with_score.call_args_list], result['question'])
        generator.rephrase.side_effect = TimeoutError('sensitive')
        with patch.object(rag.settings, 'rag_query_expansion', True):
            result = model.answer_question('Original?')
        self.assertEqual(result['question'], ['Original?'])
        self.assertEqual(result['expansion_status'], 'failed_original_only')
        generator.rephrase.side_effect = None
        generator.rephrase.return_value = ['Not a question', 'Original?']
        with patch.object(rag.settings, 'rag_query_expansion', True):
            result = model.answer_question('Original?')
        self.assertEqual(result['expansion_status'], 'no_valid_alternatives')
        self.assertEqual(result['question'], ['Original?'])

    def test_context_and_count_budgets_apply_after_merging(self):
        with patch.object(rag.settings, 'rag_top_k', 2), patch.object(rag.settings, 'rag_context_chars', 100):
            result = rag.get_combined_rag_model('alice').answer_question('fact')
        self.assertLessEqual(len(result['sources']), 2)
        self.assertLessEqual(sum(len(source['passage']) for source in result['sources']), 100)

    def test_hypothetical_generator_uses_lazy_configured_provider(self):
        from langchain_core.messages import AIMessage
        from ragchallenge.api import llm
        from ragchallenge.api.generator import QUESTION_GENERATOR
        provider = Mock()
        provider.invoke.return_value = AIMessage(content='What is Maple?\nWhere is Falcon?')
        with patch.object(llm, 'get_llm', return_value=provider) as get:
            self.assertEqual(QUESTION_GENERATOR.generate('Fixture text'), ['What is Maple?', 'Where is Falcon?'])
            get.assert_called_once_with()

    def test_provider_structured_text_blocks_are_parsed(self):
        from langchain_core.messages import AIMessage
        from ragchallenge.api.interfaces.paraphraser import QueryParaphraser
        from ragchallenge.api.interfaces.generator import HypotheticalQuestionGenerator
        message = AIMessage(content=[{'type':'text', 'text':'What is Maple?\nWhere is Falcon?'}])
        expected = ['What is Maple?', 'Where is Falcon?']
        self.assertEqual(QueryParaphraser.parse_output(message), expected)
        self.assertEqual(HypotheticalQuestionGenerator.parse_output(message), expected)

    def test_expansion_provider_has_separate_request_limits(self):
        fake = Mock()
        with patch.object(paraphraser, 'get_llm', return_value=fake) as get:
            paraphraser.invoke_expansion('prompt')
        config = get.call_args.args[0]
        self.assertEqual(config.llm_provider, paraphraser.settings.llm_provider)
        self.assertEqual(config.llm_timeout, paraphraser.settings.rag_expansion_timeout)
        self.assertEqual(config.llm_max_retries, 0)
        self.assertEqual(config.llm_max_output_tokens, 256)


if __name__ == '__main__':
    unittest.main()
