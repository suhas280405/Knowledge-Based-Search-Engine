import json
import unittest

import httpx
from ragchallenge.api.cloudflare_embeddings import CloudflareEmbeddings, EmbeddingServiceError
from ragchallenge.api.config import Settings
from ragchallenge.api.document_processor import DocumentProcessor
from ragchallenge.api import storage
from unittest.mock import patch
import tempfile


class CloudflareEmbeddingsTests(unittest.TestCase):
    def test_batches_requests_and_returns_ordered_vectors(self):
        requests = []
        def handler(request):
            payload = json.loads(request.content)
            requests.append(payload)
            self.assertEqual(request.headers['authorization'], 'Bearer test-token')
            return httpx.Response(200, json={'success': True, 'result': {'data': [[float(text)] * 384 for text in payload['text']]}})
        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            embeddings = CloudflareEmbeddings('a' * 32, 'test-token', client=client, batch_size=2)
            self.assertEqual([v[0] for v in embeddings.embed_documents(['1', '2', '3'])], [1, 2, 3])
            self.assertEqual(embeddings.embed_documents([]), [])
        self.assertEqual([len(r['text']) for r in requests], [2, 1])
        self.assertTrue(all(r['pooling'] == 'mean' for r in requests))

    def test_rejects_invalid_responses(self):
        bodies = [{'success': False}, {'success': True, 'result': {'data': []}},
                  {'success': True, 'result': {'data': [[0.0] * 383]}},
                  {'success': True, 'result': {'data': [['invalid'] * 384]}}]
        for body in bodies:
            with self.subTest(body=body), httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200, json=body))) as client:
                with self.assertRaises(EmbeddingServiceError):
                    CloudflareEmbeddings('a' * 32, 'secret', client=client).embed_query('query')

    def test_http_failure_does_not_expose_token(self):
        with httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(401))) as client:
            with self.assertRaises(EmbeddingServiceError) as error:
                CloudflareEmbeddings('a' * 32, 'secret-token', client=client).embed_query('query')
            self.assertNotIn('secret-token', str(error.exception))

    def test_provider_selection_and_pipeline_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            local = Settings(_env_file=None, storage_root=tmp, embedding_provider='local')
            remote = Settings(_env_file=None, storage_root=tmp, embedding_provider='cloudflare',
                              cloudflare_accountid='a' * 32, cloudflare_apitoken='secret-token')
            with patch.object(storage, '_load_embeddings', side_effect=AssertionError('local model loaded')):
                self.assertIsInstance(storage.get_embeddings(remote), CloudflareEmbeddings)
            self.assertNotEqual(DocumentProcessor(local).pipeline_hash, DocumentProcessor(remote).pipeline_hash)
            self.assertNotIn('secret-token', repr(remote))

    def test_model_specific_distance_defaults_and_explicit_override(self):
        with patch.dict('os.environ', {}, clear=True):
            self.assertEqual(Settings(_env_file=None, embedding_provider='local').rag_max_distance, 0.4)
            self.assertEqual(Settings(_env_file=None, embedding_provider='cloudflare').rag_max_distance, 0.85)
            self.assertEqual(Settings(_env_file=None, embedding_provider='cloudflare', rag_max_distance=0.6).rag_max_distance, 0.6)
            self.assertIsNone(Settings(_env_file=None, embedding_provider='cloudflare', rag_max_distance=None).rag_max_distance)
            with patch.dict('os.environ', {'RAG_MAX_DISTANCE': '0.73'}):
                self.assertEqual(Settings(_env_file=None, embedding_provider='cloudflare').rag_max_distance, 0.73)
