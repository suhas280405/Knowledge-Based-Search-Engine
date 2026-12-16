"""Maintained Gradio workspace: upload, ask, compare and inspect evidence."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from ragchallenge.api.config import settings
from ragchallenge.api.demo_samples import SAMPLE_QUESTIONS
from ragchallenge.gui.cache_cleanup import cache_activity, cache_lifespan
from ragchallenge.gui.presentation import (CSS, EMPTY_ANSWER, EMPTY_DOCS, EMPTY_SOURCES,
                                         notice, friendly_error, render_answer, render_sources)
from contextlib import ExitStack
from contextvars import ContextVar, copy_context
from concurrent.futures import ThreadPoolExecutor
from html import escape
import os
import base64
import time
import gradio as gr
import requests as http_requests

API_URL = settings.api_base_url
_current_session = ContextVar('anonymous_session', default=None)
EXPIRED = 'This workspace expired or ended. Select Start new workspace, then add your documents again. Old documents are not recovered.'


def get_session():
    state = _current_session.get()
    if not state or state.get('_ended'):
        raise RuntimeError(EXPIRED)
    return state


class SessionRequests:
    def __getattr__(self, method):
        def send(*args, **kwargs):
            state = get_session()
            kwargs['headers'] = dict(kwargs.get('headers', {}), Authorization='Bearer ' + state['token'])
            return getattr(http_requests, method)(*args, **kwargs)
        return send


requests = SessionRequests()


def _new_session():
    try:
        response = http_requests.post(f'{API_URL}/sessions', timeout=15)
        if response.status_code != 200:
            raise gr.Error(friendly_error(response))
        return response.json()
    except http_requests.RequestException:
        raise gr.Error('A new workspace is temporarily unavailable. Please retry shortly.') from None


def browser_callback(function):
    def callback(*args):
        with cache_activity():
            state = args[-1] or _new_session()
            if state.get('_ended') or state.get('expires_at', float('inf')) <= time.time():
                raise gr.Error(EXPIRED)
            marker = _current_session.set(state)
            try:
                result = function(*args[:-1])
                # Discard an in-flight result if the visitor reset while it ran.
                if state.get('_ended'):
                    raise gr.Error('Your workspace changed. Please submit again in the new workspace.')
                return (*result, state) if isinstance(result, tuple) else (result, state)
            finally:
                _current_session.reset(marker)
    return callback


def start_new_workspace(state):
    """Keep the O2 helper contract; the UI maps it to the current components."""
    fresh = _new_session()
    if state:
        state['_ended'] = True
        try:
            http_requests.delete(f'{API_URL}/sessions/current',
                headers={'Authorization':'Bearer ' + state['token']}, timeout=15)
        except http_requests.RequestException:
            pass
    return (fresh, 'New empty workspace. Add a document to begin. Previous documents are not recovered.',
            '', '', '', '', None, None, '', '', '', '', '', '', False, '')


def _failure(exc):
    if isinstance(exc, FileNotFoundError):
        return {'error':'The selected file is no longer available. Choose it again, then select Add documents.'}
    if isinstance(exc, http_requests.Timeout):
        return {'error':'This request took too long. Please try again; a completed upload will appear after Refresh documents.'}
    if isinstance(exc, RuntimeError) and str(exc) == EXPIRED:
        return {'error':EXPIRED}
    return {'error':'The service could not be reached. Please wait a moment and try again.'}


def _json(response):
    return response.json() if response.status_code == 200 else {'error':friendly_error(response)}


def _path(file):
    return os.fspath(file) if isinstance(file, (str, os.PathLike)) else file.name


def upload_document(file_path, user_id=None):
    if not file_path:
        return {'error':'Choose a document first.'}
    try:
        with open(_path(file_path), 'rb') as handle:
            return _json(requests.post(f'{API_URL}/documents/upload', files={'file':handle},
                params={'user_id':user_id or get_session()['user_id']}, timeout=60))
    except (OSError, http_requests.RequestException, ValueError, RuntimeError) as exc:
        return _failure(exc)


def upload_multiple_documents(files, user_id=None):
    if not files:
        return {'error':'Choose at least one document first.'}
    if len(files) > settings.max_batch_files:
        return {'error':f'Choose at most {settings.max_batch_files} files at a time.'}
    try:
        with ExitStack() as stack:
            handles = []
            for file in files:
                path = _path(file)
                if Path(path).stat().st_size > settings.max_upload_bytes:
                    return {'error':f'Each file must be {settings.max_upload_bytes / 2**20:g} MiB or smaller.'}
                handles.append(('files', stack.enter_context(open(path, 'rb'))))
            return _json(requests.post(f'{API_URL}/documents/upload-multiple', files=handles,
                params={'user_id':user_id or get_session()['user_id']}, timeout=60))
    except (OSError, http_requests.RequestException, ValueError, RuntimeError) as exc:
        return _failure(exc)


def _document_request(method, path, **kwargs):
    try:
        return _json(getattr(requests, method)(f'{API_URL}{path}', timeout=60, **kwargs))
    except (OSError, http_requests.RequestException, ValueError, RuntimeError) as exc:
        return _failure(exc)


def list_user_documents(user_id=None):
    return _document_request('get', '/documents/list/' + (user_id or get_session()['user_id']))


def delete_document(document_name, user_id=None):
    return _document_request('delete', f"/documents/{user_id or get_session()['user_id']}/{document_name}")


def get_vectorstore_info(user_id=None):
    return _document_request('get', '/documents/vectorstore/info/' + (user_id or get_session()['user_id']))


def clear_vectorstore(user_id=None):
    return _document_request('post', '/documents/clear/' + (user_id or get_session()['user_id']), params={'confirm':True})


def ask_question(question, knowledge_base_type='personal', user_id=None, provider=None):
    if not question.strip():
        return notice('Add a question', 'Ask something about the documents you selected.', True), '', EMPTY_SOURCES, ''
    if provider == 'Compare both':
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(copy_context().run, ask_question, question, knowledge_base_type, user_id, name)
                       for name in ('Gemini', 'Groq')]
            results = [future.result() for future in futures]
        answers = '<div class="ks-comparison">' + ''.join(r[0] for r in results) + '</div>'
        evidence = ''.join(f'<h3>{name} sources</h3>{r[2]}' for name, r in zip(('Gemini','Groq'), results))
        return answers, results[0][1], evidence, 'Comparison shows two independent answers, not an automatic correctness ranking.'
    label = provider or ('Development mock' if settings.llm_provider == 'mock' else 'Gemini')
    try:
        owner = user_id or get_session()['user_id']
        params = {} if knowledge_base_type == 'default' else {'user_id':owner, 'use_combined':knowledge_base_type == 'combined'}
        if provider:
            params['provider'] = {'Gemini':'google', 'Groq':'groq'}[provider]
        response = requests.post(f'{API_URL}/generate-answer', json={'messages':[{'role':'user','content':question}]}, params=params, timeout=240)
        if response.status_code != 200:
            return f'<section class="ks-answer"><h3>{escape(label)}</h3>{notice("Answer unavailable", friendly_error(response), True)}</section>', '', EMPTY_SOURCES, ''
        result = response.json()
        answer = next((m['content'] for m in reversed(result.get('messages', [])) if m['role'] == 'assistant'), '')
        sources = result.get('sources', [])
        panel = render_answer(answer, label, result.get('model', ''), sources, result.get('citations', []))
        evidence = render_sources(sources, label) or notice('No supporting passages', 'Try a more specific question or add a relevant document.')
        hint = ('Select a citation to find its source, then expand the passage to check the answer.' if sources
                else 'No supporting passages were found in the selected collection. Add a relevant document or try a more specific question.')
        status = result.get('retrieval', {}).get('status')
        if status == 'no_candidates':
            hint = ('No indexed passages were found in this collection. Check that your upload appears as Ready to search. '
                    'Refresh starts an empty workspace. Built-in search does not search your uploads.')
        elif status == 'filtered_out':
            hint = 'Search found candidates, but none passed the relevance filter. Try a more specific question.'
        elif status == 'provider_abstained':
            hint = 'Passages were retrieved, but the AI could not support an answer. Inspect the sources below; try a more specific question or the other provider.'
        return panel, '\n'.join(result.get('questions', [])), evidence, hint
    except (OSError, http_requests.RequestException, ValueError, RuntimeError, KeyError) as exc:
        return f'<section class="ks-answer"><h3>{escape(label)}</h3>{notice("Answer unavailable", _failure(exc)["error"], True)}</section>', '', EMPTY_SOURCES, ''


def ui_ask(question, knowledge_base_type, provider):
    # A staged file in the picker is not an indexed document. Check the actual
    # current workspace, including after refresh/reset, before asking a provider.
    if knowledge_base_type == 'personal':
        result = list_user_documents()
        if 'error' in result:
            return notice('Could not check your documents', result['error'], True), '', EMPTY_SOURCES, ''
        ready = [d for d in result.get('documents', []) if d.get('status') == 'ready' and d.get('chunks', 0) > 0]
        if not ready:
            message = ('Selecting a file only stages it. Click Add documents and wait for Ready to search, then ask again. '
                       'Refreshing or starting a new workspace clears the indexed-document list.')
            return notice('Add documents first', message, True), '', EMPTY_SOURCES, message
    return ask_question(question, knowledge_base_type, provider=provider)


def _workspace_view():
    result = list_user_documents()
    if 'error' in result:
        return notice('Could not refresh documents', result['error'], True), gr.update(choices=[], value=None, interactive=False)
    documents = result.get('documents', [])
    labels, choices, cards = {}, [], []
    for doc in documents:
        name = doc['name']
        labels[name] = labels.get(name, 0) + 1
        label = name if labels[name] == 1 else f'{name} (document {labels[name]})'
        choices.append((label, doc['document_id']))
        status = 'Ready to search' if doc['status'] == 'ready' else 'Needs attention — delete and upload again'
        cards.append(f'<div class="ks-doc"><strong>{escape(label)}</strong><small>{escape(status)} · {int(doc["chunks"])} passages</small></div>')
    display = f'<p>{len(documents)} document(s) in this workspace</p>' + ''.join(cards) if documents else EMPTY_DOCS
    return display, gr.update(choices=choices, value=None, interactive=bool(choices))


def get_document_list_display():
    return _workspace_view()[0]


def _after_action(message):
    display, selector = _workspace_view()
    return message, display, selector, False, EMPTY_ANSWER, '', EMPTY_SOURCES, ''


def ui_upload(files, progress=gr.Progress()):
    if not files:
        return _after_action(notice('Choose documents first', 'Use the file picker above, then select Add documents.', True))
    progress(.1, desc='Reading and indexing documents…')
    result = upload_multiple_documents(files)
    if 'error' in result:
        return _after_action(notice('Documents not added', result['error'], True))
    failures = [r for r in result.get('results', []) if r.get('status') == 'error']
    lines = [f'{result.get("successful_uploads", 0)} of {result.get("total_files", len(files))} files added or already available.']
    for item in failures:
        # Only known error categories are rendered; never echo backend payloads.
        class Failed:
            status_code = item.get('status_code', 400)
            def json(self): return {'detail':item.get('error','')}
        lines.append(f'{item.get("document_name", "Document")}: {friendly_error(Failed())}')
    progress(1, desc='Documents processed')
    return _after_action(notice('Some documents need attention' if failures else 'Documents ready', ' '.join(lines), bool(failures)))


def ui_delete(document_id):
    if not document_id:
        return _after_action(notice('Choose a document', 'Select its filename before deleting.', True))
    result = delete_document(document_id)
    return _after_action(notice('Could not delete document', result['error'], True) if 'error' in result else notice('Document deleted', 'It is no longer available for new answers.'))


def ui_clear(confirmed=False):
    if not confirmed:
        return _after_action(notice('Confirmation needed', 'Select the confirmation checkbox before clearing your documents.', True))
    result = clear_vectorstore()
    return _after_action(notice('Could not clear documents', result['error'], True) if 'error' in result else notice('Documents cleared', 'This workspace is empty. Add a document to begin again.'))


def ui_sample(choice):
    selected = next((item for item in SAMPLE_QUESTIONS if item[0] == choice), SAMPLE_QUESTIONS[0])
    status = _document_request('get', '/demo-samples')
    if not status.get('available'):
        return (gr.skip(), gr.skip(), gr.skip(), EMPTY_ANSWER, '', EMPTY_SOURCES,
                'Samples are temporarily unavailable. You can upload your own document or view the labeled preview below.')
    label, question, provider = selected
    return (question, 'default', provider, EMPTY_ANSWER, '', EMPTY_SOURCES,
            'Synthetic sample selected. Select Ask question to run a live request. Your uploaded documents are not searched. '
            + ('Two independent provider requests will be made.' if provider == 'Compare both' else
               'The missing-evidence example should say there is not enough information.' if label == 'Missing evidence' else
               'Check the cited passages against the answer.'))


def create_interface():
    theme = gr.themes.Soft(primary_hue='teal', secondary_hue='slate', neutral_hue='slate', font=['Segoe UI', 'Arial', 'sans-serif'])
    theme = theme.set(body_text_color='#172033', body_text_color_dark='#f1f5f9',
                      body_text_color_subdued='#475569', body_text_color_subdued_dark='#cbd5e1',
                      button_primary_background_fill='#0f766e', button_primary_background_fill_hover='#115e59',
                      button_primary_background_fill_dark='#5eead4', button_primary_background_fill_hover_dark='#99f6e4',
                      button_primary_text_color='#ffffff', button_primary_text_color_dark='#0f172a',
                      button_primary_text_color_hover='#ffffff', button_primary_text_color_hover_dark='#0f172a',
                      checkbox_label_background_fill_selected='#0f766e', checkbox_label_text_color_selected='#ffffff',
                      checkbox_label_background_fill_selected_dark='#5eead4', checkbox_label_text_color_selected_dark='#0f172a',
                      block_label_background_fill='#f1f5f9', block_label_text_color='#334155',
                      block_label_background_fill_dark='#1e293b', block_label_text_color_dark='#e2e8f0',
                      block_title_text_color='#334155', block_title_text_color_dark='#e2e8f0',
                      input_placeholder_color='#64748b', input_placeholder_color_dark='#94a3b8')
    with gr.Blocks(title='Knowledge Search | Document Q&A', theme=theme, css=CSS) as app:
        state = gr.State(None)
        gr.HTML('<header class="ks-hero"><div class="ks-eyebrow">KNOWLEDGE SEARCH · DOCUMENT Q&amp;A</div><h1>Answers you can trace.</h1><p>Ask your documents a question. Compare Gemini and Groq, then check the passages behind their answers.</p></header>')
        with gr.Group():
            gr.Markdown('### Try it without uploading\nExplore two **fictional sample documents** about the Cedar project and Atlas support. '
                        'No signup or file needed. Questions and retrieved passages go to the selected AI provider when you ask.')
            with gr.Row():
                sample_choice = gr.Dropdown([item[0] for item in SAMPLE_QUESTIONS], value=SAMPLE_QUESTIONS[0][0], label='Sample question', allow_custom_value=False)
                sample = gr.Button('Try a sample', variant='primary', interactive=False)
            with gr.Accordion('Preview if AI is unavailable', open=False):
                gr.Markdown('**Illustrative example, not a live AI result:** “Who manages the Cedar project?” → '
                            '“Maya Rao manages the Cedar project [S1].” '
                            'Source [S1]: sample-v1-cedar.md, Project ownership and launch. '
                            'The missing-salary question should abstain. A live result may differ. '
                            'The screenshot below is an earlier local workflow with synthetic documents and **mock answers**; '
                            'it does not show a successful live provider request or this sample selector.')
                preview = Path(__file__).resolve().parents[3] / 'screenshots' / 'o3-desktop.png'
                if preview.is_file():
                    # This fixed public asset is inline so visitor-cache expiry
                    # cannot remove the fallback from a long-running process.
                    encoded = base64.b64encode(preview.read_bytes()).decode('ascii')
                    gr.HTML(f'<img src="data:image/png;base64,{encoded}" '
                            'alt="Earlier local document workflow with synthetic mock answers, not live AI output" '
                            'style="max-width:100%;max-height:280px;object-fit:contain">')
        with gr.Row(equal_height=False, elem_id='workspace-layout'):
            with gr.Column(scale=4, min_width=280, elem_classes='ks-panel'):
                gr.Markdown('## 1. Add your documents')
                gr.Markdown(f'PDF, DOCX, TXT or Markdown. Up to **{settings.max_upload_bytes/2**20:g} MiB per file**, '
                    f'**{settings.max_batch_files} files per batch**, **{settings.max_workspace_documents} documents** and '
                    f'**{settings.max_workspace_chunks:,} passages** per workspace. Scanned PDFs need OCR and are not supported yet.')
                gr.Markdown('No login. **Refresh starts a new workspace.** Use non-sensitive files; relevant passages are sent to your selected AI provider.')
                files = gr.File(label='Choose documents', file_count='multiple', type='filepath', file_types=['.pdf','.docx','.txt','.md'])
                gr.Markdown('**Selecting a file is step 1.** Click **Add documents** below, then wait for **Ready to search** before asking. '
                            'A filename in the picker alone does not mean it has been indexed in this workspace.')
                upload = gr.Button('Add documents', variant='primary', interactive=False)
                status = gr.HTML(notice('Starting your workspace', 'No login required. Your documents stay separate from other visitors.'), elem_id='workspace-status')
                docs = gr.HTML(EMPTY_DOCS, label='Your documents')
                refresh = gr.Button('Refresh documents', interactive=False)
                with gr.Accordion('Manage documents', open=False):
                    selector = gr.Dropdown(label='Document to delete', choices=[], value=None, interactive=False)
                    delete = gr.Button('Delete selected document', interactive=False)
                    confirm = gr.Checkbox(label='I confirm deletion of all documents in this workspace', value=False)
                    clear = gr.Button('Clear my documents', variant='stop', interactive=False)
                with gr.Accordion('Workspace & privacy', open=False):
                    gr.Markdown(f'No login. Refresh starts a new workspace. Access lasts up to **{settings.session_ttl_seconds/3600:g} hours**. '
                        f'Expired documents are queued for cleanup every **{settings.cleanup_interval_seconds/60:g} minutes**; busy storage may delay deletion. '
                        'Use non-sensitive demo files. Retrieved passages are sent to your selected AI provider. '
                        '**Start new workspace** creates an empty workspace; previous documents are not recovered.')
                reset = gr.Button('Start new workspace')
            with gr.Column(scale=7, min_width=280, elem_classes='ks-panel'):
                gr.Markdown('## 2. Ask a question')
                question = gr.Textbox(label='Your question', placeholder='What does this document say about…?', lines=3, max_lines=8)
                provider = gr.Radio(['Gemini','Groq','Compare both'], value='Gemini', label='Answer provider', info='Compare both sends the question to each provider independently.')
                mode = gr.Radio([('My documents','personal'),('My + built-in documents','combined'),('Built-in documents','default')], value='personal', label='Search in')
                with gr.Accordion('Which documents are searched?', open=False):
                    gr.Markdown('**My documents:** only files in this workspace. **My + built-in documents:** both collections. '
                        '**Built-in documents:** the shared collection, including the fictional Cedar/Atlas samples when prepared. '
                        'If there is not enough evidence, the app says so rather than inventing an answer.')
                ask = gr.Button('Ask question', variant='primary', interactive=False)
                answer = gr.HTML(EMPTY_ANSWER, label='Answer', elem_id='answer-result')
                info = gr.Markdown('')
                gr.Markdown('## 3. Check the sources')
                evidence = gr.HTML(EMPTY_SOURCES, label='Source passages', elem_id='source-passages')
                with gr.Accordion('Search details', open=False):
                    queries = gr.Textbox(label='Queries used', interactive=False, lines=2)
        base_outputs = [status, docs, selector, confirm, answer, queries, evidence, info]
        buttons = [upload, refresh, delete, clear, ask, sample]
        events = []
        events.append(sample.click(browser_callback(ui_sample), [sample_choice,state],
            [question,mode,provider,answer,queries,evidence,info,state], api_name='try_sample',
            trigger_mode='once', show_progress='full', concurrency_limit=1))
        opts = dict(trigger_mode='once', show_progress='full', concurrency_limit=1, concurrency_id='documents')
        events.append(upload.click(browser_callback(ui_upload), [files,state], base_outputs+[state], api_name='add_documents', **opts))
        events.append(refresh.click(browser_callback(lambda:_after_action(notice('Documents refreshed'))), [state], base_outputs+[state], api_name='refresh_documents', **opts))
        events.append(delete.click(browser_callback(ui_delete), [selector,state], base_outputs+[state], api_name='delete_document', **opts))
        events.append(clear.click(browser_callback(ui_clear), [confirm,state], base_outputs+[state], api_name='clear_documents', **opts))
        events.append(ask.click(browser_callback(ui_ask), [question,mode,provider,state], [answer,queries,evidence,info,state],
            api_name='ask', trigger_mode='once', show_progress='full', concurrency_limit=2))
        init_outputs = base_outputs + buttons + [state]
        def new_workspace(current):
            fresh = start_new_workspace(current)[0]
            return (notice('New workspace ready', 'Previous documents are not recovered.'), EMPTY_DOCS,
                    gr.update(choices=[],value=None,interactive=False), False, EMPTY_ANSWER, '', EMPTY_SOURCES, '',
                    *(gr.update(interactive=True) for _ in buttons), fresh, None, '')
        reset.click(new_workspace, [state], init_outputs+[files,question], api_name='new_workspace', trigger_mode='once',
                    cancels=events, show_progress='full')
        def initialize():
            return (*_after_action(notice('Workspace ready', 'Choose documents above to begin.')),
                    *(gr.update(interactive=True) for _ in buttons))
        app.load(browser_callback(initialize), [state], init_outputs, api_name='initialize_workspace', trigger_mode='once')
    return app.queue(max_size=16, default_concurrency_limit=2)


if __name__ == '__main__':
    create_interface().launch(server_name=settings.gui_host, server_port=settings.gui_port,
        share=settings.gui_share, show_error=False, max_file_size=settings.max_upload_bytes,
        blocked_paths=[str(settings.storage_root), str(settings.model_config['env_file'])],
        app_kwargs={'lifespan':cache_lifespan})
