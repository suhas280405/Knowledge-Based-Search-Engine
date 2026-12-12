"""Durable document records and a cross-process mutation lock per collection.

The catalog publishes a generation only after all its vectors are written.
Pending attempts are a recovery journal, not evidence that indexing succeeded.
"""
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3


def now():
    return datetime.now(timezone.utc).isoformat()


class DocumentCatalog:
    def __init__(self, directory, collection, timeout=30):
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        suffix = hashlib.sha256(collection.encode()).hexdigest()[:16]
        self.path = directory / f'documents-{suffix}.sqlite3'
        self.lock_path = directory / f'lifecycle-{suffix}.sqlite3'
        self.timeout = timeout
        with closing(self.connect()) as conn, conn:
            conn.execute('CREATE TABLE IF NOT EXISTS documents (document_id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, payload TEXT NOT NULL)')
            conn.execute('CREATE TABLE IF NOT EXISTS attempts (document_id TEXT PRIMARY KEY, payload TEXT NOT NULL)')

    def connect(self):
        return sqlite3.connect(self.path, timeout=self.timeout)

    @contextmanager
    def mutation(self):
        # A separate SQLite writer lock lets catalog state commits remain visible
        # to readers during slow embedding calls. The OS releases it on a crash.
        with closing(sqlite3.connect(self.lock_path, timeout=self.timeout)) as conn:
            conn.execute('BEGIN IMMEDIATE')
            try:
                yield
            finally:
                conn.rollback()

    def get(self, document_id):
        with closing(self.connect()) as conn:
            row = conn.execute('SELECT payload FROM documents WHERE document_id=?', (document_id,)).fetchone()
        return json.loads(row[0]) if row else None

    def all(self, owner_id=None):
        with closing(self.connect()) as conn:
            rows = conn.execute('SELECT payload FROM documents' if owner_id is None else
                                'SELECT payload FROM documents WHERE owner_id=?',
                                () if owner_id is None else (owner_id,)).fetchall()
        return sorted((json.loads(row[0]) for row in rows), key=lambda r: (r['created_at'], r['document_id']))

    def attempts(self):
        with closing(self.connect()) as conn:
            rows = conn.execute('SELECT payload FROM attempts').fetchall()
        return [json.loads(row[0]) for row in rows]

    def write(self, record, attempt='keep'):
        with closing(self.connect()) as conn, conn:
            conn.execute('INSERT INTO documents VALUES (?, ?, ?) ON CONFLICT(document_id) DO UPDATE SET owner_id=excluded.owner_id, payload=excluded.payload',
                         (record['document_id'], record['owner_id'], json.dumps(record)))
            if attempt is None:
                conn.execute('DELETE FROM attempts WHERE document_id=?', (record['document_id'],))
            elif attempt != 'keep':
                conn.execute('INSERT OR REPLACE INTO attempts VALUES (?, ?)',
                             (record['document_id'], json.dumps(attempt)))

    def remove(self, document_id):
        with closing(self.connect()) as conn, conn:
            conn.execute('DELETE FROM attempts WHERE document_id=?', (document_id,))
            conn.execute('DELETE FROM documents WHERE document_id=?', (document_id,))

    def mark_deleting(self, records):
        with closing(self.connect()) as conn, conn:
            for record in records:
                record.update(status='deleting', updated_at=now())
                conn.execute('UPDATE documents SET payload=? WHERE document_id=?',
                             (json.dumps(record), record['document_id']))

    def visibility(self):
        records = self.all()
        by_id = {r['document_id']: r for r in records}
        # Legacy vectors can still lack managed metadata after an interrupted
        # adoption. Their original vector IDs remain in their document record.
        legacy_ids = {chunk: r for r in records if r.get('legacy') for chunk in r['chunk_ids']}
        return by_id, legacy_ids
