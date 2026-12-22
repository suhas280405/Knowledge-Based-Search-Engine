"""Opt-in synthetic end-to-end smoke against Cloudflare, Supabase and Google.

Creates and deletes its own anonymous workspace. The bundled fictional sample
corpus is seeded if absent. Real provider calls can consume free allowances.
"""
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
os.environ.update(STORAGE_PROVIDER='supabase', EMBEDDING_PROVIDER='cloudflare', LLM_PROVIDER='google')
os.environ.setdefault('ANONYMIZED_TELEMETRY', 'False')
if os.environ.get('BLOCK_LOCAL_EMBEDDING_PACKAGES') == '1':
    import importlib.abc
    class BlockLocalPackages(importlib.abc.MetaPathFinder):
        def find_spec(self, fullname, path=None, target=None):
            if fullname.split('.')[0] in {'torch', 'transformers', 'sentence_transformers', 'langchain_huggingface'}:
                raise ModuleNotFoundError('Local model package intentionally unavailable')
    sys.meta_path.insert(0, BlockLocalPackages())

from fastapi.testclient import TestClient
from ragchallenge.api.api import app
from ragchallenge.api.config import settings
from ragchallenge.api.supabase_storage import connect


def memory():
    if os.name == 'nt':
        import ctypes
        from ctypes import wintypes
        class Counters(ctypes.Structure):
            _fields_ = [('cb', wintypes.DWORD), ('faults', wintypes.DWORD)] + [
                (name, ctypes.c_size_t) for name in ('peak', 'current', 'a', 'b', 'c', 'd', 'e', 'f')]
        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        psapi = ctypes.WinDLL('psapi', use_last_error=True)
        psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
        if not psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
            raise ctypes.WinError(ctypes.get_last_error())
        return round(counters.current / 2**20, 1), round(counters.peak / 2**20, 1)
    values = Path('/proc/self/status').read_text().splitlines()
    return tuple(round(int(next(row.split()[1] for row in values if row.startswith(name))) / 1024, 1)
                 for name in ('VmRSS:', 'VmHWM:'))


def main():
    started = time.monotonic()
    app.state.prepare_demo_samples = True
    with TestClient(app) as client:
        print('startup_seconds', round(time.monotonic() - started, 1), 'memory_mib', memory(), flush=True)
        ready = client.get('/ready')
        print('ready_status', ready.status_code, flush=True)
        if ready.status_code != 200:
            raise SystemExit('Readiness check failed')
        session_response = client.post('/sessions')
        session_response.raise_for_status()
        session = session_response.json()
        headers = {'Authorization': 'Bearer ' + session['token']}
        try:
            uploaded = client.post('/documents/upload', headers=headers,
                files={'file': ('synthetic.txt', b'The Falcon project manager is Priya Sen.')})
            print('upload_status', uploaded.status_code, 'memory_mib', memory(), flush=True)
            uploaded.raise_for_status()
            document_id = uploaded.json()['document_id']
            answer = client.post('/generate-answer', headers=headers, params={'user_id': session['user_id']},
                json={'messages': [{'role': 'user', 'content': 'Who manages the Falcon project?'}]})
            print('answer_status', answer.status_code, 'memory_mib', memory(), flush=True)
            answer.raise_for_status()
            payload = answer.json()
            result = payload['messages'][-1]['content']
            assert 'Priya Sen' in result and payload['citations'] and payload['sources'], 'Answer or citations missing'
            deleted = client.delete(f"/documents/{session['user_id']}/{document_id}", headers=headers)
            deleted.raise_for_status()
            assert client.get('/documents/list/' + session['user_id'], headers=headers).json()['documents'] == []
            print('cited_answer_and_deletion', 'passed', flush=True)
        finally:
            client.delete('/sessions/current', headers=headers)
            print('cleanup', app.state.demo.cleanup(), flush=True)
        with connect(settings) as db:
            print('database_size_mib', round(db.execute('SELECT pg_database_size(current_database())').fetchone()[0] / 1024 ** 2, 1))
    print('total_seconds', round(time.monotonic() - started, 1), 'memory_mib', memory())


if __name__ == '__main__':
    main()
