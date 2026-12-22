"""Postgres-backed demo state; credentials stay exclusively on the backend.

The SQL schema is installed separately by scripts/supabase_schema.sql. Collection
namespaces isolate the shared samples and each server-generated workspace.
"""
from contextlib import contextmanager
from functools import lru_cache
import json
from pathlib import Path
import time
from urllib.parse import unquote, urlsplit

from langchain_core.documents import Document
import psycopg
from psycopg_pool import ConnectionPool
from psycopg.types.json import Jsonb


@lru_cache(maxsize=2)
def _pool(url):
    if not url:
        raise ValueError('SUPABASE_DATABASE_URL is required for Supabase storage')
    parts = urlsplit(url)
    if parts.scheme not in ('postgres', 'postgresql') or not parts.hostname or not parts.username or parts.password is None:
        raise ValueError('SUPABASE_DATABASE_URL has an invalid format')
    return ConnectionPool(conninfo='', min_size=1, max_size=4, timeout=15,
        kwargs={'host': parts.hostname, 'port': parts.port or 5432,
                'user': unquote(parts.username), 'password': unquote(parts.password),
                'dbname': unquote(parts.path.lstrip('/')), 'sslmode': 'require', 'connect_timeout': 10,
                'options': '-c search_path=knowledge_demo,extensions,public'}, open=True)


@contextmanager
def connect(config):
    url = config.supabase_database_url.get_secret_value().strip()
    try:
        with _pool(url).connection() as connection:
            yield connection
    except psycopg.Error:
        raise RuntimeError('Supabase database operation failed') from None


def namespace_for(path, config):
    path = Path(path).resolve()
    if path == config.data_dir.resolve():
        return '__default__'
    root = config.user_vectorstores_dir.resolve()
    if path.parent != root or not path.name:
        raise ValueError('Invalid workspace vector-store path')
    return path.name


class PostgresCatalog:
    def __init__(self, config, namespace):
        self.config, self.namespace = config, namespace

    @contextmanager
    def mutation(self):
        # A separate session lock keeps published catalog commits readable while
        # remote embedding requests run. Session pooling is required.
        with connect(self.config) as conn:
            deadline = time.monotonic() + self.config.document_lock_timeout
            while not conn.execute('SELECT pg_try_advisory_lock(hashtextextended(%s, 0))',
                                   ('knowledge-demo:' + self.namespace,)).fetchone()[0]:
                if time.monotonic() >= deadline:
                    raise TimeoutError('Document catalog is busy')
                time.sleep(.05)
            try:
                yield
            finally:
                conn.execute('SELECT pg_advisory_unlock(hashtextextended(%s, 0))',
                             ('knowledge-demo:' + self.namespace,))

    def get(self, document_id):
        with connect(self.config) as conn:
            row = conn.execute('SELECT payload FROM documents WHERE namespace=%s AND document_id=%s',
                               (self.namespace, document_id)).fetchone()
            return row[0] if row else None

    def all(self, owner_id=None):
        with connect(self.config) as conn:
            if owner_id is None:
                rows = conn.execute('SELECT payload FROM documents WHERE namespace=%s', (self.namespace,)).fetchall()
            else:
                rows = conn.execute('SELECT payload FROM documents WHERE namespace=%s AND owner_id=%s',
                                    (self.namespace, owner_id)).fetchall()
        return sorted((row[0] for row in rows), key=lambda r: (r['created_at'], r['document_id']))

    def attempts(self):
        with connect(self.config) as conn:
            return [r[0] for r in conn.execute('SELECT payload FROM attempts WHERE namespace=%s', (self.namespace,))]

    def write(self, record, attempt='keep'):
        with connect(self.config) as conn:
            conn.execute('INSERT INTO documents(namespace,document_id,owner_id,payload) VALUES (%s,%s,%s,%s) '
                         'ON CONFLICT(namespace,document_id) DO UPDATE SET owner_id=excluded.owner_id,payload=excluded.payload',
                         (self.namespace, record['document_id'], record['owner_id'], Jsonb(record)))
            if attempt is None:
                conn.execute('DELETE FROM attempts WHERE namespace=%s AND document_id=%s',
                             (self.namespace, record['document_id']))
            elif attempt != 'keep':
                conn.execute('INSERT INTO attempts(namespace,document_id,payload) VALUES (%s,%s,%s) '
                             'ON CONFLICT(namespace,document_id) DO UPDATE SET payload=excluded.payload',
                             (self.namespace, record['document_id'], Jsonb(attempt)))

    def remove(self, document_id):
        with connect(self.config) as conn:
            conn.execute('DELETE FROM attempts WHERE namespace=%s AND document_id=%s', (self.namespace, document_id))
            conn.execute('DELETE FROM documents WHERE namespace=%s AND document_id=%s', (self.namespace, document_id))

    def mark_deleting(self, records):
        from .document_catalog import now
        with connect(self.config) as conn:
            for record in records:
                record.update(status='deleting', updated_at=now())
                conn.execute('UPDATE documents SET payload=%s WHERE namespace=%s AND document_id=%s',
                             (Jsonb(record), self.namespace, record['document_id']))


