"""Compatibility launcher for the current application."""
import runpy
from pathlib import Path

if __name__ == '__main__':
    runpy.run_path(str(Path(__file__).resolve().parent / 'deploy.py'), run_name='__main__')
