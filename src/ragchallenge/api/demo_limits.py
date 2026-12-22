"""Small, single-process demo admission gate and safe registered-workspace cleanup.

SQLite usage allowances survive restart. Admission/cleanup coordination assumes
exactly one API worker; this is deliberately not a distributed task system.
"""
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta
import gc
import logging
import os
from pathlib import Path
import re
import shutil
from threading import RLock
import time

from fastapi import HTTPException

logger = logging.getLogger(__name__)


def disk_bytes(directory):
    """Do not follow symlinks/junctions while measuring managed storage."""
    directory = Path(directory)
    total = 0
    def unreadable(exc):
        if not isinstance(exc, FileNotFoundError):
            raise exc
    for root, dirs, files in os.walk(directory, followlinks=False, onerror=unreadable):
        dirs[:] = [d for d in dirs if not _link(Path(root) / d)]
        for name in files:
            path = Path(root) / name
            try:
                if not _link(path):
                    total += path.stat().st_size
            except FileNotFoundError:
                pass  # Temporary files can disappear during measurement.
    return total


def _link(path):
    return path.is_symlink() or path.is_junction()


def consume(db, bucket, amount, limit):
    day = datetime.now(timezone.utc).date().isoformat()
    row = db.execute('SELECT used FROM demo_usage WHERE day=? AND bucket=?', (day, bucket)).fetchone()
    used = row[0] if row else 0
    if used + amount > limit:
        raise HTTPException(429, 'Demo daily usage allowance reached; try again after 00:00 UTC')
    db.execute('INSERT INTO demo_usage VALUES (?, ?, ?) ON CONFLICT(day,bucket) DO UPDATE SET used=excluded.used',
               (day, bucket, used + amount))
    oldest = (datetime.now(timezone.utc).date() - timedelta(days=1)).isoformat()
    db.execute('DELETE FROM demo_usage WHERE day < ?', (oldest,))


