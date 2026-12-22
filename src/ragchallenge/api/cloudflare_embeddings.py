"""Bounded Workers AI embedding client for the hosted deployment."""
import math
import re

import httpx
from langchain_core.embeddings import Embeddings


class EmbeddingServiceError(RuntimeError):
    """The remote embedding service could not return usable vectors."""


class CloudflareEmbeddings(Embeddings):
    model = '@cf/baai/bge-small-en-v1.5'
    dimensions = 384

    def __init__(self, account_id, api_token, *, client=None, batch_size=16):
        if not re.fullmatch(r'[0-9a-fA-F]{32}', account_id or '') or not api_token:
            raise ValueError('Cloudflare account ID and API token are required')
        if not 1 <= batch_size <= 16:
            raise ValueError('Embedding batch size must be between 1 and 16')
        self._account_id = account_id
        self._token = api_token
        self._client = client
        self._batch_size = batch_size

    def _batch(self, texts):
        url = f'https://api.cloudflare.com/client/v4/accounts/{self._account_id}/ai/run/{self.model}'
        try:
            client = self._client or httpx.Client(timeout=30.0, trust_env=False)
            try:
                response = client.post(url, headers={'Authorization': f'Bearer {self._token}'},
                                       json={'text': texts, 'pooling': 'mean'})
                response.raise_for_status()
                body = response.json()
            finally:
                if self._client is None:
                    client.close()
        except (httpx.HTTPError, ValueError):
            raise EmbeddingServiceError('Embedding service request failed') from None
        if not isinstance(body, dict) or body.get('success') is not True:
            raise EmbeddingServiceError('Embedding service returned an error')
        result = body.get('result')
        vectors = result.get('data') if isinstance(result, dict) else None
        if not isinstance(vectors, list) or len(vectors) != len(texts):
            raise EmbeddingServiceError('Embedding service returned an invalid vector count')
        for vector in vectors:
            if (not isinstance(vector, list) or len(vector) != self.dimensions or
                any(isinstance(n, bool) or not isinstance(n, (int, float)) or not math.isfinite(n) for n in vector)):
                raise EmbeddingServiceError('Embedding service returned an invalid vector')
        return vectors

    def embed_documents(self, texts):
        vectors = []
        for offset in range(0, len(texts), self._batch_size):
            vectors.extend(self._batch(texts[offset:offset + self._batch_size]))
        return vectors

    def embed_query(self, text):
        return self._batch([text])[0]
