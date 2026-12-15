"""Prepare only the shipped synthetic corpus; run offline before serving traffic."""
import asyncio
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from ragchallenge.api.demo_samples import prepare_demo_samples

if __name__ == '__main__':
    for result in asyncio.run(prepare_demo_samples()):
        print(f"{result['document_name']}: {'already indexed' if result['duplicate'] else 'indexed'}")
