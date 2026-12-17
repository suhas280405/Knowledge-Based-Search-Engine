import {apiRequest, getSession} from './api-client.js';

const list = document.querySelector('#document-list');
const search = document.querySelector('#search');
const empty = document.querySelector('#empty');
const feedback = document.querySelector('#feedback');
const input = document.querySelector('#file-input');
const retry = document.querySelector('#retry-documents');
const sampleStatus = document.querySelector('#sample-status');
let documents = [], activeFilter = 'all', owner = null, generation = 0;
let busy = true, loaded = false, stale = true, loadingVersion = null;

function setBusy(value) {
  busy = value;
  input.disabled = value || !owner || stale;
  list.setAttribute('aria-busy', String(value));
  list.querySelectorAll('button').forEach(button => { button.disabled = value || stale; });
}

function describeError(error) {
  if (error.status === 401) return 'Your workspace has expired. Start a new workspace to continue.';
  if (error.status === 403) return 'This workspace cannot access the requested document.';
  if (error.status === 429) return 'The workspace is busy or has reached a limit. Please try again later.';
  if (error.status === 0) return 'The connection was interrupted. Refresh the library before retrying.';
  if (error.status >= 500) return 'The document service is unavailable. Please try again.';
  return error.message || 'The request could not be completed.';
}

function renderDocuments() {
  const query = search.value.trim().toLocaleLowerCase();
  const visible = documents.filter(doc => (activeFilter === 'all' || (activeFilter === 'ready' ? doc.status === 'ready' : doc.status !== 'ready')) && doc.name.toLocaleLowerCase().includes(query));
  list.replaceChildren();
  for (const doc of visible) {
    const row = document.createElement('article'); row.className = 'document-row';
    const identity = document.createElement('div'); identity.className = 'doc-identity';
    const icon = document.createElement('span'); icon.className = 'doc-icon'; icon.setAttribute('aria-hidden', 'true'); icon.textContent = '≡';
    const text = document.createElement('div');
    const title = document.createElement('h3'); title.textContent = doc.name;
    const detail = document.createElement('p'); detail.textContent = doc.status === 'ready' ? `${doc.chunks} ${doc.chunks === 1 ? 'passage' : 'passages'} indexed` : doc.status === 'failed' ? 'Indexing did not complete. Try uploading the file again.' : 'Document processing is not complete.';
    text.append(title, detail); identity.append(icon, text);
    const type = document.createElement('span'); type.className = 'doc-type'; type.textContent = (doc.file_type || '').replace(/^\./, '').toUpperCase() || 'File';
    const end = document.createElement('div'); end.className = 'document-end';
    const status = document.createElement('span'); status.className = 'doc-status';
    status.textContent = ({ready: 'Ready to search', processing: 'Processing', failed: 'Failed', deleting: 'Deleting'})[doc.status] || 'Unavailable';
    const remove = document.createElement('button'); remove.type = 'button'; remove.className = 'delete-document'; remove.textContent = 'Delete';
    remove.setAttribute('aria-label', `Delete ${doc.name}`); remove.disabled = busy || stale;
    remove.addEventListener('click', () => deleteDocument(doc));
    end.append(status, remove); row.append(identity, type, end); list.append(row);
  }
  document.querySelector('#count').textContent = documents.length;
  empty.hidden = !loaded || visible.length > 0;
  empty.textContent = documents.length ? 'No documents match your search or filter.' : 'Your library is empty. Add a document to get started.';
}

async function refreshDocuments(expectedGeneration = generation) {
  const response = await apiRequest(`/documents/list/${encodeURIComponent(owner)}`);
  if (expectedGeneration !== generation) return false;
  if (!Array.isArray(response.documents)) throw new Error('Unexpected document list response.');
  documents = response.documents.filter(doc => typeof doc.document_id === 'string' && typeof doc.name === 'string');
  loaded = true; stale = false; retry.hidden = true; renderDocuments();
  return true;
}

async function loadDocuments() {
  const version = generation;
  if (loadingVersion === version) return;
  loadingVersion = version;
  setBusy(true); feedback.textContent = 'Loading your documents…';
  try {
    const session = await getSession();
    if (version !== generation) return;
    owner = session.user_id;
    if (await refreshDocuments(version)) feedback.textContent = '';
  } catch (error) {
    if (version !== generation) return;
    feedback.textContent = `${describeError(error)}${loaded ? ' The list may be out of date.' : ''}`;
    stale = true; retry.hidden = false;
  } finally {
    if (loadingVersion === version) loadingVersion = null;
    if (version === generation) setBusy(false);
  }
}

