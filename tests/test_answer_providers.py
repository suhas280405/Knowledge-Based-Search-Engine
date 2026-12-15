"""Provider selection, safe failures and answer comparison; no network calls."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import httpx
from session_client import TestClient
from langchain_core.documents import Document
from langchain_core.runnables import RunnableLambda
from ragchallenge.api import api, llm, rag
from ragchallenge.api.config import Settings
from ragchallenge.api.interfaces.ragmodelexpanded import QuestionAnsweringWithQueryExpansion
from ragchallenge.api.routers import qa_service
from ragchallenge.gui import enhanced_main as gui
gui._current_session.set({'user_id':'alice','token':'fixture'})


class AnswerProviderTests(unittest.TestCase):
    def test_groq_payload_and_secret_handling(self):
        config = Settings(_env_file=None, groq_api_key='private-fixture-key', llm_timeout=8)
        response = httpx.Response(200, json={'choices':[{'message':{'content':'Maya Rao [S1]'}}]},
            request=httpx.Request('POST', 'https://api.groq.com'))
        prompt = rag.prompt_template.invoke({'context':'Evidence', 'question':'Question'})
        with patch.object(llm, 'settings', config), patch.object(llm.httpx, 'post', return_value=response) as call:
            self.assertEqual(llm.invoke_groq(prompt).content, 'Maya Rao [S1]')
        self.assertEqual(call.call_args.kwargs['timeout'], 8)
        messages = call.call_args.kwargs['json']['messages']
        self.assertEqual([m['role'] for m in messages], ['system', 'user'])
        self.assertIn('Evidence', messages[1]['content'])
        self.assertNotIn('private-fixture-key', repr(config))

    def test_groq_missing_key_and_failures_are_controlled(self):
        prompt = rag.prompt_template.invoke({'context':'Evidence', 'question':'Question'})
        with patch.object(llm, 'settings', Settings(_env_file=None, groq_api_key='')):
            with self.assertRaisesRegex(llm.ModelUnavailableError, 'GROQ_API_KEY'):
                llm.invoke_groq(prompt)
        config = Settings(_env_file=None, groq_api_key='private-fixture-key', llm_max_retries=1)
        with patch.object(llm, 'settings', config), patch.object(llm.httpx, 'post',
                side_effect=httpx.ReadTimeout('private-fixture-key')) as call:
            with self.assertRaises(llm.ModelUnavailableError) as caught:
                llm.invoke_groq(prompt)
            self.assertEqual(call.call_count, 2)
            self.assertNotIn('private-fixture-key', str(caught.exception))

    def test_provider_selection_preserves_chain_and_citations(self):
        store = Mock()
        store.similarity_search_with_score.return_value = [(Document(id='chunk-1',
            page_content='Maya Rao manages Cedar.', metadata={'source':'facts.txt'}), 0.1)]
        default = RunnableLambda(lambda _: 'Default answer [S1]')
        model = QuestionAnsweringWithQueryExpansion(default, rag.prompt_template, store)
        with patch.object(qa_service, 'get_rag_model', return_value=model), patch.object(
                qa_service, 'get_answer_llm', side_effect=lambda p: RunnableLambda(lambda _: p + ' answer [S1]')):
            with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]/'tmp') as folder, \
                 TestClient(api.create_app(Settings(_env_file=None, storage_root=Path(folder), llm_provider='mock'))) as client:
                for provider in ('google', 'groq'):
                    result = client.post('/generate-answer', params={'provider':provider},
                        json={'messages':[{'role':'user','content':'Who manages Cedar?'}]})
                    self.assertEqual(result.status_code, 200)
                    self.assertEqual(result.json()['provider'], provider)
                    self.assertIn(provider, result.json()['messages'][-1]['content'])
                    self.assertEqual(result.json()['citations'], ['S1'])
                self.assertEqual(client.post('/generate-answer', params={'provider':'bad'},
                    json={'messages':[{'role':'user','content':'Question'}]}).status_code, 422)
        self.assertEqual(model.answer_question('Question')['answer'], 'Default answer [S1]')

    def test_compare_keeps_success_when_other_provider_fails(self):
        def post(*args, **kwargs):
            if kwargs['params']['provider'] == 'groq':
                return Mock(status_code=503, text='<script>failed</script>')
            response = Mock(status_code=200)
            response.json.return_value = {'model':'Gemini fixture',
                'messages':[{'role':'assistant','content':'Maya Rao [S1]'}], 'sources':[]}
            return response
        with patch.object(gui.requests, 'post', side_effect=post):
            answer, _, _, _ = gui.ask_question('Who manages Cedar?', provider='Compare both')
        self.assertIn('<h3>Gemini</h3>', answer)
        self.assertIn('<h3>Groq</h3>', answer)
        self.assertIn('Maya Rao', answer)
        self.assertIn('503', answer)
        self.assertNotIn('<script>', answer)


if __name__ == '__main__':
    unittest.main()