class DemoPolicy:
    def __init__(self, config, sessions):
        self.config, self.sessions = config, sessions
        self.lock = RLock()
        self.active = Counter()
        self.busy = Counter()

    def begin(self, owner, kind, allowance=0):
        with self.lock:
            cap = (self.config.max_concurrent_ingestions if kind == 'ingestion'
                   else self.config.max_concurrent_generations if kind == 'generation'
                   else 1 if kind == 'readiness'
                   else self.config.max_active_requests)
            if sum(self.active.values()) >= self.config.max_active_requests or self.busy[kind] >= cap:
                raise HTTPException(429, 'The demo is busy; please retry shortly')
            if allowance:
                with self.sessions.connect() as db:
                    db.execute('BEGIN IMMEDIATE')
                    consume(db, 'providers:global', allowance, self.config.max_global_provider_attempts_per_day)
                    consume(db, 'providers:' + owner, allowance, self.config.max_session_provider_attempts_per_day)
            self.active[owner] += 1
            self.busy[kind] += 1

    def finish(self, owner, kind):
        with self.lock:
            self.active[owner] -= 1
            if not self.active[owner]:
                del self.active[owner]
            self.busy[kind] -= 1

    def request_cost(self, path, provider):
        """Reserve worst-case provider attempts, including retries, before work.

        Unused reservations are deliberately not refunded (abstention/errors may
        use fewer calls). This is an allowance, not a token counter or dollar cap.
        """
        live = provider in ('google', 'groq') or self.config.llm_provider != 'mock'
        if not live:
            return 0
        if path == '/expand-query':
            return 1  # Expansion has retries disabled.
        multiplier = 3 if path.startswith('/generate-answer') else 1
        return multiplier * (1 + self.config.llm_max_retries) + (
            int(self.config.rag_query_expansion) if path.startswith('/generate-answer') else 0)

    def check_disk(self, directory=None, reserve=0):
        config = self.config
        roots = [config.storage_root]
        staging = os.environ.get('GRADIO_TEMP_DIR')
        if staging and not Path(staging).resolve().is_relative_to(config.storage_root.resolve()):
            roots.append(Path(staging))
        if sum(disk_bytes(p) for p in roots) + reserve > config.max_demo_disk_bytes:
            raise HTTPException(413, 'Demo storage is full; delete documents or retry after cleanup')
        if directory and disk_bytes(directory) + reserve > config.max_workspace_disk_bytes:
            raise HTTPException(413, 'Workspace storage allowance reached; delete documents first')
        if config.storage_provider == 'supabase':
            from .supabase_storage import connect, namespace_for
            with connect(config) as db:
                size = db.execute('SELECT pg_database_size(current_database())').fetchone()[0]
                if size + reserve > config.supabase_max_database_bytes:
                    raise HTTPException(413, 'Demo database storage allowance reached; retry after cleanup')
                if directory:
                    namespace = namespace_for(directory, config)
                    used = db.execute('SELECT COALESCE(SUM(pg_column_size(c)), 0) FROM chunks c WHERE namespace=%s',
                                      (namespace,)).fetchone()[0]
                    if used + reserve > config.max_workspace_disk_bytes:
                        raise HTTPException(413, 'Workspace storage allowance reached; delete documents first')

    def _targets(self, owner):
        if not re.fullmatch('[a-f0-9]{32}', owner):
            raise ValueError('Only server-generated workspace names can be cleaned')
        targets = []
        default = self.config.data_dir.resolve()
        for root in (self.config.user_vectorstores_dir, self.config.upload_dir):
            root = root.absolute()
            target = root / owner
            # Verify lexical and resolved paths before any recursive deletion.
            if _link(root) or _link(target) or not target.resolve().is_relative_to(root.resolve()):
                raise ValueError('Unsafe workspace path')
            resolved = target.resolve()
            if default.is_relative_to(resolved) or resolved.is_relative_to(default):
                raise ValueError('Cleanup would overlap the default index')
            for base, dirs, files in os.walk(target, followlinks=False):
                if any(_link(Path(base) / name) for name in dirs + files):
                    raise ValueError('Linked workspace contents are not eligible for cleanup')
            targets.append(target)
        return targets

    def cleanup(self):
        result = dict(deleted=0, busy=0, pending=0)
        with self.lock:
            with self.sessions.connect() as db:
                rows = db.execute('SELECT owner FROM workspaces WHERE expires<=?', (time.time(),)).fetchall()
            for (owner,) in rows:
                if self.active[owner]:
                    result['busy'] += 1
                    continue
                try:
                    targets = self._targets(owner)
                    # Chroma retains process-global clients/Windows file handles.
                    if self.config.storage_provider == 'local':
                        from chromadb.api.shared_system_client import SharedSystemClient
                        for identifier, system in list(SharedSystemClient._identifier_to_system.items()):
                            if Path(str(identifier)).resolve() == targets[0].resolve():
                                system.stop()
                                del SharedSystemClient._identifier_to_system[identifier]
                    gc.collect()
                    for target in targets:
                        if target.exists():
                            shutil.rmtree(target)
                    with self.sessions.connect() as db:
                        if self.config.storage_provider == 'supabase':
                            for table in ('chunks', 'attempts', 'documents'):
                                db.execute(f'DELETE FROM {table} WHERE namespace=?', (owner,))
                        db.execute('DELETE FROM sessions WHERE owner=?', (owner,))
                        db.execute('DELETE FROM workspaces WHERE owner=?', (owner,))
                    result['deleted'] += 1
                except Exception as exc:
                    # Keep the registry entry for a later retry; never log passages/tokens.
                    logger.warning('Workspace cleanup deferred (%s)', type(exc).__name__)
                    result['pending'] += 1
        return result


@contextmanager
def storage_admission(config):
    """Serialize quota decisions with writes, including direct ingestion scripts."""
    from .document_catalog import DocumentCatalog
    lock = DocumentCatalog(config.storage_root, 'demo-storage-quota', config.document_lock_timeout)
    with lock.mutation():
        yield
