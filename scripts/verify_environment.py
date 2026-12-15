"""Verify interpreter/storage containment and installed lockfile versions."""
import argparse
import importlib.metadata as metadata
import os
from pathlib import Path
import sys
import tempfile
import tomllib
from packaging.markers import Marker

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--container', action='store_true',
                        help='Check Linux image paths; Windows checks remain the default')
    args = parser.parse_args()
    assert sys.version_info[:2] == (3, 12), sys.version
    if args.container:
        assert sys.platform == 'linux', 'The container gate must run on Linux'
        assert sys.prefix != sys.base_prefix, 'Use the image application venv'
        from ragchallenge.api.config import settings
        assert settings.embedding_model_device == 'cpu'
        assert settings.embedding_local_files_only
        paths = [('environment', sys.prefix), ('temp', tempfile.gettempdir()),
                 ('storage', settings.storage_root), ('vectors', settings.data_dir)] + [
            (key, os.environ[key]) for key in ('HF_HOME', 'GRADIO_TEMP_DIR')]
    else:
        paths = [('environment', sys.prefix), ('base Python', sys.base_prefix),
                 ('temp', tempfile.gettempdir())] + [
        (key, os.environ[key]) for key in ('PIP_CACHE_DIR', 'POETRY_CACHE_DIR',
            'HF_HOME', 'TORCH_HOME', 'UV_CACHE_DIR', 'UV_PYTHON_INSTALL_DIR', 'GRADIO_TEMP_DIR')]
    for label, value in paths:
        assert Path(value).resolve().is_relative_to(ROOT), f'{label} escapes checkout: {value}'
    lock = tomllib.loads((ROOT / 'poetry.lock').read_text(encoding='utf-8'))
    versions = {}
    required = set()
    for package in lock['package']:
        name = package['name'].lower().replace('_', '-')
        versions.setdefault(name, set()).add(package['version'])
        marker = package.get('markers')
        if not package.get('optional', False) and (not marker or Marker(marker).evaluate()):
            required.add(name)
    mismatches = []
    present = set()
    for installed in metadata.distributions():
        name = installed.metadata['Name'].lower().replace('_', '-')
        present.add(name)
        if name in versions and installed.version not in versions[name]:
            mismatches.append((name, installed.version, sorted(versions[name])))
    assert not mismatches, mismatches
    assert not required - present, f'Missing locked packages: {sorted(required - present)}'
    scope = 'Linux application environment/cache/temp/storage' if args.container else 'environment/base runtime/caches/temp'
    print(f'PASS: Python {sys.version.split()[0]}, {scope} inside checkout; no installed lock-version mismatches')

if __name__ == '__main__':
    main()
