"""Offline configuration/startup checks. No API calls or model downloads."""
import asyncio
from io import BytesIO
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))

from fastapi import UploadFile
from fastapi.testclient import TestClient
from langchain_core.embeddings import Embeddings
from pydantic import ValidationError

from ragchallenge.api.config import PROJECT_ROOT, Settings
from ragchallenge.api import api, llm, storage, database, rag
from ragchallenge.api.document_processor import DocumentProcessor


class TestEmbeddings(Embeddings):
    """Deterministic fixture only; production always uses the configured HF model."""
    def embed_documents(self, texts):
        return [self.embed_query(text) for text in texts]

    def embed_query(self, text):
        return [1.0] + [float(text.lower().count(c)) / max(len(text), 1) for c in 'abcdefg']


class ConfigurationTests(unittest.TestCase):
    def config(self, **kwargs):
        return Settings(_env_file=None, **kwargs)

    def test_safe_defaults_and_derived_url(self):
        c = self.config()
        self.assertEqual(c.embedding_model_device, 'cpu')
        self.assertFalse(c.gui_share)
        self.assertTrue(c.embedding_local_files_only)
        self.assertEqual(c.api_base_url, 'http://127.0.0.1:8082')
        self.assertEqual(self.config(api_host='0.0.0.0', api_port=8999).api_base_url, 'http://127.0.0.1:8999')

    def test_paths_are_checkout_relative(self):
        with tempfile.TemporaryDirectory() as tmp:
            import os
            previous = os.getcwd()
            try:
                os.chdir(tmp)
                c = self.config(storage_root='tmp/config-fixture')
                self.assertEqual(c.storage_root, PROJECT_ROOT / 'tmp/config-fixture')
                self.assertEqual(c.data_dir, c.storage_root / 'vectorstore')
            finally:
                os.chdir(previous)

    def test_legacy_data_dir_and_custom_url(self):
        c = self.config(data_dir='tmp/legacy-vectors', api_base_url='http://localhost:9999/')
        self.assertEqual(c.data_dir, PROJECT_ROOT / 'tmp/legacy-vectors')
        self.assertEqual(c.api_base_url, 'http://localhost:9999')

    def test_invalid_settings(self):
        for values in ({'api_port': 0}, {'api_port': 70000}, {'embedding_model_device': 'bad'},
                       {'llm_provider': 'unknown'}, {'chat_model': 'HuggingFaceH4/zephyr'},
                       {'api_base_url': 'invalid'}, {'llm_timeout': 0}):
            with self.subTest(values=values), self.assertRaises(ValidationError):
                self.config(**values)

    def test_missing_directories_and_traversal(self):
        with tempfile.TemporaryDirectory() as tmp:
            c = self.config(storage_root=Path(tmp) / 'fresh' / 'data')
            c.create_directories()
            for path in (c.data_dir, c.upload_dir, c.user_vectorstores_dir, c.raw_docs_dir):
                self.assertTrue(path.is_dir())
            for user_id in ('..', '../outside', '..\\outside', '/absolute', ''):
                with self.assertRaises(ValueError):
                    c.user_vectorstore_path(user_id)

    def test_unavailable_accelerators(self):
        with patch('torch.cuda.is_available', return_value=False):
            with self.assertRaisesRegex(ValueError, 'CUDA'):
                self.config(embedding_model_device='cuda:0').validate_device()
        with patch('torch.backends.mps.is_available', return_value=False):
            with self.assertRaisesRegex(ValueError, 'mps'):
                self.config(embedding_model_device='mps').validate_device()

    def test_template_is_valid_and_secret_is_hidden(self):
        c = Settings(_env_file=PROJECT_ROOT / '.env-template')
        self.assertEqual(c.llm_provider, 'google')
        self.assertNotIn('private-fixture-key', repr(self.config(google_api_key='private-fixture-key')))


class ProviderTests(unittest.TestCase):
    def tearDown(self):
        llm._build_llm.cache_clear()

    def test_missing_key_does_not_fall_back(self):
        c = Settings(_env_file=None, google_api_key='')
        with self.assertRaisesRegex(llm.ModelUnavailableError, 'GOOGLE_API_KEY'):
            llm.get_llm(c)

    def test_mock_is_explicit_and_labeled(self):
        c = Settings(_env_file=None, llm_provider='mock', google_api_key='')
        self.assertIn('[MOCK MODE]', llm.get_llm(c).invoke('Hello').content)

    def test_google_initialization_uses_configuration(self):
        c = Settings(_env_file=None, google_api_key='private-fixture-key', llm_timeout=7, llm_max_retries=0)
        with patch('langchain_google_genai.ChatGoogleGenerativeAI') as factory:
            llm.get_llm(c)
            self.assertEqual(factory.call_args.kwargs['model'], c.chat_model)
            self.assertEqual(factory.call_args.kwargs['timeout'], 7)
            self.assertEqual(factory.call_args.kwargs['max_retries'], 0)

    def test_provider_errors_are_redacted(self):
        c = Settings(_env_file=None, google_api_key='private-fixture-key')
        with patch('langchain_google_genai.ChatGoogleGenerativeAI', side_effect=RuntimeError('private-fixture-key')):
            with self.assertRaises(llm.ModelUnavailableError) as caught:
                llm.get_llm(c)
        self.assertNotIn('private-fixture-key', str(caught.exception))

    def test_request_failure_is_not_a_mock(self):
        with patch.object(llm, 'get_llm') as factory:
            factory.return_value.invoke.side_effect = TimeoutError('private payload')
            with self.assertRaisesRegex(llm.ModelUnavailableError, 'timed out') as caught:
                llm.invoke_llm('test')
        self.assertNotIn('private payload', str(caught.exception))


class StartupAndStorageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.config = Settings(_env_file=None, storage_root=Path(self.tmp.name) / 'empty', llm_provider='mock')
        self.embedding_patch = patch.object(storage, '_load_embeddings', return_value=TestEmbeddings())
        self.embedding_patch.start()

    def tearDown(self):
        database.DATABASE = None
        rag.RAG_MODEL = None
        llm._build_llm.cache_clear()
        self.embedding_patch.stop()
        # Stop fixture clients before removing their files on Windows.
        from chromadb.api.shared_system_client import SharedSystemClient
        for identifier, system in list(SharedSystemClient._identifier_to_system.items()):
            if str(identifier).startswith(self.tmp.name):
                system.stop()
                del SharedSystemClient._identifier_to_system[identifier]
        import gc
        gc.collect()
        self.tmp.cleanup()

    def test_health_and_readiness_initialize_empty_storage(self):
        with TestClient(api.create_app(self.config)) as client:
            self.assertEqual(client.get('/health').json(), {'status': 'alive'})
            response = client.get('/ready')
            self.assertEqual(response.status_code, 200, response.text)
            self.assertFalse(response.json()['provider_request_verified'])
            self.assertEqual(response.json()['checks']['llm'], 'mock')
            self.assertEqual(client.get('/openapi.json').status_code, 200)

    def test_health_does_not_mask_dependency_failure(self):
        with patch.object(api, 'get_embeddings', side_effect=RuntimeError('private payload')):
            with TestClient(api.create_app(self.config)) as client:
                self.assertEqual(client.get('/health').status_code, 200)
                response = client.get('/ready')
                self.assertEqual(response.status_code, 503)
                self.assertNotIn('private payload', response.text)

    def test_missing_credentials_make_readiness_fail(self):
        self.config.llm_provider = 'google'
        with TestClient(api.create_app(self.config)) as client:
            response = client.get('/ready')
            self.assertEqual(response.status_code, 503)
            self.assertIn('GOOGLE_API_KEY', response.text)

    def test_provider_configuration_failure_is_http_503(self):
        from ragchallenge.api.routers import qa_service
        model = rag.QuestionAnsweringWithQueryExpansion(
            model=llm.LLM, prompt_template=rag.prompt_template,
            knowledge_vector_database=storage.open_vectorstore(self.config.data_dir, self.config))
        from langchain_core.documents import Document
        model.knowledge_vector_database.add_documents([Document(page_content='fixture evidence')])
        with patch.object(qa_service, 'get_rag_model', return_value=model), patch.object(llm, 'get_llm', side_effect=llm.ModelUnavailableError('Provider is unavailable')):
            with TestClient(api.create_app(self.config)) as client:
                response = client.post('/generate-answer', json={'messages': [{'role': 'user', 'content': 'test'}]})
                self.assertEqual(response.status_code, 503, response.text)
                self.assertNotIn('[MOCK MODE]', response.text)

    def test_ingestion_and_default_retrieval_share_collection(self):
        processor = DocumentProcessor(self.config)
        upload = UploadFile(filename='fixture.txt', file=BytesIO(b'The project codename is Cedar.'))
        result = asyncio.run(processor.process_and_store_document(upload))
        self.assertEqual(result['status'], 'success')
        with patch.object(database, 'settings', self.config):
            store = database.get_database().vector_store
            found = store.similarity_search('project codename', k=1)
            self.assertIn('Cedar', found[0].page_content)
            self.assertEqual(store._collection.name, self.config.vector_collection)

    def test_personal_ingestion_and_query_use_same_factory(self):
        processor = DocumentProcessor(self.config)
        upload = UploadFile(filename='personal.txt', file=BytesIO(b'Personal fixture information.'))
        asyncio.run(processor.process_and_store_document(upload, 'fixture-user'))
        with patch.object(rag, 'config', self.config):
            model = rag.get_user_rag_model('fixture-user')
            self.assertIn('Personal fixture', model.retrieve_documents(['fixture'])[0])


class LauncherTests(unittest.TestCase):
    def test_failed_api_prevents_gui_and_cleans_up(self):
        import start_enhanced_app as launcher
        with patch.object(launcher.subprocess, 'Popen') as spawn, patch.object(launcher, 'wait_for_api', side_effect=RuntimeError('startup failed')), patch.object(launcher, 'stop_process') as stop:
            with self.assertRaisesRegex(RuntimeError, 'startup failed'):
                launcher.main()
            self.assertEqual(spawn.call_count, 1)
            stop.assert_any_call(spawn.return_value)

    def test_child_exit_stops_the_other_service(self):
        import start_enhanced_app as launcher
        from unittest.mock import MagicMock
        api_process, gui_process = MagicMock(), MagicMock()
        api_process.poll.return_value = None
        gui_process.poll.return_value = 1
        with patch.object(launcher.subprocess, 'Popen', side_effect=[api_process, gui_process]), patch.object(launcher, 'wait_for_api'), patch.object(launcher, 'stop_process') as stop:
            with self.assertRaisesRegex(RuntimeError, 'GUI exited'):
                launcher.main()
            stop.assert_any_call(api_process)
            stop.assert_any_call(gui_process)


if __name__ == '__main__':
    unittest.main()
