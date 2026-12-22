"""Anonymous bearer sessions: only token holders may access their workspace."""
import hashlib
import secrets
import sqlite3
import time
import uuid
from threading import Lock
from contextlib import contextmanager
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse


class SessionStore:
    def __init__(self, config):
        self.config = config
        self.lock = Lock()
        self.limits = {}

    @contextmanager
    def connect(self):
        if self.config.storage_provider == 'supabase':
            from .supabase_storage import connect
            with connect(self.config) as connection:
                yield PostgresSessionConnection(connection)
            return
        self.config.storage_root.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.config.storage_root / 'sessions.sqlite3')
        db.execute('CREATE TABLE IF NOT EXISTS sessions (digest TEXT PRIMARY KEY, owner TEXT, expires REAL)')
        db.execute('CREATE TABLE IF NOT EXISTS workspaces (owner TEXT PRIMARY KEY, expires REAL NOT NULL)')
        db.execute('CREATE TABLE IF NOT EXISTS demo_usage (day TEXT, bucket TEXT, used INTEGER, PRIMARY KEY(day,bucket))')
        try:
            with db:
                yield db
        finally:
            db.close()

    def create(self):
        token = secrets.token_urlsafe(32)
        owner = uuid.uuid4().hex
        expires = time.time() + self.config.session_ttl_seconds
        with self.connect() as db:
            from .demo_limits import consume
            db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT COUNT(*) FROM workspaces').fetchone()[0] >= self.config.max_tracked_workspaces:
                raise HTTPException(429, 'Demo workspace capacity reached; retry after cleanup')
            consume(db, 'sessions', 1, self.config.max_sessions_per_day)
            db.execute('DELETE FROM sessions WHERE expires < ?', (time.time(),))
            db.execute('INSERT INTO sessions VALUES (?, ?, ?)',
                       (self.digest(token), owner, expires))
            db.execute('INSERT INTO workspaces VALUES (?, ?)', (owner, expires))
        return {'token': token, 'user_id': owner, 'expires_at': expires,
                'retention_seconds': self.config.session_ttl_seconds}

    @staticmethod
    def digest(token):
        return hashlib.sha256(token.encode()).hexdigest()

    def resolve(self, token):
        with self.connect() as db:
            row = db.execute('SELECT s.owner FROM sessions s LEFT JOIN workspaces w ON s.owner=w.owner '
                             'WHERE s.digest=? AND s.expires>? AND COALESCE(w.expires,s.expires)>?',
                             (self.digest(token), time.time(), time.time())).fetchone()
        return row[0] if row else None

    def revoke(self, token):
        with self.connect() as db:
            db.execute('UPDATE workspaces SET expires=? WHERE owner=(SELECT owner FROM sessions WHERE digest=?)',
                       (time.time(), self.digest(token)))
            db.execute('DELETE FROM sessions WHERE digest=?', (self.digest(token),))

    def allowed(self, key, limit):
        now = time.monotonic()
        with self.lock:
            # Bound memory by dropping expired windows.
            self.limits = {k:v for k,v in self.limits.items() if now-v[0] < 60}
            start, count = self.limits.get(key, (now, 0))
            self.limits[key] = (start, count + 1)
            return count < limit


class PostgresSessionConnection:
    """Adapt the small session/quota SQL surface to Postgres transactions."""
    def __init__(self, connection):
        self.connection = connection

    def execute(self, statement, parameters=()):
        if statement == 'BEGIN IMMEDIATE':
            # Serialize quota and session creation across transactions.
            return self.connection.execute("SELECT pg_advisory_xact_lock(hashtextextended('knowledge-demo-quota',0))")
        return self.connection.execute(statement.replace('?', '%s'), parameters)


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


@router.get('/sessions/current')
def current_session(request: Request):
    with request.app.state.sessions.connect() as db:
        row = db.execute('SELECT expires FROM sessions WHERE digest=?',
                         (request.app.state.sessions.digest(request.state.session_token),)).fetchone()
    return {'user_id': request.state.owner, 'expires_at': row[0]}


def install_sessions(app, config):
    from .demo_limits import DemoPolicy
    app.state.sessions = SessionStore(config)
    app.state.demo = DemoPolicy(config, app.state.sessions)
    app.include_router(router)
    app.add_middleware(SessionAdmissionMiddleware, store=app.state.sessions, policy=app.state.demo)


class SessionAdmissionMiddleware:
    def __init__(self, app, store, policy):
        self.app, self.store, self.policy = app, store, policy

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        request = Request(scope)
        path = request.url.path
        if path == '/ready':
            try:
                self.policy.begin('__readiness__', 'readiness')
            except HTTPException as exc:
                return await JSONResponse({'detail':exc.detail}, status_code=exc.status_code,
                                          headers={'Retry-After':'5'})(scope, receive, send)
            try:
                return await self.app(scope, receive, send)
            finally:
                self.policy.finish('__readiness__', 'readiness')
        protected = path.startswith('/documents/') or path.startswith('/generate-') or path == '/expand-query' or path == '/sessions/current'
        if not protected:
            return await self.app(scope, receive, send)
        owner, admitted = None, False
        kind = ('generation' if path.startswith('/generate-') or path == '/expand-query'
                else 'ingestion' if path.startswith('/documents/') and request.method in ('POST', 'PUT', 'DELETE')
                else 'metadata')
        try:
            authorization = request.headers.get('authorization', '')
            token = authorization[7:] if authorization.startswith('Bearer ') else ''
            # Resolve and pin atomically against cleanup. Never trust forwarded IP headers.
            with self.policy.lock:
                owner = self.store.resolve(token) if token and len(token) <= 128 else None
                if not owner:
                    raise HTTPException(401, 'Workspace expired or unavailable; start a new anonymous workspace')
                supplied = request.query_params.getlist('user_id')
                if path.startswith('/documents/'):
                    parts = path.split('/')
                    if parts[2] in ('list', 'clear'):
                        supplied.append(parts[3] if len(parts)>3 else '')
                    elif parts[2] == 'vectorstore':
                        supplied.append(parts[4] if len(parts)>4 else '')
                    elif parts[2] not in ('upload', 'upload-multiple'):
                        supplied.append(parts[2])
                if any(value != owner for value in supplied):
                    raise HTTPException(403, 'Workspace access denied')
                if not self.store.allowed(('request', owner), self.store.config.session_requests_per_minute):
                    raise HTTPException(429, 'Session request limit reached; retry shortly')
                allowance = self.policy.request_cost(path, request.query_params.get('provider')) if kind == 'generation' else 0
                self.policy.begin(owner, kind, allowance)
                admitted = True
                request.state.owner, request.state.session_token = owner, token
            async def private_send(message):
                if message['type'] == 'http.response.start':
                    message['headers'] = list(message.get('headers', [])) + [(b'cache-control', b'no-store')]
                await send(message)
            await self.app(scope, receive, private_send)
        except HTTPException as exc:
            await JSONResponse({'detail':exc.detail}, status_code=exc.status_code,
                headers={'Cache-Control':'no-store', **({'Retry-After':'5'} if exc.status_code == 429 else {})})(scope, receive, send)
        finally:
            if admitted:
                self.policy.finish(owner, kind)
