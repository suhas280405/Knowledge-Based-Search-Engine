"""Explicitly download the configured embedding model into the project cache."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))

from ragchallenge.api.config import Settings
from ragchallenge.api.storage import get_embeddings


if __name__ == '__main__':
    config = Settings(embedding_local_files_only=False)
    config.validate_device()
    get_embeddings(config).embed_query('Embedding readiness check')
    print('Embedding model prepared. Restart the API and check /ready.')
