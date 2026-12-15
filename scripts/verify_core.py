"""Mandatory offline regression gate. Live billing requires separate explicit commands."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser()
parser.add_argument('--container', action='store_true', help='Use Linux container environment checks')
args=parser.parse_args()
env=os.environ.copy()
env.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',ANONYMIZED_TELEMETRY='False')
for arguments in [
    ['scripts/verify_environment.py', *(['--container'] if args.container else [])],
    ['-m','pip','check'],
    ['-m','unittest','discover','-s','tests','-p','test_*.py','-q'],
    ['scripts/evaluate_r7.py'],
]:
    subprocess.run([sys.executable,'-B',*arguments],cwd=ROOT,env=env,check=True)
print('PASS: mandatory offline core gate')
