import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx
from pydantic import SecretStr
from ragchallenge.api import llm, provider_usage as usage


class UsageTests(unittest.TestCase):
    def events(self, logs):
        return [json.loads(line.split('provider_usage ', 1)[1]) for line in logs.output]

    def test_google_counts_each_actual_send_and_redacts_payload(self):
        def send(request, **kwargs):
            return SimpleNamespace(status_code=200)
        session = SimpleNamespace(send=send)
        generate = unittest.mock.Mock(return_value='OK')
        model = SimpleNamespace(client=SimpleNamespace(transport=SimpleNamespace(_session=session), generate_content=generate))
        usage.observe_google(model)
        self.assertEqual(model.client.generate_content('fixture'), 'OK')
        self.assertIsNone(generate.call_args.kwargs['retry'])
        with self.assertLogs(usage.logger, level='INFO') as logs:
            with usage.logical_call('google', 'audit'):
                session.send('private-key-and-evidence')
                session.send('private-key-and-evidence')
        events = self.events(logs)
        sends = [e for e in events if e['event'] == 'transport_send']
        self.assertEqual(len(sends), 2)
        self.assertTrue(all(e['phase'] == 'audit' for e in sends))
        self.assertEqual(len({e['call_id'] for e in sends}), 1)
        self.assertNotIn('private-key-and-evidence', str(logs.output))

    def test_groq_transport_retry_is_counted_separately(self):
        config = llm.settings.model_copy(update={'groq_api_key': SecretStr('private-key'), 'llm_max_retries': 1})
        request = httpx.Request('POST', 'https://api.groq.com')
        responses = [httpx.Response(429, headers={'retry-after': '1'}, request=request),
                     httpx.Response(200, json={'choices': [{'message': {'content': 'OK'}}]}, request=request)]
        from langchain_core.prompt_values import ChatPromptValue
        from langchain_core.messages import HumanMessage
        with self.assertLogs(usage.logger, level='INFO') as logs:
            with patch.object(llm, 'settings', config), patch.object(llm, 'pace'), patch.object(llm, 'cooldown'), patch.object(llm.httpx, 'post', side_effect=responses):
                with usage.logical_call('groq', 'answer'):
                    llm.invoke_groq(ChatPromptValue(messages=[HumanMessage(content='private-document')]))
        events = self.events(logs)
        self.assertEqual(sum(e['event'] == 'transport_send' for e in events), 2)
        self.assertEqual(sum(e['event'] == 'retry' for e in events), 1)
        self.assertNotIn('private-key', str(logs.output))
        self.assertNotIn('private-document', str(logs.output))

    def test_failed_send_is_recorded_without_exception_contents(self):
        with self.assertLogs(usage.logger, level='INFO') as logs:
            with self.assertRaises(TimeoutError):
                usage.transport_call('google', lambda: (_ for _ in ()).throw(TimeoutError('private-body')))
        self.assertEqual(self.events(logs)[-1]['outcome'], 'transport_error')
        self.assertNotIn('private-body', str(logs.output))

    def test_logical_context_restored_after_failure(self):
        with self.assertLogs(usage.logger, level='INFO') as logs:
            with self.assertRaises(llm.ModelUnavailableError):
                with usage.logical_call('google', 'answer'):
                    raise llm.ModelUnavailableError('private-error', 'rate_limit')
            usage.event('groq', 'probe')
        events = self.events(logs)
        self.assertEqual(events[-2]['outcome'], 'rate_limit')
        self.assertNotIn('call_id', events[-1])

    def test_google_outer_rate_retry_is_visible(self):
        config = llm.settings.model_copy(update={'llm_max_retries': 1})
        model = SimpleNamespace(invoke=unittest.mock.Mock(side_effect=[RuntimeError('429 rate limit'), SimpleNamespace(text='OK')]))
        with self.assertLogs(usage.logger, level='INFO') as logs:
            with patch.object(llm, 'settings', config), patch.object(llm, 'get_llm', return_value=model), patch.object(llm, 'pace'), patch.object(llm, 'cooldown'):
                self.assertEqual(llm.raw_answer('google', 'private-question').text, 'OK')
        self.assertEqual(sum(e['event'] == 'retry' for e in self.events(logs)), 1)

    def test_groq_auth_error_is_classified(self):
        config = llm.settings.model_copy(update={'groq_api_key': SecretStr('fixture')})
        response = httpx.Response(401, request=httpx.Request('POST', 'https://api.groq.com'))
        with patch.object(llm, 'settings', config), patch.object(llm, 'pace'), patch.object(llm.httpx, 'post', return_value=response):
            with self.assertRaises(llm.ModelUnavailableError) as caught:
                llm.invoke_groq(SimpleNamespace(to_messages=lambda: []))
        self.assertEqual(caught.exception.code, 'provider_auth')
