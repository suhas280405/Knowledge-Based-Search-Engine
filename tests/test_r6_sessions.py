"""Real anonymous session authorization; raw clients never auto-authorize."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from ragchallenge.api import api, storage
from ragchallenge.api.config import Settings
from ragchallenge.api.sessions import SessionStore
from test_r3_documents import FixtureEmbeddings

class SessionIsolationTests(unittest.TestCase):
    def test_two_sessions_ownership_revocation_restart_and_limits(self):
        root=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory(dir=root/'tmp',prefix='r6-') as temp:
            config=Settings(_env_file=None,storage_root=Path(temp),llm_provider='mock')
            app=api.create_app(config)
            try:
                with patch.object(storage,'_load_embeddings',return_value=FixtureEmbeddings()), TestClient(app) as client:
                    self.assertEqual(client.get('/documents/list/alice').status_code,401)
                    a=client.post('/sessions').json(); b=client.post('/sessions').json()
                    ha={'Authorization':'Bearer '+a['token']}; hb={'Authorization':'Bearer '+b['token']}
                    self.assertNotEqual(a['user_id'],b['user_id'])
                    self.assertEqual(SessionStore(config).resolve(a['token']),a['user_id'])
                    upload=client.post('/documents/upload',headers=ha,files={'file':('secret.txt',b'Alice owns Cedar.')})
                    self.assertEqual(upload.status_code,200,upload.text)
                    doc=upload.json()['document_id']
                    for method,path in [('GET',f"/documents/list/{a['user_id']}"),
                        ('GET',f"/documents/vectorstore/info/{a['user_id']}"),
                        ('DELETE',f"/documents/{a['user_id']}/{doc}"),
                        ('POST',f"/documents/clear/{a['user_id']}?confirm=true")]:
                        self.assertEqual(client.request(method,path,headers=hb).status_code,403)
                    self.assertEqual(client.put(f"/documents/{a['user_id']}/{doc}",headers=hb,files={'file':('x.txt',b'Overwrite')}).status_code,403)
                    from ragchallenge.api import rag
                    with patch.object(rag,'config',config):
                        result=client.post('/generate-answer-personal',headers=hb,params={'user_id':b['user_id']},json={'messages':[{'role':'user','content':'Who owns Cedar?'}]})
                        self.assertEqual(result.status_code,200,result.text)
                        self.assertEqual(result.json()['sources'],[])
                    for combined in (False,True):
                        result=client.post('/generate-answer',headers=hb,params={'user_id':a['user_id'],'use_combined':combined},json={'messages':[{'role':'user','content':'Who owns Cedar?'}]})
                        self.assertEqual(result.status_code,403)
                    self.assertEqual(client.post('/documents/upload',headers=hb,params={'user_id':'../escape'},files={'file':('x.txt',b'x')}).status_code,403)
                    self.assertEqual(client.get('/documents/list/'+b['user_id'],headers=hb).json()['documents'],[])
                    self.assertEqual(client.get('/documents/list/'+a['user_id'],headers=ha).json()['total_documents'],1)
                    with app.state.sessions.connect() as db:
                        self.assertNotIn(a['token'],str(db.execute('SELECT * FROM sessions').fetchall()))
                    self.assertEqual(client.delete('/sessions/current',headers=ha).status_code,200)
                    self.assertEqual(client.get('/documents/list/'+a['user_id'],headers=ha).status_code,401)
                    config.session_requests_per_minute=1
                    app.state.sessions.limits.clear()
                    self.assertEqual(client.get('/documents/list/'+b['user_id'],headers=hb).status_code,200)
                    self.assertEqual(client.get('/documents/list/'+b['user_id'],headers=hb).status_code,429)
                    with app.state.sessions.connect() as db:
                        db.execute('UPDATE sessions SET expires=0')
                    self.assertIsNone(SessionStore(config).resolve(b['token']))
            finally:
                from chromadb.api.shared_system_client import SharedSystemClient
                for identifier,system in list(SharedSystemClient._identifier_to_system.items()):
                    if str(identifier).startswith(temp):
                        system.stop(); del SharedSystemClient._identifier_to_system[identifier]
                import gc
                gc.collect()

    def test_browser_state_is_separate_and_context_is_reset(self):
        from ragchallenge.gui import enhanced_main as gui
        wrapped=gui.browser_callback(lambda:gui.get_session()['user_id'])
        a={'token':'a','user_id':'a'}; b={'token':'b','user_id':'b'}
        self.assertEqual(wrapped(a),('a',a))
        self.assertEqual(wrapped(b),('b',b))
        # State does not leak out of the callback context.
        with self.assertRaises(RuntimeError):
            marker=gui._current_session.set(None)
            try: gui.get_session()
            finally: gui._current_session.reset(marker)
