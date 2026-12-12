"""Verify interpreter/storage containment and installed lockfile versions."""
import importlib.metadata as metadata
import os
from pathlib import Path
import sys
import tempfile
import tomllib
from packaging.markers import Marker

ROOT = Path(__file__).resolve().parents[1]

def main():
    assert sys.version_info[:2] == (3, 12), sys.version
    for label, value in [('environment', sys.prefix), ('base Python', sys.base_prefix),
                         ('temp', tempfile.gettempdir())] + [
        (key, os.environ[key]) for key in ('PIP_CACHE_DIR', 'POETRY_CACHE_DIR',
            'HF_HOME', 'TORCH_HOME', 'UV_CACHE_DIR', 'UV_PYTHON_INSTALL_DIR', 'GRADIO_TEMP_DIR')]:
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
    print(f'PASS: Python {sys.version.split()[0]}, environment/base runtime/caches/temp inside checkout; no installed lock-version mismatches')

if __name__ == '__main__':
    main()