async function loadSampleStatus() {
  const version = generation;
  try {
    const result = await apiRequest('/demo-samples');
    if (version !== generation) return;
    sampleStatus.textContent = result.available ? 'Fictional sample documents are available to search separately from your uploads.' : 'Sample documents are not currently available. Your uploads remain available in your workspace.';
  } catch { if (version === generation) sampleStatus.textContent = 'Sample availability could not be checked. Your uploads are separate from the samples.'; }
}

async function uploadFiles(files) {
  if (busy || stale || !owner || !files.length) return;
  const version = generation, results = [];
  setBusy(true);
  try {
    for (const file of files) {
      if (version !== generation) return;
      if (!/\.(pdf|docx|txt|md)$/i.test(file.name)) { results.push(`${file.name}: unsupported file type.`); continue; }
      feedback.textContent = `Uploading and indexing ${file.name}…`;
      const body = new FormData(); body.append('file', file);
      try {
        const result = await apiRequest('/documents/upload', {method: 'POST', body});
        if (version !== generation) return;
        if (result.status !== 'success' || typeof result.document_id !== 'string') throw new Error('Unexpected upload response. Check the library before retrying.');
        results.push(`${file.name}: ${result.duplicate ? 'already indexed' : 'indexed'}.`);
      } catch (error) {
        if (version !== generation) return;
        results.push(`${file.name}: ${describeError(error)}`);
        if (!error.status || error.status === 401 || error.status === 429 || error.status >= 500) { results.push('Remaining files were not submitted. Check the library before retrying.'); break; }
      }
    }
  } finally {
    if (version === generation) {
      try { await refreshDocuments(version); }
      catch { stale = true; retry.hidden = false; results.push('Could not refresh the library. Refresh it before retrying.'); }
      if (version === generation) { feedback.textContent = results.join(' '); setBusy(false); }
    }
  }
}

async function deleteDocument(doc) {
  if (busy || stale || !owner || !window.confirm(`Delete “${doc.name}” from this workspace? This removes its indexed passages.`)) return;
  const version = generation;
  setBusy(true); feedback.textContent = `Deleting ${doc.name}…`;
  let result = '';
  try {
    const response = await apiRequest(`/documents/${encodeURIComponent(owner)}/${encodeURIComponent(doc.document_id)}`, {method: 'DELETE'});
    if (response.status !== 'success') throw new Error('Unexpected deletion response. Check the library before retrying.');
    result = `${doc.name} was deleted.`;
  } catch (error) { result = `${doc.name}: ${describeError(error)}`; }
  finally {
    if (version === generation) {
      try { await refreshDocuments(version); }
      catch { stale = true; retry.hidden = false; result += ' Could not refresh the library. Refresh it before retrying.'; }
      if (version === generation) { feedback.textContent = result; setBusy(false); }
    }
  }
}

document.querySelectorAll('[data-filter]').forEach(button => button.addEventListener('click', () => {
  activeFilter = button.dataset.filter;
  document.querySelectorAll('[data-filter]').forEach(item => { const selected = item === button; item.classList.toggle('active', selected); item.setAttribute('aria-pressed', String(selected)); });
  renderDocuments();
}));
search.addEventListener('input', renderDocuments);
input.addEventListener('change', event => { const files = Array.from(event.target.files); event.target.value = ''; uploadFiles(files); });
retry.addEventListener('click', () => { if (!busy) loadDocuments(); });
window.addEventListener('workspace-session', event => {
  if (event.detail.type === 'expired') {
    generation++; owner = null; documents = []; loaded = false; stale = true;
    retry.hidden = true; feedback.textContent = 'Your workspace has expired.'; sampleStatus.textContent = 'Start a new workspace to check sample availability.';
    renderDocuments(); setBusy(true);
  } else if (event.detail.type === 'ready' && !owner && loadingVersion !== generation) { loadDocuments(); loadSampleStatus(); }
});
loadDocuments();
loadSampleStatus();
