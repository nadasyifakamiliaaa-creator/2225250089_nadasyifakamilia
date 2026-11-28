// Petunjuk AI untuk siswa (Gemini, lewat server — API key tidak pernah ada di perangkat siswa).
// Tersedia hanya bila: siswa mengisi kode kelas & kode siswa, sedang online, dan server
// mengaktifkan fitur ini. Di GitHub Pages (tanpa server) tombolnya otomatis tidak muncul.
import { CONFIG } from '../config.js';
import { getIdentity } from './store.js';

const STATUS_TIMEOUT_MS = 2500;
// Server online paket gratis bisa butuh ±1 menit untuk bangun dari "tidur".
const REMOTE_WAKE_TIMEOUT_MS = 75000;
let statusPromise = null;

function isJson(response) {
  return (response.headers.get('content-type') ?? '').includes('application/json');
}

/** @returns {Promise<boolean>} */
export function studentAiAvailable() {
  const { classCode, studentCode } = getIdentity();
  if (!classCode || !studentCode || !navigator.onLine) return Promise.resolve(false);
  statusPromise ??= (async () => {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), STATUS_TIMEOUT_MS);
    try {
      const response = await fetch(`${CONFIG.apiBase}/api/ai/status`, { signal: controller.signal });
      if (!response.ok || !isJson(response)) return false;
      return Boolean((await response.json()).student);
    } catch {
      return false;
    } finally {
      clearTimeout(timer);
    }
  })();
  return statusPromise;
}

/**
 * Minta satu petunjuk AI untuk langkah yang belum tepat.
 * @param {{ itemId: string, step: string, answer: string, errorCode: string|null, hint: string }} payload
 * @returns {Promise<{ hint: string } | { error: string }>}
 */
export async function askHint(payload) {
  const { classCode, studentCode } = getIdentity();
  try {
    const response = await fetch(`${CONFIG.apiBase}/api/ai/hint`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ classCode, studentCode, ...payload }),
    });
    const data = isJson(response) ? await response.json() : {};
    if (response.ok && data.hint) return { hint: data.hint };
    return { error: typeof data.detail === 'string' ? data.detail : null };
  } catch {
    return { error: null };
  }
}

// ---------------------------------------------------------------- Chatbot "Asisten RataKu"

let chatStatusPromise = null;

/**
 * Status chatbot. Tidak butuh kode kelas; butuh server RataKu (bukan GitHub Pages) & internet.
 * @returns {Promise<'ok'|'offline'|'noserver'|'nokey'|'off'>}
 *   nokey = API key Gemini belum diisi di server; off = dimatikan (STUDENT_AI=off).
 */
export async function chatStatus() {
  if (!navigator.onLine) return 'offline';
  chatStatusPromise ??= (async () => {
    const controller = new AbortController();
    const timer = setTimeout(
      () => controller.abort(),
      CONFIG.remoteServer ? REMOTE_WAKE_TIMEOUT_MS : STATUS_TIMEOUT_MS,
    );
    try {
      const response = await fetch(`${CONFIG.apiBase}/api/ai/status`, { signal: controller.signal });
      if (!response.ok || !isJson(response)) return 'noserver';
      const data = await response.json();
      if (data.chat) return 'ok';
      return data.reason === 'nokey' || data.reason === 'off' ? data.reason : 'noserver';
    } catch {
      return 'noserver';
    } finally {
      clearTimeout(timer);
    }
  })();
  const status = await chatStatusPromise;
  if (status !== 'ok') chatStatusPromise = null; // coba lagi lain kali
  return status;
}

/**
 * Kirim percakapan ke Asisten.
 * @param {{ messages: Array<{ role: 'user'|'model', text: string }>, itemId: string|null }} payload
 * @returns {Promise<{ reply: string } | { error: string|null, offline?: boolean }>}
 */
export async function sendChat({ messages, itemId }) {
  if (!navigator.onLine) return { error: null, offline: true };
  try {
    const response = await fetch(`${CONFIG.apiBase}/api/ai/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ messages, itemId }),
    });
    const data = isJson(response) ? await response.json() : {};
    if (response.ok && data.reply) return { reply: data.reply };
    return { error: typeof data.detail === 'string' ? data.detail : null };
  } catch {
    return { error: null, offline: true };
  }
}
