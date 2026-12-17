import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';

const entries = new Map();
let failWrite = false;
globalThis.sessionStorage = {
  getItem: key => entries.get(key) ?? null,
  setItem: (key, value) => { if (failWrite) throw new Error('quota'); entries.set(key, value); },
  removeItem: key => entries.delete(key),
};
const source = await readFile(new URL('../prototype-2/conversation-store.js', import.meta.url), 'utf8');
const store = await import(`data:text/javascript;base64,${Buffer.from(source).toString('base64')}`);
const state = {turns: [{question: 'What?', state: 'answered', sources: [{passage: 'Evidence'}]}], draft: 'draft'};
assert.equal(store.saveConversation('owner-a', state), true);
assert.deepEqual(store.loadConversation('owner-a').turns, state.turns);
assert.equal(store.loadConversation('owner-b'), null);
assert.equal(entries.has(store.CONVERSATION_KEY), false, 'other workspace data is cleared');
assert.equal(store.saveConversation('owner-a', state), true);
failWrite = true;
assert.equal(store.saveConversation('owner-a', state), false);
assert.equal(entries.has(store.CONVERSATION_KEY), false, 'failed writes clear stale snapshots');
entries.set(store.CONVERSATION_KEY, '{invalid');
assert.equal(store.loadConversation('owner-a'), null);
assert.equal(entries.has(store.CONVERSATION_KEY), false);
console.log('Conversation storage checks passed.');
