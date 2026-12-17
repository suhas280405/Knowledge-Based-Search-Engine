// Same-origin API access for the temporary workspace.
import {clearConversation} from './conversation-store.js';
const SESSION_KEY = 'knowledge-search.session.v1';
const EXPIRED_KEY = 'knowledge-search.session-expired.v1';
let current = null;
let initialization = null;
let expiryTimer = null;

export class ApiError extends Error {
  constructor(message, {status = 0, retryAfter = null, providerError = null} = {}) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.retryAfter = retryAfter;
    this.providerError = providerError;
  }
}

function announce(type, detail = {}) {
  window.dispatchEvent(new CustomEvent('workspace-session', {detail: {type, ...detail}}));
}

function clearExpiryTimer() {
  if (expiryTimer !== null) clearTimeout(expiryTimer);
  expiryTimer = null;
}

function expireSession() {
  clearExpiryTimer();
  current = null;
  clearConversation();
  sessionStorage.removeItem(SESSION_KEY);
  sessionStorage.setItem(EXPIRED_KEY, '1');
  announce('expired');
}

function scheduleExpiry(expiresAt) {
  clearExpiryTimer();
  const delay = expiresAt * 1000 - Date.now();
  if (delay <= 0) { expireSession(); return; }
  // Long sessions exceed the maximum setTimeout delay in some browsers.
  expiryTimer = setTimeout(() => scheduleExpiry(expiresAt), Math.min(delay, 2147483647));
}

async function request(path, {method = 'GET', body, token, signal} = {}) {
  if (!path.startsWith('/') || path.startsWith('//') || new URL(path, window.location.origin).origin !== window.location.origin) throw new TypeError('Expected a same-origin API path');
  const headers = new Headers({Accept: 'application/json'});
  if (token) headers.set('Authorization', `Bearer ${token}`);
  if (body != null && !(body instanceof FormData)) headers.set('Content-Type', 'application/json');
  let response;
  try {
    response = await fetch(path, {method, headers, body: body == null || body instanceof FormData ? body : JSON.stringify(body), signal, cache: 'no-store', redirect: 'error'});
  } catch (error) {
    if (error.name === 'AbortError') throw error;
    throw new ApiError('Unable to reach the workspace. Check your connection and try again.');
  }
  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    const message = typeof payload?.detail === 'string' ? payload.detail : 'The request could not be completed. Please try again.';
    throw new ApiError(message, {status: response.status, retryAfter: response.headers.get('Retry-After'), providerError: response.headers.get('X-Provider-Error')});
  }
  if (payload === null) throw new ApiError('The server returned an unexpected response.');
  return payload;
}

function validateSession(value) {
  if (!value || typeof value.token !== 'string' || !value.token || typeof value.user_id !== 'string' || !value.user_id || !Number.isFinite(value.expires_at)) {
    throw new ApiError('The server returned an invalid workspace session.');
  }
  return value;
}

async function loadSession() {
  if (sessionStorage.getItem(EXPIRED_KEY)) { announce('expired'); throw new ApiError('Workspace expired.', {status: 401}); }
  let saved;
  const raw = sessionStorage.getItem(SESSION_KEY);
  if (raw) {
    try { saved = validateSession(JSON.parse(raw)); }
    catch { expireSession(); throw new ApiError('Workspace session is unavailable.', {status: 401}); }
    try {
      const verified = await request('/sessions/current', {token: saved.token});
      if (verified.user_id !== saved.user_id || !Number.isFinite(verified.expires_at)) {
        expireSession();
        throw new ApiError('Workspace session is unavailable.', {status: 401});
      }
      saved.expires_at = verified.expires_at;
    } catch (error) {
      if (error.status === 401) expireSession();
      throw error;
    }
  } else {
    saved = validateSession(await request('/sessions', {method: 'POST'}));
  }
  sessionStorage.setItem(SESSION_KEY, JSON.stringify(saved));
  current = saved;
  scheduleExpiry(saved.expires_at);
  if (!current) throw new ApiError('Workspace expired.', {status: 401});
  announce('ready', {expiresAt: saved.expires_at});
  return saved;
}

export function getSession() {
  if (current) return Promise.resolve(current);
  if (!initialization) initialization = loadSession().finally(() => { initialization = null; });
  return initialization;
}

export async function apiRequest(path, options = {}) {
  const session = await getSession();
  try { return await request(path, {...options, token: session.token}); }
  catch (error) {
    if (error.status === 401 && current?.token === session.token) expireSession();
    throw error;
  }
}

export async function startNewSession() {
  clearExpiryTimer();
  current = null;
  clearConversation();
  sessionStorage.removeItem(SESSION_KEY);
  sessionStorage.removeItem(EXPIRED_KEY);
  return getSession();
}
