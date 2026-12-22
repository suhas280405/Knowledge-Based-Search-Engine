import json
import unittest
from unittest.mock import patch
from langchain_core.messages import AIMessage
from ragchallenge.api import rag, llm


class ReliabilityTests(unittest.TestCase):
    def test_complete_unspecified_response_is_normalized_without_changing_partial_answers(self):
        with patch.object(llm, 'raw_answer', return_value=AIMessage(content='Unspecified in the supplied evidence [S1].')) as raw:
            result = llm.reliable_answer('google', self.prompt())
        self.assertEqual(result.content, "I don't have enough information to answer that question based on the provided documents.")
        self.assertEqual(raw.call_count, 1)

    def test_partial_answer_keeps_supported_fact_and_identifies_missing_part(self):
        context = json.dumps([{'citation_id': 'S1', 'passage': 'Production backups are retained for 35 days.'}])
        prompt = rag.prompt_template.invoke({'context': context, 'question': 'Backup retention and company revenue?'})
        answer = 'Backups are retained for 35 days. [S1]\n\nCompany revenue is not specified.'
        with patch.object(llm, 'raw_answer', side_effect=[AIMessage(content=answer), AIMessage(content='{"supported":true}')]):
            self.assertEqual(llm.reliable_answer('google', prompt).content, answer)

    def prompt(self):
        return rag.prompt_template.invoke({'context':json.dumps([{'citation_id':'S1','passage':'Domestic caps do not apply internationally.'}]),'question':'International cap?'})

    def test_supported_citations_do_not_bypass_evidence_audit(self):
        with patch.object(llm,'raw_answer',side_effect=[AIMessage(content='There is no international cap. [S1]'),AIMessage(content='{"supported":false}')]) as raw:
            result=llm.reliable_answer('google',self.prompt())
        self.assertIn("don't have enough information",result.content)
        self.assertEqual(raw.call_count,1)

    def test_audit_still_rejects_unsupported_positive_claim(self):
        with patch.object(llm,'raw_answer',side_effect=[AIMessage(content='The limit is 500. [S1]'),AIMessage(content='{"supported":false}')]) as raw:
            result=llm.reliable_answer('google',self.prompt())
        self.assertIn("don't have enough information",result.content)
        self.assertEqual(raw.call_count,2)

    def test_citation_repair_is_bounded_and_then_audited(self):
        with patch.object(llm,'raw_answer',side_effect=[AIMessage(content='No citation'),AIMessage(content='Domestic caps excluded. [S1]'),AIMessage(content='{"supported":true}')]) as raw:
            self.assertIn('[S1]',llm.reliable_answer('groq',self.prompt()).content)
        self.assertEqual(raw.call_count,3)
        with patch.object(llm,'raw_answer',return_value=AIMessage(content='Bad [S99]')) as raw:
            with self.assertRaises(llm.ModelUnavailableError): llm.reliable_answer('groq',self.prompt())
        self.assertEqual(raw.call_count,2)

    def test_spaced_labels_are_validated_before_spending_a_retry(self):
        with patch.object(llm, 'raw_answer', side_effect=[
                AIMessage(content='Domestic caps excluded. [ S1 ]'),
                AIMessage(content='{"supported":true}')]) as raw:
            self.assertEqual(llm.reliable_answer('groq', self.prompt()).content, 'Domestic caps excluded. [S1]')
            self.assertEqual(raw.call_count, 2)
        with patch.object(llm, 'raw_answer', return_value=AIMessage(content='Claim [S1] [ S9 ]')):
            with self.assertRaises(llm.ModelUnavailableError):
                llm.reliable_answer('groq', self.prompt())

    def test_uncited_paragraph_gets_repaired_before_audit(self):
        with patch.object(llm, 'raw_answer', side_effect=[
                AIMessage(content='The limit is 500.\n\nThe policy applies. [S1]'),
                AIMessage(content='The limit is 500. [S1]\n\nThe policy applies. [S1]'),
                AIMessage(content='{"supported":true}')]) as raw:
            self.assertIn('500. [S1]', llm.reliable_answer('groq', self.prompt()).content)
            self.assertEqual(raw.call_count, 3)

    def test_uncited_paragraph_cannot_hide_behind_another_citation(self):
        answer = 'An unsupported claim.\n\nA cited claim. [S1]'
        with patch.object(llm, 'raw_answer', return_value=AIMessage(content=answer)):
            with self.assertRaises(llm.ModelUnavailableError):
                llm.reliable_answer('groq', self.prompt())

    def test_invalid_verdict_does_not_release_draft(self):
        with patch.object(llm,'raw_answer',side_effect=[AIMessage(content='Claim [S1]'),AIMessage(content='maybe')]):
            with self.assertRaises(llm.ModelUnavailableError): llm.reliable_answer('google',self.prompt())

    def test_google_error_classification_preserves_quota_reason(self):
        error=llm.classify_google(RuntimeError('429 RESOURCE_EXHAUSTED'))
        self.assertEqual(error.code,'rate_limit')
        self.assertEqual(error.retry_after,60)

    def test_pacing_reserves_each_provider_separately(self):
        with patch.dict(llm._next_request,{'google':105.,'groq':0.}),patch.object(llm.time,'monotonic',return_value=100.),patch.object(llm.time,'sleep') as sleep:
            llm.pace('google');sleep.assert_called_once_with(5.)
            sleep.reset_mock();llm.pace('groq');sleep.assert_not_called()

    def test_groq_retry_after_and_retry_budget(self):
        import httpx
        from pydantic import SecretStr
        config=llm.settings.model_copy(update={'groq_api_key':SecretStr('fixture-key'),'llm_max_retries':1})
        request=httpx.Request('POST','https://api.groq.com')
        limited=httpx.Response(429,headers={'retry-after':'17'},request=request)
        success=httpx.Response(200,json={'choices':[{'message':{'content':'OK'}}]},request=request)
        with patch.object(llm,'settings',config),patch.object(llm,'pace'),patch.object(llm,'cooldown') as cooldown,patch.object(llm.httpx,'post',side_effect=[limited,success]) as post:
            self.assertEqual(llm.invoke_groq(self.prompt()).text,'OK')
        cooldown.assert_called_once_with('groq',17)
        self.assertEqual(post.call_count,2)

    def test_provider_quota_reason_reaches_ui(self):
        from ragchallenge.gui.presentation import friendly_error
        from types import SimpleNamespace
        message='Groq rate or quota limit reached. Wait before retrying or choose Gemini.'
        self.assertEqual(friendly_error(SimpleNamespace(status_code=429,json=lambda:{'detail':message})),message)

    def test_daily_quota_does_not_retry_or_block_future_requests(self):
        import httpx
        from pydantic import SecretStr
        config=llm.settings.model_copy(update={'groq_api_key':SecretStr('fixture-key')})
        response=httpx.Response(429,json={'error':{'message':'Limit reached: requests per day'}},request=httpx.Request('POST','https://api.groq.com'))
        with patch.dict(llm._quota_until,{'groq':0.}),patch.dict(llm._next_request,{'groq':0.}),patch.object(llm,'settings',config),patch.object(llm.time,'sleep') as sleep,patch.object(llm.httpx,'post',return_value=response) as post:
            for _ in range(2):
                with self.assertRaises(llm.ModelUnavailableError) as caught:
                    llm.invoke_groq(self.prompt())
                self.assertEqual(caught.exception.code,'quota_exhausted')
            self.assertEqual(post.call_count,1)
            sleep.assert_not_called()

    def test_docx_heading_and_section_facts_stay_together(self):
        import tempfile
        from pathlib import Path
        from docx import Document
        from ragchallenge.api.document_processor import DocumentProcessor
        root=Path(__file__).resolve().parents[1]/'tmp'
        with tempfile.TemporaryDirectory(dir=root) as folder:
            folder=Path(folder)
            doc=Document();doc.add_heading('Emergency access',level=1)
            doc.add_paragraph('The incident commander approves access.')
            doc.add_paragraph('Access expires after four hours.')
            doc.add_heading('Other policy',level=1);doc.add_paragraph('Different evidence.')
            path=folder/'facts.docx';doc.save(path)
            config=llm.settings.model_copy(update={'storage_root':folder/'data','data_dir':folder/'data/vectorstore'})
            segments=DocumentProcessor(config).extract_segments(path,'.docx')
            self.assertEqual(len(segments),2)
            self.assertIn('incident commander',segments[0].page_content)
            self.assertIn('four hours',segments[0].page_content)
            self.assertNotIn('Different evidence',segments[0].page_content)
