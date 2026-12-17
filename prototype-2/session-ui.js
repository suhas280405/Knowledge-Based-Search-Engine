import {getSession, startNewSession} from './api-client.js';

const badge = document.querySelector('.preview-badge');
const notice = document.querySelector('#session-notice');
const message = notice.querySelector('p');
const action = notice.querySelector('button');
let mode = 'retry';

function pending() {
  badge.textContent = 'Connecting workspace…';
  action.disabled = true;
}

function displayError(error) {
  if (error.status === 401 && mode === 'new') return; // The session event supplied the expired state.
  badge.textContent = 'Workspace unavailable';
  message.textContent = error.status === 429 ? 'Workspace capacity is limited right now. Please try again shortly.' : error.status === 403 ? 'Access to this workspace was denied. Check your session and try again.' : 'Unable to connect to your workspace. Check your connection and try again.';
  mode = 'retry';
  action.textContent = 'Try again';
  action.disabled = false;
  notice.hidden = false;
}

window.addEventListener('workspace-session', event => {
  if (event.detail.type === 'ready') {
    badge.textContent = 'Temporary workspace';
    badge.title = `Available until ${new Date(event.detail.expiresAt * 1000).toLocaleString()}`;
    notice.hidden = true;
  } else if (event.detail.type === 'expired') {
    badge.textContent = 'Workspace expired';
    badge.removeAttribute('title');
    message.textContent = 'This temporary workspace has expired. Start a new workspace to continue. Previous uploads will no longer be available.';
    mode = 'new';
    action.textContent = 'Start new workspace';
    action.disabled = false;
    notice.hidden = false;
  }
});

action.addEventListener('click', async () => {
  pending();
  try { await (mode === 'new' ? startNewSession() : getSession()); }
  catch (error) { displayError(error); }
});

pending();
getSession().catch(displayError);
