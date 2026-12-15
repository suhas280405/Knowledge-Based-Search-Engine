"""O2: real HTTP/SQLite/Chroma boundaries with synthetic data and no paid calls."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
import gc
import os
from datetime import datetime, timezone, timedelta
from pathlib import Path
import tempfile
from threading import Event
import time
import unittest
from unittest.mock import Mock, patch

from fastapi import HTTPException
from fastapi.testclient import TestClient
from ragchallenge.api import api, storage
from ragchallenge.api.config import Settings
from ragchallenge.api.demo_limits import DemoPolicy, disk_bytes
from ragchallenge.api.sessions import SessionAdmissionMiddleware, SessionStore
from test_r3_documents import FixtureEmbeddings


ROOT = Path(__file__).resolve().parents[1]


class DemoLimitsTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(dir=ROOT/'tmp', prefix='o2-')
        self.config = Settings(_env_file=None, storage_root=Path(self.folder.name), llm_provider='mock')
        self.embedding_patch = patch.object(storage, '_load_embeddings', return_value=FixtureEmbeddings())
        self.embedding_patch.start()
        self.app = api.create_app(self.config)
        self.client = TestClient(self.app).__enter__()
        self.a = self.client.post('/sessions').json()
        self.ha = {'Authorization':'Bearer ' + self.a['token']}

    def tearDown(self):
        self.client.__exit__(None, None, None)
        self.embedding_patch.stop()
        from chromadb.api.shared_system_client import SharedSystemClient
        for identifier, system in list(SharedSystemClient._identifier_to_system.items()):
            if str(identifier).startswith(self.folder.name):
                system.stop()
                del SharedSystemClient._identifier_to_system[identifier]
        gc.collect()
        self.folder.cleanup()

    def upload(self, text=b'Cedar is managed by Maya Rao.', name='facts.txt', headers=None):
        return self.client.post('/documents/upload', headers=headers or self.ha, files={'file':(name, text)})

    def expire(self, owner=None):
        with self.app.state.sessions.connect() as db:
            db.execute('UPDATE workspaces SET expires=0 WHERE owner=?', (owner or self.a['user_id'],))

    def test_expiry_metadata_survives_token_pruning_and_real_cleanup(self):
        self.assertEqual(self.upload().status_code, 200)
        own = self.config.user_vectorstore_path(self.a['user_id'])
        legacy = self.config.user_vectorstores_dir/'legacy-store'
        untouched_uuid = self.config.user_vectorstores_dir/('b' * 32)
        for directory in (legacy, untouched_uuid, self.config.data_dir):
            directory.mkdir(parents=True, exist_ok=True)
            (directory/'keep').write_text('preserve')
        staging = self.config.upload_dir/self.a['user_id']
        staging.mkdir(); (staging/'partial.txt').write_text('interrupted')
        self.expire()
        with self.app.state.sessions.connect() as db:
            db.execute('DELETE FROM sessions')  # No token row needed to locate the workspace.
        self.assertEqual(DemoPolicy(self.config, SessionStore(self.config)).cleanup()['deleted'], 1)
        self.assertFalse(own.exists()); self.assertFalse(staging.exists())
        self.assertTrue((legacy/'keep').exists()); self.assertTrue((self.config.data_dir/'keep').exists())
        self.assertTrue((untouched_uuid/'keep').exists())
        self.assertEqual(self.client.get('/sessions/current', headers=self.ha).status_code, 401)

    def test_cleanup_defers_active_requests_and_retries_file_errors(self):
        self.assertEqual(self.upload().status_code, 200)
        policy = self.app.state.demo
        owner = self.a['user_id']
        policy.begin(owner, 'generation')
        self.expire()
        self.assertEqual(policy.cleanup()['busy'], 1)
        self.assertTrue(self.config.user_vectorstore_path(owner).exists())
        policy.finish(owner, 'generation')
        with patch('ragchallenge.api.demo_limits.shutil.rmtree', side_effect=PermissionError):
            self.assertEqual(policy.cleanup()['pending'], 1)
        with self.app.state.sessions.connect() as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM workspaces').fetchone()[0], 1)
        self.assertEqual(policy.cleanup()['deleted'], 1)

    def test_cleanup_refuses_traversal_and_default_overlap(self):
        with self.app.state.sessions.connect() as db:
            db.execute('INSERT INTO workspaces VALUES (?, 0)', ('../escape',))
        self.assertEqual(self.app.state.demo.cleanup()['pending'], 1)
        self.config.data_dir = self.config.user_vectorstore_path(self.a['user_id'])
        self.config.data_dir.mkdir(parents=True, exist_ok=True)
        (self.config.data_dir/'sample').write_text('preserve')
        self.expire()
        self.assertEqual(self.app.state.demo.cleanup()['pending'], 2)
        self.assertTrue((self.config.data_dir/'sample').exists())

    def test_cleanup_refuses_linked_directories(self):
        root = self.config.user_vectorstore_path(self.a['user_id'])
        root.mkdir(parents=True, exist_ok=True)
        child = root/'link'
        child.mkdir()
        self.expire()
        from ragchallenge.api import demo_limits
        original = demo_limits._link
        with patch.object(demo_limits, '_link', side_effect=lambda p: p == child or original(p)):
            self.assertEqual(self.app.state.demo.cleanup()['pending'], 1)
        self.assertTrue(child.exists())

    def test_document_and_chunk_quotas_preserve_existing_generation(self):
        self.config.max_workspace_documents = 1
        first = self.upload()
        self.assertEqual(first.status_code, 200, first.text)
        self.assertTrue(self.upload().json()['duplicate'])
        self.assertEqual(self.upload(b'A different document.', 'extra.txt').status_code, 413)
        self.config.max_workspace_chunks = 1
        self.app.state.document_processor.text_splitter._chunk_size = 20
        self.app.state.document_processor.text_splitter._chunk_overlap = 0
        response = self.client.put(f"/documents/{self.a['user_id']}/{first.json()['document_id']}",
            headers=self.ha, files={'file':('facts.txt', b'New replacement words ' * 50)})
        self.assertEqual(response.status_code, 413, response.text)
        listing = self.client.get('/documents/list/' + self.a['user_id'], headers=self.ha).json()
        self.assertEqual(listing['documents'][0]['chunks'], 1)
        self.assertEqual(listing['documents'][0]['status'], 'ready')

    def test_disk_watermarks_and_staging_are_checked_before_embedding(self):
        self.config.max_workspace_disk_bytes = 1
        with patch.object(self.app.state.document_processor, 'get_embeddings') as embed:
            self.assertEqual(self.upload().status_code, 413)
            embed.assert_not_called()
        self.config.max_workspace_disk_bytes = 64 * 1024 * 1024
        self.config.max_demo_disk_bytes = 1
        self.assertEqual(self.upload().status_code, 413)
        self.assertEqual(list(self.config.upload_dir.iterdir()), [])
        self.config.max_demo_disk_bytes = 1024
        with tempfile.TemporaryDirectory(dir=ROOT/'tmp') as staging, patch.dict('os.environ', GRADIO_TEMP_DIR=staging):
            (Path(staging)/'large').write_bytes(b'x' * 2048)
            with self.assertRaises(HTTPException):
                self.app.state.demo.check_disk()
        self.assertGreater(disk_bytes(self.config.storage_root), 0)

    def test_busy_generation_rejection_and_release_over_real_http(self):
        from ragchallenge.api.routers import qa_service
        entered, finish = Event(), Event()
        model = Mock()
        def answer(_):
            entered.set()
            if not finish.wait(10):
                raise RuntimeError('fixture timeout')
            return dict(answer='[MOCK MODE] fixture', question=[], documents=[], sources=[], citations=[])
        model.answer_question.side_effect = answer
        self.config.max_concurrent_generations = 1
        def ask():
            return self.client.post('/generate-answer', headers=self.ha,
                json={'messages':[{'role':'user','content':'Question?'}]})
        with patch.object(qa_service, 'get_rag_model', return_value=model), ThreadPoolExecutor(max_workers=1) as pool:
            running = pool.submit(ask)
            try:
                self.assertTrue(entered.wait(10))
                self.assertEqual(ask().status_code, 429)
            finally:
                finish.set()
            self.assertEqual(running.result().status_code, 200)
            self.assertEqual(ask().status_code, 200)
        self.assertFalse(self.app.state.demo.active)

    def test_busy_ingestion_rejects_before_reading_body_and_cancellation_releases(self):
        policy = self.app.state.demo
        owner = self.a['user_id']
        policy.begin(owner, 'ingestion')
        received = []
        async def receive():
            raise AssertionError('Rejected upload body must not be consumed')
        async def send(message): received.append(message)
        async def unreachable(*_): raise AssertionError('No downstream call')
        scope = dict(type='http', method='POST', scheme='http', path='/documents/upload',
                     query_string=b'', headers=[(b'authorization', self.ha['Authorization'].encode())],
                     server=('test',80), client=('visitor',1))
        middleware = SessionAdmissionMiddleware(unreachable, self.app.state.sessions, policy)
        asyncio.run(middleware(scope, receive, send))
        self.assertEqual(received[0]['status'], 429)
        policy.finish(owner, 'ingestion')
        async def cancelled(*_): raise asyncio.CancelledError()
        middleware = SessionAdmissionMiddleware(cancelled, self.app.state.sessions, policy)
        with self.assertRaises(asyncio.CancelledError):
            asyncio.run(middleware(scope, receive, send))
        self.assertFalse(policy.active)

    def test_persistent_global_and_owner_allowances_count_compare_expansion_retries(self):
        policy = self.app.state.demo
        self.config.rag_query_expansion = True
        self.config.llm_max_retries = 1
        self.assertEqual(policy.request_cost('/generate-answer', 'google'), 3)
        self.assertEqual(policy.request_cost('/generate-answer', 'groq'), 3)
        self.config.max_global_provider_attempts_per_day = 6
        self.config.max_session_provider_attempts_per_day = 6
        for _ in range(2):
            policy.begin(self.a['user_id'], 'generation', 3)
            policy.finish(self.a['user_id'], 'generation')
        # New token and a restarted policy share the exhausted global allowance.
        b = self.client.post('/sessions').json()
        restarted = DemoPolicy(self.config, SessionStore(self.config))
        with self.assertRaises(HTTPException) as caught:
            restarted.begin(b['user_id'], 'generation', 1)
        self.assertEqual(caught.exception.status_code, 429)
        with self.app.state.sessions.connect() as db:
            self.assertIsNone(db.execute('SELECT used FROM demo_usage WHERE bucket=?', ('providers:'+b['user_id'],)).fetchone())

    def test_owner_budget_failure_rolls_back_global_reservation(self):
        policy = self.app.state.demo
        self.config.max_session_provider_attempts_per_day = 1
        with self.assertRaises(HTTPException):
            policy.begin(self.a['user_id'], 'generation', 2)
        with self.app.state.sessions.connect() as db:
            self.assertIsNone(db.execute("SELECT used FROM demo_usage WHERE bucket='providers:global'").fetchone())

    def test_usage_allowance_resets_at_utc_midnight(self):
        self.config.max_global_provider_attempts_per_day = 1
        policy = self.app.state.demo
        with patch('ragchallenge.api.demo_limits.datetime') as clock:
            clock.now.return_value = datetime(2026, 1, 1, tzinfo=timezone.utc)
            policy.begin(self.a['user_id'], 'generation', 1)
            policy.finish(self.a['user_id'], 'generation')
            with self.assertRaises(HTTPException):
                policy.begin(self.a['user_id'], 'generation', 1)
            clock.now.return_value += timedelta(days=1)
            policy.begin(self.a['user_id'], 'generation', 1)
            policy.finish(self.a['user_id'], 'generation')

    def test_http_allowance_blocks_second_provider_even_with_a_new_session(self):
        from ragchallenge.api.routers import qa_service
        self.config.max_global_provider_attempts_per_day = 2
        model = Mock()
        model.answer_question.return_value = dict(answer='[MOCK MODE] fixture', question=[], documents=[], sources=[], citations=[])
        with patch.object(qa_service, 'get_rag_model', return_value=model), patch.object(qa_service, 'get_answer_llm'):
            body = {'messages':[{'role':'user','content':'Question?'}]}
            first = self.client.post('/generate-answer?provider=google', headers=self.ha, json=body)
            self.assertEqual(first.status_code, 200, first.text)
            b = self.client.post('/sessions').json()
            second = self.client.post('/generate-answer?provider=groq',
                headers={'Authorization':'Bearer '+b['token']}, json=body)
            self.assertEqual(second.status_code, 429, second.text)
            self.assertIn('no-store', second.headers['cache-control'])
            self.assertEqual(model.answer_question.call_count, 1)

    def test_oversized_generation_and_expired_requests_never_reach_model(self):
        from ragchallenge.api.routers import qa_service
        self.config.max_generation_body_bytes = 20
        with patch.object(qa_service, 'get_rag_model') as get:
            response = self.client.post('/generate-answer', headers=self.ha,
                json={'messages':[{'role':'user','content':'Question?'}]})
            self.assertEqual(response.status_code, 413)
            self.expire()
            self.assertEqual(self.client.get('/sessions/current', headers=self.ha).status_code, 401)
            get.assert_not_called()

    def test_creation_cap_survives_restart_and_ignores_spoofed_forwarding(self):
        self.config.max_sessions_per_day = 1  # setUp already created one
        with self.assertRaises(HTTPException):
            SessionStore(self.config).create()
        self.config.max_sessions_per_day = 100
        self.config.session_creations_per_minute = 1
        self.app.state.sessions.limits.clear()
        self.assertEqual(self.client.post('/sessions', headers={'X-Forwarded-For':'1.1.1.1'}).status_code, 200)
        self.assertEqual(self.client.post('/sessions', headers={'X-Forwarded-For':'2.2.2.2'}).status_code, 429)

    def test_periodic_cleanup_and_restart_sweep(self):
        self.app.state.demo.config.cleanup_interval_seconds = 1
        # The loop may already be waiting on the original interval. Restart it.
        self.client.__exit__(None, None, None)
        self.client = TestClient(self.app).__enter__()
        self.expire()
        deadline = time.monotonic() + 6
        while time.monotonic() < deadline:
            with self.app.state.sessions.connect() as db:
                remaining = db.execute('SELECT COUNT(*) FROM workspaces').fetchone()[0]
            if not remaining: break
            time.sleep(.1)
        self.assertEqual(remaining, 0)

    def test_startup_sweep_finds_expired_workspace_after_restart(self):
        directory = self.config.user_vectorstore_path(self.a['user_id'])
        directory.mkdir(parents=True); (directory/'synthetic').write_text('expired')
        self.expire()
        self.client.__exit__(None, None, None)
        self.client = TestClient(api.create_app(self.config)).__enter__()
        self.assertFalse(directory.exists())
        self.assertEqual(self.client.get('/sessions/current', headers=self.ha).status_code, 401)


class WorkspaceRecoveryTests(unittest.TestCase):
    def test_staging_cleanup_uses_full_elapsed_days_and_waits_for_callbacks(self):
        from ragchallenge.gui.cache_cleanup import cleanup_staging, cache_activity
        with tempfile.TemporaryDirectory(dir=ROOT/'tmp') as folder:
            root = Path(folder)/'gradio'
            root.mkdir()
            old, fresh = root/'orphan.txt', root/'current.txt'
            old.write_text('expired synthetic upload'); fresh.write_text('current synthetic upload')
            os.utime(old, (time.time()-2*86400, time.time()-2*86400))
            with cache_activity():
                self.assertEqual(cleanup_staging(root, 86400), set())
            self.assertIn(str(old), cleanup_staging(root, 86400))
            self.assertFalse(old.exists()); self.assertTrue(fresh.exists())
            with self.assertRaises(ValueError):
                cleanup_staging(Path(folder), 86400)

    def test_expired_ui_requires_deliberate_reset_and_clears_previous_content(self):
        from ragchallenge.gui import enhanced_main as gui
        old = dict(user_id='old', token='old-private-token', expires_at=0)
        work = Mock()
        with self.assertRaises(Exception) as caught:
            gui.browser_callback(work)(old)
        self.assertIn('Start new workspace', str(caught.exception))
        work.assert_not_called()
        fresh = dict(user_id='new', token='new-private-token', expires_at=time.time()+86400)
        with patch.object(gui.http_requests, 'post', return_value=Mock(status_code=200, json=lambda:fresh)), \
             patch.object(gui.http_requests, 'delete', return_value=Mock(status_code=200)) as revoke:
            result = gui.start_new_workspace(old)
        self.assertEqual(result[0], fresh)
        self.assertEqual(len(result), 16)
        self.assertIn('not recovered', result[1])
        self.assertTrue(all(value in ('', None, False) for value in result[2:]))
        self.assertIn('old-private-token', revoke.call_args.kwargs['headers']['Authorization'])
