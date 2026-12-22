"""Opt-in isolated Supabase lifecycle checks; never use real visitor documents."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from langchain_core.embeddings import Embeddings
from ragchallenge.api import api, document_processor, rag, storage
from ragchallenge.api.config import Settings
from ragchallenge.api.sessions import SessionStore


class FixtureEmbeddings(Embeddings):
    def embed_query(self, text):
        return [1.0] + [0.0] * 383

    def embed_documents(self, texts):
        return [self.embed_query(text) for text in texts]


@unittest.skipUnless(os.environ.get('RUN_SUPABASE_INTEGRATION') == '1', 'explicit Supabase integration test only')
class SupabaseLifecycleTests(unittest.TestCase):
    def test_session_isolation_documents_restart_and_cleanup(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory(dir=root / 'tmp', prefix='supabase-test-') as folder:
            config = Settings(storage_provider='supabase', embedding_provider='cloudflare',
                              llm_provider='mock', storage_root=Path(folder), data_dir=Path(folder) / 'vectors')
            app = api.create_app(config)
            fixture = FixtureEmbeddings()
            with patch.object(storage, 'get_embeddings', return_value=fixture), \
                 patch.object(document_processor, 'get_embeddings', return_value=fixture), \
                 patch.object(rag, 'config', config), TestClient(app) as client:
                a = client.post('/sessions').json()
                b = client.post('/sessions').json()
                try:
                    ha = {'Authorization': 'Bearer ' + a['token']}
                    hb = {'Authorization': 'Bearer ' + b['token']}
                    self.assertEqual(SessionStore(config).resolve(a['token']), a['user_id'])
                    upload = client.post('/documents/upload', headers=ha,
                        files={'file': ('fixture.txt', b'Cedar manager is Maya Rao.')})
                    self.assertEqual(upload.status_code, 200, upload.text)
                    doc = upload.json()['document_id']
                    path = config.user_vectorstore_path(a['user_id'])
                    self.assertEqual(len(storage.open_vectorstore(path, config, fixture)
                                         .similarity_search_with_score('Who manages Cedar?')), 1)
                    self.assertEqual(client.get('/documents/list/' + a['user_id'], headers=hb).status_code, 403)
                    self.assertEqual(client.get('/documents/list/' + b['user_id'], headers=hb).json()['documents'], [])
                    # A new processor and a missing local directory must still see Postgres state.
                    import shutil
                    if path.exists():
                        shutil.rmtree(path)
                    fresh = document_processor.DocumentProcessor(config)
                    self.assertEqual(fresh.list_user_documents(a['user_id'])[0]['document_id'], doc)
                    self.assertEqual(client.delete(f"/documents/{a['user_id']}/{doc}", headers=ha).status_code, 200)
                    self.assertEqual(fresh.list_user_documents(a['user_id']), [])
                finally:
                    client.delete('/sessions/current', headers={'Authorization': 'Bearer ' + a['token']})
                    client.delete('/sessions/current', headers={'Authorization': 'Bearer ' + b['token']})
                    result = app.state.demo.cleanup()
                    self.assertEqual(result['pending'], 0)
