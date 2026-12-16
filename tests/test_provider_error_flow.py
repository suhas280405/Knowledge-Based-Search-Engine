"""Offline provider failures through the QA HTTP route and GUI presentation."""
import unittest
from unittest.mock import Mock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from ragchallenge.api.llm import ModelUnavailableError
from ragchallenge.api.routers import qa_service
from ragchallenge.gui import enhanced_main as gui


class ErrorFlowTests(unittest.TestCase):
    def test_failures_remain_provider_errors_in_the_ui(self):
        cases = [
            ('quota_exhausted', 'Groq daily quota is exhausted. Wait for the provider reset.', 429, 86400),
            ('rate_limit', 'Gemini rate or quota limit reached. Wait before retrying.', 429, 60),
            ('provider_auth', 'Groq credentials or model access were rejected. Check provider configuration.', 503, None),
            ('citation_validation', 'The provider twice returned invalid source citations. Choose another provider or retry.', 503, None),
            ('evidence_validation', 'The provider evidence check returned an invalid result. Please retry.', 503, None),
        ]
        app = FastAPI()
        app.include_router(qa_service.router)
        with TestClient(app) as client:
            for code, message, status, delay in cases:
                with self.subTest(code=code):
                    model = Mock()
                    model.answer_question.side_effect = ModelUnavailableError(message, code, delay)
                    with patch.object(qa_service, 'get_user_rag_model', return_value=model):
                        response = client.post('/generate-answer', params={'user_id': 'fixture', 'provider': 'groq'},
                                               json={'messages': [{'role': 'user', 'content': 'A question'}]})
                    self.assertEqual(response.status_code, status)
                    self.assertEqual(response.headers['x-provider-error'], code)
                    if delay:
                        self.assertEqual(response.headers['retry-after'], str(delay))
                    with patch.object(gui, 'list_user_documents', return_value={'documents': [{'status': 'ready', 'chunks': 1}]}), \
                         patch.object(gui, 'get_session', return_value={'user_id': 'fixture'}), \
                         patch.object(gui.requests, 'post', return_value=response):
                        rendered = gui.ui_ask('A question', 'personal', 'Groq')[0]
                    self.assertIn('Answer unavailable', rendered)
                    self.assertNotIn('Not enough evidence', rendered)
                    self.assertNotIn('[MOCK MODE]', rendered)
