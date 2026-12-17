// Run with node tests/test_prototype_session.mjs. No provider or server required.
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';

const values = new Map();
globalThis.sessionStorage = {
  getItem: key => values.get(key) ?? null,
  setItem: (key, value) => values.set(key, String(value)),
  removeItem: key => values.delete(key),
};
const events = [];
globalThis.window = {location: {origin: 'http://localhost:8082'}, dispatchEvent: event => events.push(event.detail)};
globalThis.CustomEvent = class { constructor(type, options) { this.type = type; this.detail = options.detail; } };

let calls = [];
let mode = 'ok';
let created = 0;
globalThis.fetch = async (path, options) => {
  calls.push({path, options});
  if (mode === 'offline') throw new TypeError('offline');
  if (path === '/sessions') {
    created++;
    return Response.json({token: `token-${created}`, user_id: `owner-${created}`, expires_at: Date.now() / 1000 + 600});
  }
  if (mode === 'expired') return Response.json({detail: 'expired'}, {status: 401});
  if (path === '/sessions/current') return Response.json({user_id: 'owner-1', expires_at: Date.now() / 1000 + 600});
  return Response.json({ok: true});
};
const storeSource = await readFile(new URL('../prototype-2/conversation-store.js', import.meta.url), 'utf8');
const storeUrl = `data:text/javascript;base64,${Buffer.from(storeSource).toString('base64')}`;
const source = (await readFile(new URL('../prototype-2/api-client.js', import.meta.url), 'utf8')).replace('./conversation-store.js', storeUrl);
let version = 0;
const fresh = () => import(`data:text/javascript;base64,${Buffer.from(source + `\n// ${version++}`).toString('base64')}`);

let client = await fresh();
const [first, same] = await Promise.all([client.getSession(), client.getSession()]);
assert.equal(first.token, same.token);
assert.equal(created, 1, 'concurrent initialization creates one session');
await client.apiRequest('/documents/list/owner-1');
assert.equal(calls.at(-1).options.headers.get('Authorization'), 'Bearer token-1');
await assert.rejects(client.apiRequest('/\\outside.example/path'), TypeError);

client = await fresh();
await client.getSession();
assert.equal(created, 1, 'reload validates rather than replacing the session');
assert.equal(calls.at(-1).path, '/sessions/current');

client = await fresh();
mode = 'offline';
await assert.rejects(client.getSession(), error => error.status === 0);
assert.ok(values.get('knowledge-search.session.v1'), 'offline failure retains the session');
mode = 'ok';
await client.getSession();
assert.equal(created, 1);

mode = 'expired';
values.set('knowledge-search.conversation.v1', 'private conversation');
await assert.rejects(client.apiRequest('/documents/list/owner-1'), error => error.status === 401);
assert.equal(values.has('knowledge-search.session.v1'), false);
assert.equal(values.has('knowledge-search.conversation.v1'), false, 'expiry clears conversation even outside Ask & Explore');
assert.equal(events.at(-1).type, 'expired');
client = await fresh();
await assert.rejects(client.getSession(), error => error.status === 401);
assert.equal(created, 1, 'expiry does not silently create a workspace');
mode = 'ok';
await client.startNewSession();
assert.equal(created, 2, 'explicit restart creates a workspace');
console.log('Prototype session lifecycle checks passed.');
process.exit(0);
