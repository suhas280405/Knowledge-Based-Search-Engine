import {apiRequest, getSession} from './api-client.js';
import {clearConversation, loadConversation, saveConversation} from './conversation-store.js';

const form = document.querySelector('#ask-form');
const question = document.querySelector('#question');
const thread = document.querySelector('#thread');
const welcome = document.querySelector('#welcome');
const suggestions = document.querySelector('#suggestions');
const newThread = document.querySelector('#new-question');
const status = document.querySelector('#thread-status');
const submit = document.querySelector('#submit-question');
const template = document.querySelector('#turn-template');
const scope = document.querySelector('#search-scope');
const sampleOption = scope.querySelector('[value="sample"]');
const panel = document.querySelector('#sources-panel');
const sourceList = document.querySelector('#source-list');
const scrollArea = document.querySelector('#conversation-scroll');
const historyNotice = document.querySelector('#history-notice');
let sessionReady = false, initializing = false, sampleAvailable = false, active = null, sourceTrigger = null;
let workspaceOwner = null, turns = [], restoreOwner = null, restoring = false, suspendedTurn = null;

function persistConversation() {
  if (!workspaceOwner || restoring) return;
  const saved = saveConversation(workspaceOwner, {
    turns: turns.map(({question, scope, state, answer, citations, sources, retrievalStatus, message}) =>
      ({question, scope, state, answer, citations, sources, retrievalStatus, message})),
    draft: question.value, scope: scope.value, scrollTop: scrollArea.scrollTop,
  });
  historyNotice.hidden = saved;
  historyNotice.textContent = saved ? '' : 'This conversation could not be saved in this tab. It may be lost on refresh.';
}

function setControls() {
  submit.disabled = !sessionReady || !!active;
  scope.disabled = !sessionReady || !!active;
  form.setAttribute('aria-busy', String(!!active));
  document.querySelectorAll('.retry-answer').forEach(button => { button.disabled = !sessionReady || !!active; });
}

async function initialize() {
  if (initializing) return;
  initializing = true;
  try {
    const session = await getSession();
    workspaceOwner = session.user_id;
    sessionReady = true;
    try { sampleAvailable = (await apiRequest('/demo-samples')).available === true; }
    catch { sampleAvailable = false; }
    sampleOption.disabled = !sampleAvailable;
    sampleOption.textContent = sampleAvailable ? 'Sample documents' : 'Sample documents unavailable';
    if (restoreOwner !== workspaceOwner) { restoreOwner = workspaceOwner; restoreConversation(); }
    if (!sampleAvailable && scope.value === 'sample') scope.value = 'personal';
    suggestions.hidden = !sampleAvailable || thread.children.length > 0;
  } catch { sessionReady = false; }
  finally { initializing = false; setControls(); }
}

function closeSources(restoreFocus = false) {
  panel.hidden = true;
  document.querySelector('.explore-main').classList.remove('sources-open');
  document.querySelectorAll('.view-sources').forEach(button => button.setAttribute('aria-expanded', 'false'));
  if (restoreFocus && sourceTrigger?.isConnected) sourceTrigger.focus();
}

function openSources(turn, selectedId, trigger) {
  sourceTrigger = trigger;
  sourceList.replaceChildren();
  const sources = turn.sources;
  document.querySelector('#sources-count').textContent = String(sources.length);
  document.querySelector('.panel-context').textContent = turn.retrievalStatus === 'provider_abstained'
    ? 'Retrieved passages did not support an answer and may be unrelated.'
    : 'Evidence for this response';
  let target = null;
  for (const source of sources) {
    const section = document.createElement('section'); section.className = 'panel-document';
    const label = document.createElement('span'); label.textContent = source.citation_id;
    const title = document.createElement('h3'); title.textContent = source.filename || 'Untitled document';
    const location = document.createElement('p');
    location.textContent = [source.page != null ? `Page ${source.page}` : '', source.section || ''].filter(Boolean).join(' · ') || 'Source passage';
    const passage = document.createElement('blockquote'); passage.tabIndex = -1; passage.textContent = source.passage || '';
    section.append(label, title, location, passage); sourceList.append(section);
    if (source.citation_id === selectedId) target = passage;
  }
  panel.hidden = false;
  document.querySelector('.explore-main').classList.add('sources-open');
  document.querySelectorAll('.view-sources').forEach(button => button.setAttribute('aria-expanded', String(button === trigger)));
  const focusTarget = target || sourceList.querySelector('blockquote') || document.querySelector('#close-sources');
  focusTarget.focus({preventScroll: true});
  if (target) panel.scrollTop += target.getBoundingClientRect().top - panel.getBoundingClientRect().top - 80;
}
document.querySelector('#close-sources').addEventListener('click', () => closeSources(true));
document.addEventListener('keydown', event => { if (event.key === 'Escape' && !panel.hidden) closeSources(true); });

