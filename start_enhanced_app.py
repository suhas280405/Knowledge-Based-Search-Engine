"""Start the API and maintained Gradio GUI; stop both on exit or child failure."""
import subprocess
import os
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

PROJECT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_DIR / 'src'))
from ragchallenge.api.config import settings


def wait_for_api(process):
    deadline = time.monotonic() + settings.startup_timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f'API exited during startup (code {process.returncode}).')
        try:
            with urlopen(f'{settings.api_base_url}/health', timeout=2) as response:
                if response.status == 200:
                    return
        except (URLError, OSError):
            pass
        time.sleep(0.25)
    raise RuntimeError('API startup timed out. Check configuration and port availability.')


def stop_process(process):
    if process is not None and process.poll() is None:
        if os.name == 'nt':
            # venv's Windows executable can launch another interpreter process.
            # Terminating only the redirector can leave servers and SQLite open.
            result = subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'],
                                    capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
            if result.returncode == 0:
                process.wait(timeout=10)
                return
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def main():
    api = gui = None
    try:
        api = subprocess.Popen([sys.executable, str(PROJECT_DIR / 'main.py')], cwd=PROJECT_DIR)
        wait_for_api(api)
        gui = subprocess.Popen([sys.executable, str(PROJECT_DIR / 'src/ragchallenge/gui/enhanced_main.py')], cwd=PROJECT_DIR)
        print(f'API: {settings.api_base_url}; docs: {settings.api_base_url}/docs', flush=True)
        print(f'GUI requested at http://{settings.gui_host}:{settings.gui_port}', flush=True)
        print('Check /ready for RAG dependencies. Press Ctrl+C to stop both services.', flush=True)
        while True:
            for name, process in (('API', api), ('GUI', gui)):
                if process.poll() is not None:
                    raise RuntimeError(f'{name} exited (code {process.returncode}).')
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        try:
            stop_process(gui)
        finally:
            stop_process(api)


if __name__ == '__main__':
    main()
