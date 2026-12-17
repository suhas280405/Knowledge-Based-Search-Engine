"""Sample lifecycle and UI routing boundaries, with no answer-provider calls."""
import asyncio
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from ragchallenge.api import api, storage
from ragchallenge.api.config import Settings
from ragchallenge.api.demo_samples import prepare_demo_samples, samples_ready, SAMPLE_NAMES, SAMPLE_QUESTIONS
from ragchallenge.gui import enhanced_main as gui
from fastapi.testclient import TestClient
from test_r3_documents import FixtureEmbeddings

ROOT = Path(__file__).resolve().parents[1]


class SampleTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(prefix='o4-', dir=ROOT / 'tmp')
        self.config = Settings(_env_file=None, storage_root=Path(self.folder.name), llm_provider='mock')
        self.embedding_patch = patch.object(storage, '_load_embeddings', return_value=FixtureEmbeddings())
        self.embedding_patch.start()

    def tearDown(self):
        self.embedding_patch.stop()
        from chromadb.api.shared_system_client import SharedSystemClient
        for key, system in list(SharedSystemClient._identifier_to_system.items()):
            if Path(str(key)).is_relative_to(Path(self.folder.name)):
                system.stop()
                del SharedSystemClient._identifier_to_system[key]
        self.folder.cleanup()

    def test_seed_is_idempotent_and_preserves_unrelated_default_documents(self):
        from fastapi import UploadFile
        from io import BytesIO
        processor = api.DocumentProcessor(self.config)
        asyncio.run(processor.process_and_store_document(UploadFile(filename='existing.txt', file=BytesIO(b'Existing operator document.'))))
        self.assertFalse(samples_ready(self.config))
        first = asyncio.run(prepare_demo_samples(self.config))
        store = processor._store(self.config.data_dir)
        ids = set(store.get()['ids'])
        second = asyncio.run(prepare_demo_samples(self.config))
        self.assertTrue(samples_ready(self.config))
        self.assertTrue(all(r['duplicate'] for r in second))
        self.assertEqual([r['document_id'] for r in first], [r['document_id'] for r in second])
        self.assertEqual(ids, set(store.get()['ids']))
        self.assertEqual(len(store.catalog.all()), 3)

    def test_mounted_startup_seeds_and_visitor_clear_expiry_cannot_delete_samples(self):
        app = api.create_app(self.config)
        app.state.prepare_demo_samples = True
        with TestClient(app) as client:
            self.assertTrue(client.get('/demo-samples').json()['available'])
            documents = app.state.document_processor.list_user_documents(None)
            self.assertEqual({d['name'] for d in documents}, set(SAMPLE_NAMES))
            session = client.post('/sessions').json()
            owner = session['user_id']
            headers = {'Authorization': 'Bearer ' + session['token']}
            for doc in documents:
                self.assertEqual(client.delete(f"/documents/{owner}/{doc['document_id']}", headers=headers).status_code, 404)
            self.assertEqual(client.post(f'/documents/clear/{owner}?confirm=true', headers=headers).status_code, 200)
            with app.state.sessions.connect() as db:
                db.execute('UPDATE workspaces SET expires=?', (time.time()-1,))
            app.state.demo.cleanup()
            self.assertTrue(samples_ready(self.config))

    def test_startup_reindexes_samples_after_pipeline_change(self):
        from fastapi import UploadFile
        from io import BytesIO
        processor = api.DocumentProcessor(self.config)
        existing = asyncio.run(processor.process_and_store_document(
            UploadFile(filename='existing.txt', file=BytesIO(b'Existing operator document.'))))
        original = asyncio.run(prepare_demo_samples(self.config))
        changed = self.config.model_copy(update={'document_chunk_size': 800})
        app = api.create_app(changed)
        app.state.prepare_demo_samples = True
        with TestClient(app) as client:
            self.assertTrue(client.get('/demo-samples').json()['available'])
            records = app.state.document_processor._store(changed.data_dir).catalog.all('__default__')
            self.assertEqual({r['document_id'] for r in records},
                             {existing['document_id'], *(r['document_id'] for r in original)})
            self.assertEqual(next(r for r in records if r['document_id'] == existing['document_id'])['filename'], 'existing.txt')

    def test_unseeded_status_and_failed_seed_do_not_claim_availability(self):
        app = api.create_app(self.config)
        with TestClient(app) as client:
            self.assertFalse(client.get('/demo-samples').json()['available'])
        app.state.prepare_demo_samples = True
        with patch('ragchallenge.api.demo_samples.prepare_demo_samples', side_effect=RuntimeError('fixture failure')):
            with self.assertRaises(RuntimeError):
                with TestClient(app):
                    pass

    def test_sample_selection_uses_default_and_does_not_submit_generation(self):
        with patch.object(gui, '_document_request', return_value={'available':True}) as request:
            for label, question, provider in SAMPLE_QUESTIONS:
                result = gui.ui_sample(label)
                self.assertEqual(result[:3], (question, 'default', provider))
                self.assertIn('Select Ask question', result[-1])
            self.assertTrue(all(call.args == ('get', '/demo-samples') for call in request.call_args_list))
        with patch.object(gui, '_document_request', return_value={'available':False}):
            result = gui.ui_sample('Supported fact')
            self.assertIn('temporarily unavailable', result[-1])
            self.assertEqual(result[1]['__type__'], 'update')
