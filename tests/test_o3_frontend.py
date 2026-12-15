"""Presentation, document selection and UI request boundaries; no live providers."""
from concurrent.futures import ThreadPoolExecutor
import asyncio
from pathlib import Path
from threading import Event
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

from ragchallenge.gui import enhanced_main as gui
from ragchallenge.gui.presentation import render_answer, render_sources, friendly_error


class FrontendTests(unittest.TestCase):
    def setUp(self):
        self.marker = gui._current_session.set({'token':'fixture','user_id':'owner'})

    def tearDown(self):
        gui._current_session.reset(self.marker)

    def test_citations_link_to_provider_specific_expandable_sources(self):
        sources = [dict(citation_id='S1', filename='facts.txt', passage='Cedar launches in March.', page=2,
                        section='Launch', knowledge_base='personal')]
        for provider, slug in [('Gemini','google'),('Groq','groq')]:
            answer = render_answer('March [S1]', provider, 'fixture', sources, ['S1'])
            evidence = render_sources(sources, provider)
            self.assertIn(f'href="#source-{slug}-S1"', answer)
            self.assertIn(f'id="source-{slug}-S1"', evidence)
            self.assertIn('<details>', evidence)
            self.assertIn('Page 2', evidence)
            self.assertIn('Section: Launch', evidence)

    def test_untrusted_text_and_unknown_citations_cannot_create_html_or_links(self):
        sources = [dict(citation_id='S1',filename='<img src=x onerror=bad()>', passage='<script>bad()</script>')]
        answer = render_answer('<script>bad()</script> [S1] [S99]', 'Gemini','fixture', sources,['S1'])
        evidence = render_sources(sources, 'Gemini')
        self.assertNotIn('<script>', answer + evidence)
        self.assertNotIn('<img', evidence)
        self.assertIn('&lt;script&gt;', evidence)
        self.assertNotIn('href="#source-google-S99"', answer)
        self.assertEqual(render_sources([dict(citation_id='S1" onclick="bad')], 'Gemini'), '')

    def test_errors_are_actionable_and_do_not_echo_backend_payloads(self):
        for code, part in [(401,'Start new workspace'),(429,'busy'),(413,'smaller'),(415,'PDF'),(503,'503')]:
            response = Mock(status_code=code)
            response.json.return_value = {'detail':'secret-fixture <script>private</script>'}
            message = friendly_error(response)
            self.assertIn(part, message)
            self.assertNotIn('secret-fixture', message)
        response.status_code=400
        response.json.return_value={'detail':'No extractable text; scanned PDF'}
        self.assertIn('OCR', friendly_error(response))

    def test_document_picker_uses_names_and_keeps_ids_behind_values(self):
        docs = [dict(name='same.txt', document_id=ident, status='ready', chunks=2) for ident in ('id-a','id-b')]
        with patch.object(gui,'list_user_documents',return_value={'documents':docs}):
            display, update = gui._workspace_view()
        self.assertNotIn('id-a', display)
        self.assertEqual(update['choices'], [('same.txt','id-a'),('same.txt (document 2)','id-b')])
        self.assertIn('Ready to search', display)

    def test_no_delete_without_selection_or_clear_without_confirmation(self):
        with patch.object(gui,'list_user_documents',return_value={'documents':[]}), \
             patch.object(gui,'delete_document') as delete, patch.object(gui,'clear_vectorstore') as clear:
            self.assertIn('Choose a document', gui.ui_delete(None)[0])
            self.assertIn('Confirmation', gui.ui_clear(False)[0])
        delete.assert_not_called(); clear.assert_not_called()

    def test_batch_handles_are_closed_on_transport_failure(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory(dir=root/'tmp') as folder:
            path = Path(folder)/'fixture.txt'; path.write_text('Synthetic fixture')
            handles = []
            def fail(*args, **kwargs):
                handles.extend(h for _, h in kwargs['files'])
                raise gui.http_requests.Timeout('secret-fixture')
            with patch.object(gui.requests,'post',side_effect=fail):
                result = gui.upload_multiple_documents([str(path)])
            self.assertTrue(all(h.closed for h in handles))
            self.assertIn('too long', result['error'])
            self.assertNotIn('secret-fixture', result['error'])

    def test_compare_keeps_distinct_source_targets(self):
        def post(*args, **kwargs):
            provider = kwargs['params']['provider']
            response = Mock(status_code=200)
            response.json.return_value = dict(model=provider, citations=['S1'],
                messages=[dict(role='assistant',content='March [S1]')],
                sources=[dict(citation_id='S1',filename='facts.txt',passage='March')])
            return response
        with patch.object(gui.requests,'post',side_effect=post):
            answer, _, sources, _ = gui.ask_question('When?', provider='Compare both')
        for slug in ('google','groq'):
            self.assertIn(f'href="#source-{slug}-S1"', answer)
            self.assertIn(f'id="source-{slug}-S1"', sources)

    def test_reset_invalidates_an_older_callback_result(self):
        entered, finish = Event(), Event()
        state = {'user_id':'old','token':'old-token','expires_at':time.time()+1000}
        def work():
            entered.set(); finish.wait(5)
            return 'Old answer'
        wrapped = gui.browser_callback(work)
        with ThreadPoolExecutor(max_workers=1) as pool:
            running = pool.submit(wrapped, state)
            self.assertTrue(entered.wait(5))
            fresh = {'user_id':'new','token':'new-token'}
            with patch.object(gui.http_requests,'post',return_value=Mock(status_code=200,json=lambda:fresh)), \
                 patch.object(gui.http_requests,'delete'):
                gui.start_new_workspace(state)
            finish.set()
            with self.assertRaises(Exception) as caught:
                running.result()
            self.assertIn('workspace changed', str(caught.exception))

    def test_ui_has_labeled_controls_bounded_submit_events_and_no_id_textbox(self):
        # Gradio creates fallback event loops when built without a running loop.
        async def build():
            return gui.create_interface()
        app = asyncio.run(build())
        config = app.config
        self.assertTrue(any(c['type']=='html' and 'data:image/png;base64,' in c['props'].get('value','')
                            for c in config['components']))
        self.assertFalse(any(c['type']=='textbox' and 'ID' in c['props'].get('label','') for c in config['components']))
        self.assertTrue(any(c['type']=='dropdown' and c['props'].get('label')=='Document to delete' for c in config['components']))
        for name in ('add_documents','ask','delete_document','clear_documents'):
            dependency=next(d for d in config['dependencies'] if d['api_name']==name)
            self.assertEqual(dependency['trigger_mode'], 'once')
            self.assertEqual(dependency['show_progress'], 'full')

