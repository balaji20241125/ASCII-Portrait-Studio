/**
 * Helpers for public share links, clipboard copying, and local creator deletion tokens.
 * Note: Storing delete tokens in localStorage only remembers tokens on the creator's
 * own browser; server verification uses SHA-256 constant-time hash comparison.
 */

const TOKEN_STORAGE_KEY = 'ascii_studio_delete_tokens';

/**
 * Extract shareId from a pathname matching /share/{shareId}, or return null.
 */
export function parseShareIdFromPath(pathname = window.location.pathname) {
  const match = pathname.match(/^\/share\/([^/]+)\/?$/);
  if (!match) return null;
  try {
    return decodeURIComponent(match[1]);
  } catch {
    return match[1];
  }
}

/**
 * Build the absolute public share URL for the current origin.
 */
export function buildShareUrl(shareId) {
  return `${window.location.origin}/share/${encodeURIComponent(shareId)}`;
}

/**
 * Copy text to clipboard using the modern Clipboard API with textarea fallback.
 */
export async function copyToClipboard(text) {
  if (navigator.clipboard && window.isSecureContext) {
    await navigator.clipboard.writeText(text);
    return;
  }
  const textarea = document.createElement('textarea');
  textarea.value = text;
  textarea.setAttribute('readonly', '');
  textarea.style.position = 'fixed';
  textarea.style.left = '-9999px';
  document.body.appendChild(textarea);
  textarea.select();
  const ok = document.execCommand('copy');
  document.body.removeChild(textarea);
  if (!ok) {
    throw new Error('Clipboard copy is not supported in this browser.');
  }
}

function readTokenMap() {
  try {
    const raw = window.localStorage.getItem(TOKEN_STORAGE_KEY);
    const parsed = raw ? JSON.parse(raw) : {};
    return parsed && typeof parsed === 'object' ? parsed : {};
  } catch {
    return {};
  }
}

export function saveDeleteToken(shareId, token) {
  if (!shareId || !token) return;
  try {
    const map = readTokenMap();
    map[shareId] = token;
    window.localStorage.setItem(TOKEN_STORAGE_KEY, JSON.stringify(map));
  } catch {
    // Ignore storage quota/privacy mode failures; user also sees token in modal.
  }
}

export function getSavedDeleteToken(shareId) {
  if (!shareId) return '';
  const map = readTokenMap();
  return typeof map[shareId] === 'string' ? map[shareId] : '';
}

export function removeSavedDeleteToken(shareId) {
  if (!shareId) return;
  try {
    const map = readTokenMap();
    if (shareId in map) {
      delete map[shareId];
      window.localStorage.setItem(TOKEN_STORAGE_KEY, JSON.stringify(map));
    }
  } catch {
    // Ignore storage errors cleanly.
  }
}
