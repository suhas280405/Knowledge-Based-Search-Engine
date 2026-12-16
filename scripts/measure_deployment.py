"""Offline, fresh-process deployment probe with real cached CPU embeddings.

Uses temporary data and mock generation; never calls a paid provider.
Run after Activate-Project.ps1 and prepare_models.py.
"""
import ctypes
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from verify_startup import fixture_directory, free_port, wait_http
sys.path.insert(0, str(ROOT))
from start_enhanced_app import stop_process
import httpx


def peak_rss(pid):
    if os.name == 'nt':
        from ctypes import wintypes
        class Counters(ctypes.Structure):
            _fields_ = [('cb', wintypes.DWORD), ('PageFaultCount', wintypes.DWORD)] + [
                (name, ctypes.c_size_t) for name in (
                    'PeakWorkingSetSize', 'WorkingSetSize', 'QuotaPeakPagedPoolUsage',
                    'QuotaPagedPoolUsage', 'QuotaPeakNonPagedPoolUsage',
                    'QuotaNonPagedPoolUsage', 'PagefileUsage', 'PeakPagefileUsage')]
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        psapi = ctypes.WinDLL('psapi', use_last_error=True)
        psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
        handle = kernel.OpenProcess(0x410, False, pid)
        if not handle:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            counters = Counters()
            counters.cb = ctypes.sizeof(counters)
            if not psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb):
                raise ctypes.WinError(ctypes.get_last_error())
            return counters.PeakWorkingSetSize
        finally:
            kernel.CloseHandle(handle)
    values = Path(f'/proc/{pid}/status').read_text().splitlines()
    return int(next(row.split()[1] for row in values if row.startswith('VmHWM:'))) * 1024


def size(path):
    return sum(p.stat().st_size for p in path.rglob('*') if p.is_file())


def main():
    (ROOT / 'tmp').mkdir(exist_ok=True)
    with fixture_directory() as folder:
        port = free_port()
        env = os.environ.copy()
        env.update(PORT=str(port), LLM_PROVIDER='mock', GOOGLE_API_KEY='', GROQ_API_KEY='',
                   STORAGE_ROOT=str(folder / 'data'), DATA_DIR=str(folder / 'data/vectorstore'),
                   GRADIO_TEMP_DIR=str(folder / 'gradio'), EMBEDDING_MODEL_DEVICE='cpu',
                   EMBEDDING_LOCAL_FILES_ONLY='true', HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1',
                   CORS_ORIGINS='[]', GRADIO_ANALYTICS_ENABLED='false', ANONYMIZED_TELEMETRY='False',
                   OMP_NUM_THREADS='2', TOKENIZERS_PARALLELISM='false', PYTHONIOENCODING='utf-8')
        process = None
        try:
            with (folder / 'services.log').open('w', encoding='utf-8') as log, httpx.Client(timeout=120, trust_env=False) as client:
                started = time.perf_counter()
                process = subprocess.Popen([sys.executable, '-B', str(ROOT / 'deploy.py')],
                                           cwd=ROOT, env=env, stdout=log, stderr=log)
                base = f'http://127.0.0.1:{port}'
                wait_http(client, base + '/health', process)
                alive = time.perf_counter() - started
                ready_started = time.perf_counter()
                ready = client.get(base + '/ready')
                assert ready.status_code == 200, ready.text
                ready_seconds = time.perf_counter() - ready_started
                assert ready.json()['mode'] == 'mock'
                assert client.get(base + '/').status_code == 200
                assert client.get(base + '/demo-samples').json()['available']
                config = client.get(base + '/config')
                assert config.status_code == 200
                # The load callback creates an anonymous session via loopback HTTP.
                from gradio_client import Client
                gui = Client(base, verbose=False)
                gui.predict(api_name='/' + config.json()['dependencies'][-1]['api_name'])
                blocked = gui.predict('What are the certifications?', 'personal', 'Groq', api_name='/ask')
                assert 'Add documents first' in blocked[0], blocked
                selected = gui.predict('Compare providers', api_name='/try_sample')
                assert selected[:3] == ('When does Cedar launch?', 'default', 'Compare both'), selected
                a, b = [client.post(base + '/sessions').json() for _ in range(2)]
                headers = {'Authorization': 'Bearer ' + a['token']}
                from ragchallenge.api.demo_samples import SAMPLE_QUESTIONS
                expected = [{'sample-v1-cedar.md'}, {'sample-v1-cedar.md','sample-v1-atlas.md'}, set(), {'sample-v1-cedar.md'}]
                for (_, question, _), filenames in zip(SAMPLE_QUESTIONS, expected):
                    response = client.post(base + '/generate-answer', headers=headers,
                        json={'messages':[{'role':'user','content':question}]})
                    assert response.status_code == 200, response.text
                    assert filenames.issubset({s['filename'] for s in response.json()['sources']}), response.text
                upload = client.post(base + '/documents/upload', headers=headers,
                                     files={'file': ('o1.txt', b'The Orange demo uses Cedar as its sample project name.')})
                assert upload.status_code == 200, upload.text
                own = client.get(base + '/documents/list/' + a['user_id'], headers=headers)
                assert own.status_code == 200, own.text
                other = client.get(base + '/documents/list/' + a['user_id'],
                                   headers={'Authorization': 'Bearer ' + b['token']})
                assert other.status_code == 403, other.text
                # Uvicorn logs its actual PID, including behind Windows venv redirectors.
                match = re.search(r'Started server process \[(\d+)\]',
                                  (folder / 'services.log').read_text(encoding='utf-8'))
                assert match, 'Server PID missing from startup log'
                rss = peak_rss(int(match.group(1)))
                report = dict(runtime=platform.platform(), python=sys.version.split()[0],
                              health_seconds=round(alive, 2), first_ready_seconds=round(ready_seconds, 2),
                              start_to_ready_seconds=round(alive + ready_seconds, 2),
                              peak_rss_mib=round(rss / 2**20, 1),
                              synthetic_data_mib=round(size(folder / 'data') / 2**20, 2),
                              model_cache_mib=round(size(Path(env.get('SENTENCE_TRANSFORMERS_HOME', str(Path(env['HF_HOME']) / 'hub'))) / 'models--thenlper--gte-small') / 2**20, 1),
                              environment_mib=round(size(ROOT / '.venv') / 2**20, 1),
                              checks='health, readiness, mounted UI/config/load callback, empty-workspace Ask preflight, sample preparation/selection and real CPU sample retrieval, upload/list, cross-session denial; mock LLM; no paid calls')
                print(json.dumps(report, indent=2))
        except Exception:
            if process:
                stop_process(process)
                process = None
            print((folder / 'services.log').read_text(encoding='utf-8')[-4000:], file=sys.stderr)
            raise
        finally:
            stop_process(process)


if __name__ == '__main__':
    main()
