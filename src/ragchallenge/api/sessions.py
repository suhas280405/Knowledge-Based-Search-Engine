"""Anonymous bearer sessions: only token holders may access their workspace."""
import hashlib
import secrets
import sqlite3
import time
import uuid
from threading import Lock
from contextlib import contextmanager
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse


class SessionStore:
    def __init__(self, config):
        self.config = config
        self.lock = Lock()
        self.limits = {}

    @contextmanager
    def connect(self):
        self.config.storage_root.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.config.storage_root / 'sessions.sqlite3')
        db.execute('CREATE TABLE IF NOT EXISTS sessions (digest TEXT PRIMARY KEY, owner TEXT, expires REAL)')
        try:
            with db:
                yield db
        finally:
            db.close()

    def create(self):
        token = secrets.token_urlsafe(32)
        owner = uuid.uuid4().hex
        with self.connect() as db:
            db.execute('DELETE FROM sessions WHERE expires < ?', (time.time(),))
            db.execute('INSERT INTO sessions VALUES (?, ?, ?)',
                       (self.digest(token), owner, time.time() + self.config.session_ttl_seconds))
        return {'token': token, 'user_id': owner}

    @staticmethod
    def digest(token):
        return hashlib.sha256(token.encode()).hexdigest()

    def resolve(self, token):
        with self.connect() as db:
            row = db.execute('SELECT owner FROM sessions WHERE digest=? AND expires>?',
                             (self.digest(token), time.time())).fetchone()
        return row[0] if row else None

    def revoke(self, token):
        with self.connect() as db:
            db.execute('DELETE FROM sessions WHERE digest=?', (self.digest(token),))

    def allowed(self, key, limit):
        now = time.monotonic()
        with self.lock:
            # Bound memory by dropping expired windows.
            self.limits = {k:v for k,v in self.limits.items() if now-v[0] < 60}
            start, count = self.limits.get(key, (now, 0))
            self.limits[key] = (start, count + 1)
            return count < limit


router = APIRouter()

@router.post('/sessions')
def create_session(request: Request):
    store = request.app.state.sessions
    host = request.client.host if request.client else 'local'
    if not store.allowed(('create', host), store.config.session_creations_per_minute):
        return JSONResponse({'detail':'Too many new sessions; retry later'}, status_code=429)
    return JSONResponse(store.create(), headers={'Cache-Control':'no-store'})

@router.delete('/sessions/current')
def revoke_session(request: Request):
    request.app.state.sessions.revoke(request.state.session_token)
    return {'status':'ended'}


def install_sessions(app, config):
    app.state.sessions = SessionStore(config)
    app.include_router(router)

    @app.middleware('http')
    async def enforce_session(request, call_next):
        path = request.url.path
        protected = path.startswith('/documents/') or path.startswith('/generate-') or path == '/expand-query' or path == '/sessions/current'
        if protected:
            authorization = request.headers.get('authorization', '')
            token = authorization[7:] if authorization.startswith('Bearer ') else ''
            owner = app.state.sessions.resolve(token) if token and len(token) <= 128 else None
            if not owner:
                return JSONResponse({'detail':'Start an anonymous session first'}, status_code=401)
            request.state.owner = owner
            request.state.session_token = token
            supplied = request.query_params.getlist('user_id')
            if path.startswith('/documents/'):
                parts = path.split('/')
                if parts[2] == 'list' or parts[2] == 'clear':
                    supplied.append(parts[3] if len(parts)>3 else '')
                elif parts[2] == 'vectorstore':
                    supplied.append(parts[4] if len(parts)>4 else '')
                elif parts[2] not in ('upload', 'upload-multiple'):
                    supplied.append(parts[2])
            if any(value != owner for value in supplied):
                return JSONResponse({'detail':'Workspace access denied'}, status_code=403)
            if not app.state.sessions.allowed(('request', owner), config.session_requests_per_minute):
                return JSONResponse({'detail':'Session request limit reached'}, status_code=429)
        response = await call_next(request)
        if protected:
            response.headers['Cache-Control'] = 'no-store'
        return response
