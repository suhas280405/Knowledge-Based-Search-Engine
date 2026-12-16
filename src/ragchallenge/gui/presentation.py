"""Escaped, accessible answer/evidence rendering for the maintained Gradio UI."""
from html import escape
import re

CSS = """
.gradio-container {max-width:1240px!important; margin:auto; padding:24px!important;
 --ks-surface:var(--background-fill-primary); --ks-soft:var(--background-fill-secondary);
 --ks-text:var(--body-text-color); --ks-muted:var(--body-text-color-subdued);
 --ks-line:var(--border-color-primary); --ks-accent:#0f766e; --primary-500:#0f766e;}
.dark .gradio-container {--ks-accent:#5eead4; --primary-500:#5eead4;}
.gradio-container main.app {padding:0!important;}
.ks-hero {padding:12px 0 24px; border-bottom:1px solid var(--ks-line); margin-bottom:8px;}
.ks-eyebrow {font-size:12px; font-weight:700; letter-spacing:.14em; color:var(--ks-accent);}
.ks-hero h1 {font-size:clamp(28px,4vw,42px); line-height:1.15; letter-spacing:-.035em; margin:10px 0;}
.ks-hero p {max-width:65ch; font-size:17px; line-height:1.6; color:var(--ks-muted);}
.ks-panel {border:1px solid var(--ks-line)!important; border-radius:16px!important; padding:20px!important;}
.ks-panel h2 {font-size:20px; margin:0 0 8px;}
.ks-note,.ks-status {padding:12px 14px; border-radius:10px; background:var(--ks-soft); line-height:1.6; overflow-wrap:anywhere;}
.ks-status strong {display:block; color:var(--ks-text);}
.ks-empty {padding:24px 16px; border:1px dashed var(--ks-line); border-radius:12px; line-height:1.6; color:var(--ks-muted);}
.ks-doc {padding:12px 0; border-bottom:1px solid var(--ks-line); overflow-wrap:anywhere;}
.ks-doc strong {display:block;} .ks-doc small {color:var(--ks-muted);}
.ks-comparison {display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:16px;}
.ks-answer {border:1px solid var(--ks-line); border-radius:12px; padding:18px; min-width:0;}
.ks-answer h3 {font-size:18px; margin:0 0 8px;} .ks-answer small {color:var(--ks-muted);}
.ks-answer-text,.ks-passage {white-space:pre-wrap; overflow-wrap:anywhere; line-height:1.75; font-size:16px;}
.ks-answer-text {margin-top:14px;}
.ks-citation {font-weight:700; color:var(--ks-accent); text-decoration:underline; text-underline-offset:3px; padding:2px;}
.ks-evidence details {border:1px solid var(--ks-line); border-radius:10px; padding:12px 16px; margin:10px 0;}
.ks-evidence summary {cursor:pointer; font-weight:600; overflow-wrap:anywhere; min-height:28px; scroll-margin-top:20px;}
.ks-evidence summary:target {outline:3px solid var(--ks-accent); outline-offset:4px;}
.ks-evidence small {display:block; color:var(--ks-muted); margin:10px 0;}
.ks-evidence h3 {font-size:17px; margin:16px 0 6px;}
.gradio-container :is(button,input,textarea,select,summary,a):focus-visible {outline:3px solid var(--ks-accent)!important; outline-offset:3px;}
.gradio-container button {min-height:44px; cursor:pointer;}
.gradio-container :is(.prose,p,label,textarea) {line-height:1.6;}
@media(max-width:720px) {.gradio-container.gradio-container {padding:12px!important;} .ks-panel {padding:16px!important;}
 .ks-comparison {grid-template-columns:minmax(0,1fr);} #workspace-layout {flex-direction:column;} }
@media(prefers-reduced-motion:reduce) {.gradio-container * {animation:none!important; transition:none!important; scroll-behavior:auto!important;}}
"""

EMPTY_ANSWER = '<div class="ks-empty">Your answer will appear here. Try a sample above, or add your own document, then ask a question.</div>'
EMPTY_DOCS = '<div class="ks-empty"><strong>No indexed documents in this workspace.</strong><br>Choose files, then click Add documents. Wait for Ready to search. Files shown in the picker are not searchable until added.</div>'
EMPTY_SOURCES = '<div class="ks-empty">Supporting passages appear here after a search. Select a citation in the answer to find its source.</div>'


