"""Authenticated client fixtures for pre-session lifecycle tests, not security tests."""
from fastapi.testclient import TestClient as BaseClient

class TestClient(BaseClient):
    def request(self, method, url, **kwargs):
        path = str(url).split('?')[0]
        if path.startswith(('/documents/', '/generate-', '/expand-query')):
            params = kwargs.get('params') or {}
            owner = params.get('user_id', 'alice') if isinstance(params, dict) else 'alice'
            parts = path.split('/')
            if path.startswith('/documents/'):
                if parts[2] in ('list','clear') and len(parts)>3: owner=parts[3]
                elif parts[2]=='vectorstore' and len(parts)>4: owner=parts[4]
                elif parts[2] not in ('upload','upload-multiple'): owner=parts[2]
            session = self.app.state.sessions.create()
            with self.app.state.sessions.connect() as db:
                db.execute('UPDATE sessions SET owner=? WHERE digest=?',
                    (owner,self.app.state.sessions.digest(session['token'])))
            kwargs['headers'] = dict(kwargs.get('headers') or {}, Authorization='Bearer '+session['token'])
        return super().request(method,url,**kwargs)
