// Conversation data is scoped to the current tab and bound to its workspace owner.
export const CONVERSATION_KEY = 'knowledge-search.conversation.v1';

export function clearConversation() {
  try { sessionStorage.removeItem(CONVERSATION_KEY); return true; } catch { return false; }
}

export function saveConversation(owner, state) {
  try {
    sessionStorage.setItem(CONVERSATION_KEY, JSON.stringify({version: 1, owner, ...state}));
    return true;
  } catch {
    // An older snapshot would otherwise look like the latest conversation.
    clearConversation();
    return false;
  }
}

export function loadConversation(owner) {
  let raw;
  try { raw = sessionStorage.getItem(CONVERSATION_KEY); } catch { return null; }
  if (!raw) return null;
  try {
    const value = JSON.parse(raw);
    if (value.version !== 1 || value.owner !== owner || !Array.isArray(value.turns)) {
      clearConversation(); return null;
    }
    return value;
  } catch { clearConversation(); return null; }
}