class PostgresVectorStore:
    def __init__(self, config, namespace, embeddings=None):
        self.config, self.namespace, self.embeddings = config, namespace, embeddings
        self.catalog = PostgresCatalog(config, namespace)
        self._collection = self

    def get(self, include=None, limit=None):
        with connect(self.config) as conn:
            rows = conn.execute('SELECT id,content,metadata FROM chunks WHERE namespace=%s ORDER BY id LIMIT %s',
                                (self.namespace, limit)).fetchall()
        return {'ids': [r[0] for r in rows], 'documents': [r[1] for r in rows], 'metadatas': [r[2] for r in rows]}

    def update(self, ids, metadatas):
        with connect(self.config) as conn:
            for id_, meta in zip(ids, metadatas):
                conn.execute('UPDATE chunks SET metadata=%s WHERE namespace=%s AND id=%s',
                             (Jsonb(meta), self.namespace, id_))

    def add_documents(self, documents, ids):
        vectors = self.embeddings.embed_documents([d.page_content for d in documents])
        if len(vectors) != len(documents):
            raise ValueError('Embedding count mismatch')
        with connect(self.config) as conn:
            with conn.cursor() as cursor:
                cursor.executemany('INSERT INTO chunks(namespace,id,content,metadata,embedding) VALUES '
                    '(%s,%s,%s,%s,%s::extensions.vector)',
                    [(self.namespace, id_, doc.page_content, Jsonb(doc.metadata), json.dumps(vector))
                     for id_, doc, vector in zip(ids, documents, vectors)])
        return ids

    def delete(self, ids):
        if ids:
            with connect(self.config) as conn:
                conn.execute('DELETE FROM chunks WHERE namespace=%s AND id=ANY(%s)', (self.namespace, ids))

    def similarity_search_with_score(self, query, k=4):
        vector = json.dumps(self.embeddings.embed_query(query))
        with connect(self.config) as conn:
            rows = conn.execute('SELECT c.id,c.content,c.metadata, '
                'power(c.embedding OPERATOR(extensions.<->) %s::extensions.vector,2) AS distance '
                'FROM chunks c JOIN documents d ON d.namespace=c.namespace '
                "AND d.document_id=c.metadata->>'document_id' "
                "WHERE c.namespace=%s AND d.payload->>'status'='ready' "
                "AND d.payload->>'generation'=c.metadata->>'generation' "
                "AND d.owner_id=c.metadata->>'owner_id' ORDER BY distance LIMIT %s",
                (vector, self.namespace, k)).fetchall()
        return [(Document(id=id_, page_content=text, metadata=meta), float(distance))
                for id_, text, meta, distance in rows]

    def similarity_search(self, query, k=4):
        return [doc for doc, _ in self.similarity_search_with_score(query, k)]