def notice(title, message='', error=False):
    # Error/status is conveyed through text and semantics, never just color.
    return f'<div class="ks-status" role="{"alert" if error else "status"}"><strong>{escape(title)}</strong>{escape(message)}</div>'


def friendly_error(response):
    code = response.status_code
    try:
        detail = response.json().get('detail', '')
        detail = detail if isinstance(detail, str) else ''
    except (ValueError, AttributeError, TypeError):
        detail = ''
    if code == 401:
        return 'This workspace expired or ended. Select Start new workspace, then add your documents again.'
    if code == 403:
        return 'That document belongs to a different workspace. Refresh your document list.'
    if code == 404:
        return 'That document is no longer available. Refresh the list and select another document.'
    if code == 429:
        if any(provider in detail.lower() for provider in ('groq','gemini')) and 'quota' in detail.lower():
            return detail
        if 'rate or quota' in detail.lower():
            return detail
        if 'daily' in detail.lower():
            return 'The demo has reached its daily allowance. Please try again after 00:00 UTC.'
        return 'The demo is busy or receiving too many requests. Please wait a moment and try again.'
    if code == 413:
        return 'An upload or storage limit was reached. Try a smaller file, fewer files, or delete documents you no longer need.'
    if code == 415:
        return 'Choose a PDF, DOCX, TXT or Markdown file. Its contents must match its file type.'
    if code == 400:
        if 'extractable' in detail.lower() or 'scanned' in detail.lower():
            return 'No readable text was found. Scanned PDFs need OCR; try a text-based PDF or another supported file.'
        if 'encrypted' in detail.lower():
            return 'Password-protected PDFs are not supported. Try an unlocked copy.'
        return 'This file could not be read. Check that it is not empty or damaged, then try another file.'
    if code == 503 and 'citation' in detail.lower():
        return 'The model returned an answer without valid source citations. Try again or choose the other provider.'
    if code == 503 and any(word in detail.lower() for word in ('gemini', 'groq', 'evidence check')):
        return detail
    if code in (502, 503, 504):
        return f'The service could not complete this request ({code}). Try again shortly or choose the other answer provider.'
    return 'This request could not be completed. Check your selection and try again.'


def render_answer(answer, provider, model, sources, citations):
    slug = 'groq' if provider == 'Groq' else 'google'
    valid = {s.get('citation_id') for s in sources}.intersection(citations)
    text = escape(answer)
    text = re.sub(r'\[S\d+\]', lambda m: (
        f'<a class="ks-citation" href="#source-{slug}-{m[0][1:-1]}" aria-label="Read {provider} source {m[0][1:-1]}">{m[0]}</a>'
        if m[0][1:-1] in valid else m[0]), text)
    if answer.startswith('[MOCK MODE]'):
        label = 'Development mock — not a live AI answer'
    elif "I don't have enough information to answer" in answer:
        label = 'Not enough evidence — add a relevant document or rephrase your question'
    else:
        label = 'Cited answer' if citations else 'Answer'
    return (f'<section class="ks-answer"><h3>{escape(provider)}</h3><small>{escape(model)} · {escape(label)}</small>'
            f'<div class="ks-answer-text">{text}</div></section>')


def render_sources(sources, provider):
    slug = 'groq' if provider == 'Groq' else 'google'
    parts = []
    for source in sources:
        label = str(source.get('citation_id', ''))
        if not re.fullmatch(r'S\d+', label):
            continue
        location = []
        if source.get('page') is not None:
            location.append('Page ' + str(source['page']))
        if source.get('section'):
            location.append('Section: ' + str(source['section']))
        location.append('My documents' if source.get('knowledge_base') == 'personal' else 'Built-in documents')
        title = f"[{label}] {source.get('filename', 'Untitled document')}"
        parts.append(f'<details><summary id="source-{slug}-{label}" tabindex="0">{escape(title)}</summary>'
                     f'<small>{escape(" · ".join(location))}</small><div class="ks-passage">{escape(str(source.get("passage", "")))}</div></details>')
    return '<div class="ks-evidence">' + ''.join(parts) + '</div>' if parts else ''
