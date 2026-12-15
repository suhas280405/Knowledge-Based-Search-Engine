"""Age-based Gradio staging cleanup, including files left by interrupted runs.

Gradio 5.49's built-in age check uses timedelta.seconds (modulo 24 hours),
so an age of 86400 never expires. Keep the locked dependency and use elapsed
seconds here. Cache collection waits until no GUI callback uses a staged file.
"""
import asyncio
from contextlib import asynccontextmanager, contextmanager
import logging
import os
from pathlib import Path
from threading import RLock
import time

from ragchallenge.api.config import PROJECT_ROOT, settings

_lock = RLock()
_active = 0


@contextmanager
def cache_activity():
    global _active
    with _lock:
        _active += 1
    try:
        yield
    finally:
        with _lock:
            _active -= 1


def cleanup_staging(root, age):
    from ragchallenge.api.demo_limits import _link
    root = Path(root).absolute()
    # This app owns a dedicated gradio directory in checkout tmp/ or runtime/.
    if (_link(root) or root.name != 'gradio' or not any(
            root.resolve().is_relative_to(PROJECT_ROOT / name) for name in ('tmp', 'runtime'))):
        raise ValueError('Staging cleanup requires a dedicated checkout tmp/runtime gradio directory')
    for protected in (settings.storage_root.resolve(), settings.data_dir.resolve()):
        if root.resolve().is_relative_to(protected) or protected.is_relative_to(root.resolve()):
            raise ValueError('Staging cleanup must not overlap document storage')
    removed = set()
    with _lock:
        if _active:
            return removed
        visited = []
        for base, dirs, files in os.walk(root, followlinks=False):
            visited.append(Path(base))
            dirs[:] = [d for d in dirs if not _link(Path(base) / d)]
            for name in files:
                path = Path(base) / name
                try:
                    if not _link(path) and path.resolve().is_relative_to(root.resolve()) and time.time() - path.stat().st_mtime >= age:
                        path.unlink()
                        removed.add(str(path))
                except OSError:
                    pass  # Locked/missing files are retried on the next sweep.
        for directory in reversed(visited):
            if directory != root:
                try:
                    directory.rmdir()  # Empty directories only; never recursive.
                except OSError:
                    pass
    return removed


@asynccontextmanager
async def cache_lifespan(app):
    from starlette.concurrency import run_in_threadpool
    root = os.environ.get('GRADIO_TEMP_DIR', str(PROJECT_ROOT / 'tmp/gradio'))
    async def sweep():
        try:
            removed = await run_in_threadpool(cleanup_staging, root, settings.session_ttl_seconds)
            for files in app.get_blocks().temp_file_sets:
                files.difference_update(removed)
        except Exception as exc:
            logging.getLogger(__name__).warning('Staging cleanup deferred (%s)', type(exc).__name__)
    await sweep()
    stop = asyncio.Event()
    async def loop():
        while not stop.is_set():
            try:
                await asyncio.wait_for(stop.wait(), settings.cleanup_interval_seconds)
            except TimeoutError:
                await sweep()
    task = asyncio.create_task(loop())
    try:
        yield
    finally:
        stop.set()
        await task