// Render a safe subset of Markdown and validated citation labels using DOM nodes.
function appendInline(parent, text, turn, allowed) {
  const token = /(\*\*[^*\n]+\*\*|\[S\d+\])/g;
  let last = 0;
  for (const match of text.matchAll(token)) {
    parent.append(document.createTextNode(text.slice(last, match.index)));
    const value = match[0];
    if (value.startsWith('**')) {
      const strong = document.createElement('strong');
      appendInline(strong, value.slice(2, -2), turn, allowed); parent.append(strong);
    } else {
      const id = value.slice(1, -1);
      const source = turn.sources.find(item => item.citation_id === id);
      if (source && allowed.has(id)) {
        const button = document.createElement('button'); button.type = 'button'; button.className = 'cite';
        button.textContent = id.slice(1); button.setAttribute('aria-label', `View source ${id.slice(1)}, ${source.filename || 'document'}`);
        button.addEventListener('click', () => openSources(turn, id, button)); parent.append(button);
      } else parent.append(document.createTextNode(value));
    }
    last = match.index + value.length;
  }
  parent.append(document.createTextNode(text.slice(last)));
}

function renderAnswer(container, text, turn, citations) {
  container.replaceChildren();
  const allowed = new Set(citations);
  let list = null;
  for (const line of text.split(/\r?\n/)) {
    if (!line.trim()) { list = null; continue; }
    const bullet = line.match(/^\s*[-*]\s+(.+)$/);
    const heading = line.match(/^#{1,6}\s+(.+)$/);
    if (bullet) {
      if (!list) { list = document.createElement('ul'); container.append(list); }
      const item = document.createElement('li'); appendInline(item, bullet[1], turn, allowed); list.append(item);
    } else {
      list = null;
      const element = document.createElement(heading ? 'h4' : 'p');
      appendInline(element, heading ? heading[1] : line, turn, allowed); container.append(element);
    }
  }
}

function errorMessage(error) {
  if (error.status === 401) return 'Your workspace expired. Start a new workspace to continue.';
  if (error.status === 429) return 'The service is busy or a limit was reached. Please try again later.';
  if (error.status === 403) return 'This workspace cannot access the selected documents.';
  if (error.status === 0) return 'The connection was interrupted. Check your connection and try again.';
  return error.message || 'The answer is temporarily unavailable. Please try again.';
}

function noteFor(result) {
  const retrieval = result.retrieval?.status;
  if (retrieval === 'no_candidates') return 'No indexed passages were found in this collection. Add a relevant document or choose another scope.';
  if (retrieval === 'filtered_out') return 'No passages passed the relevance check. Try a more specific question.';
  if (retrieval === 'provider_abstained') return 'The available passages did not support an answer. You can inspect them below.';
  return '';
}

function showFailure(turn, message) {
  turn.state = 'failed'; turn.message = message;
  const node = turn.node;
  node.querySelector('.retrieval summary span').textContent = 'Answer unavailable';
  node.querySelector('.thinking').hidden = true;
  node.querySelector('.retrieval-info').hidden = true;
  node.querySelector('.retrieval').open = false;
  node.querySelector('.turn-result').hidden = false;
  node.querySelector('.answer-copy').textContent = message;
  node.querySelector('.result-note').hidden = true;
  node.querySelector('.view-sources').hidden = true;
  node.querySelector('.copy-answer').hidden = true;
  node.querySelector('.retry-answer').hidden = false;
  status.textContent = message;
  persistConversation();
}

function showAnswer(turn) {
  const node = turn.node;
  renderAnswer(node.querySelector('.answer-copy'), turn.answer, turn, turn.citations);
  node.querySelector('.retrieval summary span').textContent = turn.sources.length ? `${turn.sources.length} ${turn.sources.length === 1 ? 'passage' : 'passages'} found` : 'No supporting passages found';
  node.querySelector('.thinking').hidden = true;
  const info = node.querySelector('.retrieval-info'); info.textContent = turn.sources.length ? 'Open Sources to inspect the passages returned for this answer.' : 'No supporting passages were returned.'; info.hidden = false;
  node.querySelector('.retrieval').open = false;
  node.querySelector('.turn-result').hidden = false;
  const note = node.querySelector('.result-note'); note.textContent = noteFor({retrieval: {status: turn.retrievalStatus}}); note.hidden = !note.textContent;
  const sourcesButton = node.querySelector('.view-sources'); sourcesButton.hidden = !turn.sources.length;
  const label = turn.retrievalStatus === 'provider_abstained' ? (turn.sources.length === 1 ? 'retrieved passage' : 'retrieved passages') : (turn.sources.length === 1 ? 'source' : 'sources');
  sourcesButton.textContent = `${turn.sources.length} ${label}`;
  node.querySelector('.copy-answer').hidden = false;
  node.querySelector('.retry-answer').hidden = true;
}

async function runTurn(turn) {
  if (active || !sessionReady) return;
  const node = turn.node, controller = new AbortController();
  active = {turn, controller}; setControls();
  turn.state = 'pending'; persistConversation();
  node.querySelector('.retrieval').open = true;
  node.querySelector('.thinking').hidden = false;
  node.querySelector('.retrieval-info').hidden = true;
  node.querySelector('.retrieval summary span').textContent = 'Searching and preparing an answer…';
  node.querySelector('.turn-result').hidden = true;
  status.textContent = 'Searching and preparing an answer.';
  try {
    const session = await getSession();
    if (turn.scope === 'personal') {
      const library = await apiRequest(`/documents/list/${encodeURIComponent(session.user_id)}`, {signal: controller.signal});
      if (!Array.isArray(library.documents)) throw new Error('Could not check your document library. Please try again.');
      if (!library.documents.some(doc => doc.status === 'ready')) throw new Error('Add a document and wait for it to be ready before asking a question.');
    } else if (!sampleAvailable) throw new Error('Sample documents are unavailable. Choose your documents or try again later.');
    if (controller.signal.aborted) return;
    const params = turn.scope === 'personal' ? `?user_id=${encodeURIComponent(session.user_id)}` : '';
    const result = await apiRequest(`/generate-answer${params}`, {method: 'POST', signal: controller.signal, body: {messages: [{role: 'user', content: turn.question}]}});
    if (controller.signal.aborted || active?.turn !== turn) return;
    const answer = Array.isArray(result.messages) ? [...result.messages].reverse().find(message => message.role === 'assistant')?.content : null;
    if (typeof answer !== 'string' || !answer.trim()) throw new Error('The server returned an incomplete answer. Please try again.');
    turn.sources = Array.isArray(result.sources) ? result.sources.filter(source => source && /^S\d+$/.test(source.citation_id) && typeof source.passage === 'string') : [];
    turn.answer = answer; turn.citations = Array.isArray(result.citations) ? result.citations : [];
    turn.retrievalStatus = result.retrieval?.status || ''; turn.state = 'answered';
    showAnswer(turn); persistConversation();
    status.textContent = 'Answer ready.';
  } catch (error) {
    if (!controller.signal.aborted && active?.turn === turn) showFailure(turn, errorMessage(error));
  } finally {
    if (active?.turn === turn) { active = null; setControls(); }
  }
}

function createTurn(value, selectedScope) {
  const node = template.content.firstElementChild.cloneNode(true);
  const turn = {node, question: value, scope: selectedScope, sources: [], citations: [], state: 'pending'};
  node.querySelector('.turn-question').textContent = value;
  node.querySelector('.view-sources').addEventListener('click', event => openSources(turn, null, event.currentTarget));
  node.querySelector('.copy-answer').addEventListener('click', async event => {
    try { await navigator.clipboard.writeText(node.querySelector('.answer-copy').innerText); event.currentTarget.textContent = 'Copied'; }
    catch { status.textContent = 'Select the answer text to copy it in this browser.'; }
  });
  node.querySelector('.retry-answer').addEventListener('click', () => runTurn(turn));
  node.querySelector('.cancel-loading').addEventListener('click', () => {
    if (active?.turn !== turn) return;
    active.controller.abort(); active = null; setControls();
    showFailure(turn, 'Stopped waiting. The server may still finish processing the request.');
  });
  thread.append(node);
  turns.push(turn);
  if (thread.children.length === 1) {
    const list = document.querySelector('#history-list'); list.replaceChildren();
    const button = document.createElement('button'); button.textContent = value; button.title = value;
    button.addEventListener('click', () => scrollToTurn(node)); list.append(button);
  }
  welcome.hidden = true; suggestions.hidden = true; newThread.hidden = false;
  question.placeholder = 'Ask another question…';
  return turn;
}

function scrollToTurn(node) {
  scrollArea.scrollTo({top: scrollArea.scrollTop + node.getBoundingClientRect().top - scrollArea.getBoundingClientRect().top - 24,
    behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth'});
}

function startTurn(value, selectedScope) {
  if (active || !sessionReady) return;
  const turn = createTurn(value, selectedScope);
  question.value = '';
  const node = turn.node;
  scrollToTurn(node);
  runTurn(turn);
}

form.addEventListener('submit', event => { event.preventDefault(); const value = question.value.trim(); if (value) startTurn(value, scope.value); else question.focus(); });
document.querySelector('[data-question]').addEventListener('click', event => { if (sampleAvailable) { scope.value = 'sample'; startTurn(event.currentTarget.dataset.question, 'sample'); } });
function resetThread() {
  if (active) { active.controller.abort(); active = null; }
  turns = [];
  clearConversation(); historyNotice.hidden = true; historyNotice.textContent = '';
  thread.replaceChildren(); closeSources();
  const history = document.querySelector('#history-list'); history.replaceChildren();
  const hint = document.createElement('p'); hint.textContent = 'Your question appears here.'; history.append(hint);
  welcome.hidden = false; suggestions.hidden = !sampleAvailable; newThread.hidden = true;
  question.value = ''; question.placeholder = 'Ask anything about your documents…'; setControls();
}
newThread.addEventListener('click', () => { resetThread(); status.textContent = 'New thread started.'; question.focus(); });
window.addEventListener('workspace-session', event => {
  if (event.detail.type === 'expired') { sessionReady = false; sampleAvailable = false; workspaceOwner = null; restoreOwner = null; resetThread(); status.textContent = 'Your workspace expired.'; }
  else if (event.detail.type === 'ready' && !sessionReady) initialize();
});
question.addEventListener('input', persistConversation);
scope.addEventListener('change', persistConversation);
window.addEventListener('pagehide', () => {
  persistConversation();
  if (active) { suspendedTurn = active.turn; active.controller.abort(); active = null; }
});
window.addEventListener('pageshow', event => {
  if (event.persisted && suspendedTurn) {
    showFailure(suspendedTurn, 'The page changed while waiting. The server may still finish processing. You can try again.');
    suspendedTurn = null; setControls();
  }
});

function restoreConversation() {
  const saved = loadConversation(workspaceOwner);
  if (!saved) return;
  restoring = true;
  for (const entry of saved.turns) {
    if (!entry || typeof entry.question !== 'string' || !entry.question.trim() || !['personal', 'sample'].includes(entry.scope)) continue;
    const turn = createTurn(entry.question, entry.scope);
    if (entry.state === 'answered' && typeof entry.answer === 'string') {
      turn.state = 'answered'; turn.answer = entry.answer;
      turn.sources = Array.isArray(entry.sources) ? entry.sources.filter(source => source && /^S\d+$/.test(source.citation_id) && typeof source.passage === 'string') : [];
      turn.citations = Array.isArray(entry.citations) ? entry.citations.filter(value => typeof value === 'string') : [];
      turn.retrievalStatus = typeof entry.retrievalStatus === 'string' ? entry.retrievalStatus : '';
      showAnswer(turn);
    } else {
      showFailure(turn, entry.state === 'pending' ? 'The page changed while waiting. The server may still finish processing. You can try again.' : typeof entry.message === 'string' ? entry.message : 'The answer was not completed. You can try again.');
    }
  }
  if (typeof saved.draft === 'string') question.value = saved.draft.slice(0, 10000);
  if (saved.scope === 'sample' && sampleAvailable) scope.value = 'sample';
  else scope.value = 'personal';
  restoring = false;
  if (Number.isFinite(saved.scrollTop)) requestAnimationFrame(() => { scrollArea.scrollTop = Math.max(0, saved.scrollTop); persistConversation(); });
  else persistConversation();
}
initialize();
