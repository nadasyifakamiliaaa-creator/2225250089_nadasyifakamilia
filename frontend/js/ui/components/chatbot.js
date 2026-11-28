// Chatbot "Asisten RataKu": tombol mengambang + panel percakapan (lembar penuh di HP,
// panel samping di layar lebar). Asisten membimbing dengan model RMT (Input → Elaborasi →
// Output) dan tidak memberi jawaban mentah — aturan dijaga di server (backend/app/tutor_chat.py).
// Percakapan hanya disimpan di tab ini (sessionStorage) dan tidak disimpan di server.
import { CONFIG } from '../../config.js';
import { chatStatus, sendChat } from '../../data/ai.js';
import { getChatContext, onChatContextChange } from '../chat-context.js';
import { h } from '../dom.js';
import { STR } from '../strings.js';

const STORAGE_KEY = 'rataku.chat';
const MAX_SENT_MESSAGES = 12;
const MAX_LENGTH = 600;

function loadMessages() {
  try {
    const saved = JSON.parse(sessionStorage.getItem(STORAGE_KEY) ?? '[]');
    return Array.isArray(saved) ? saved : [];
  } catch {
    return [];
  }
}

function saveMessages(messages) {
  try {
    sessionStorage.setItem(STORAGE_KEY, JSON.stringify(messages));
  } catch {
    // Penyimpanan diblokir: percakapan tetap jalan, hanya tidak bertahan saat muat ulang.
  }
}

/** Pasang chatbot ke halaman. Mengembalikan pengendali untuk menampilkan/menyembunyikan tombol. */
export function mountChatbot(root = document.body) {
  /** @type {Array<{ role: 'user'|'model'|'notice', text: string }>} */
  let messages = loadMessages();
  let busy = false;
  let lastFocus = null;

  // ---- Tombol mengambang
  const fab = h(
    'button',
    {
      type: 'button',
      className: 'chat-fab',
      'aria-label': STR.chat.open,
      'aria-haspopup': 'dialog',
      'aria-expanded': 'false',
    },
    h('span', { className: 'chat-fab-icon', 'aria-hidden': 'true' }, '?'),
    h('span', { className: 'chat-fab-label' }, STR.chat.fab),
  );

  // ---- Panel
  const list = h('ol', { className: 'chat-messages', 'aria-live': 'polite', 'aria-relevant': 'additions' });
  const typing = h(
    'p',
    { className: 'chat-typing', role: 'status' },
    h('span', { className: 'chat-dots', 'aria-hidden': 'true' }, h('span', {}), h('span', {}), h('span', {})),
    STR.chat.typing,
  );
  typing.hidden = true;

  const contextNote = h('p', { className: 'chat-context' }, STR.chat.context);
  const suggestions = h(
    'div',
    { className: 'chat-suggestions' },
    STR.chat.suggestions.map((text) =>
      h('button', { type: 'button', className: 'chat-chip', onClick: () => send(text) }, text),
    ),
  );
  const status = h('p', { className: 'chat-status', role: 'alert' });
  status.hidden = true;

  const input = h('textarea', {
    id: 'chat-input',
    className: 'input chat-input',
    rows: 2,
    maxlength: MAX_LENGTH,
    placeholder: STR.chat.placeholder,
    'aria-label': STR.chat.inputLabel,
  });
  const sendButton = h('button', { type: 'submit', className: 'btn btn-primary chat-send' }, STR.chat.send);
  const form = h(
    'form',
    {
      className: 'chat-form',
      onSubmit: (event) => {
        event.preventDefault();
        send(input.value);
      },
    },
    input,
    sendButton,
  );
  input.addEventListener('keydown', (event) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      send(input.value);
    }
  });

  const clearButton = h('button', { type: 'button', className: 'chat-icon-btn', onClick: clear }, STR.chat.clear);
  const closeButton = h(
    'button',
    { type: 'button', className: 'chat-icon-btn', 'aria-label': STR.chat.close, onClick: close },
    '✕',
  );

  const panel = h(
    'section',
    { className: 'chat-panel', role: 'dialog', 'aria-modal': 'true', 'aria-labelledby': 'chat-title' },
    h(
      'header',
      { className: 'chat-header' },
      h(
        'div',
        { className: 'chat-heading' },
        h('h2', { id: 'chat-title' }, STR.chat.title),
        h('p', {}, STR.chat.subtitle),
      ),
      clearButton,
      closeButton,
    ),
    list,
    typing,
    status,
    h('div', { className: 'chat-footer' }, contextNote, suggestions, form, h('p', { className: 'chat-privacy' }, STR.chat.privacy)),
  );
  panel.hidden = true;

  // ---- Tampilan pesan
  function bubble({ role, text }) {
    const className = role === 'user' ? 'chat-msg is-user' : role === 'notice' ? 'chat-msg is-notice' : 'chat-msg is-bot';
    return h(
      'li',
      { className },
      h('span', { className: 'visually-hidden' }, role === 'user' ? STR.chat.you : STR.chat.title),
      h('p', {}, text),
    );
  }

  function render() {
    list.replaceChildren(bubble({ role: 'model', text: STR.chat.greeting }), ...messages.map(bubble));
    suggestions.hidden = messages.length > 0;
    contextNote.hidden = !getChatContext();
    list.scrollTop = list.scrollHeight;
  }

  function setBusy(value) {
    busy = value;
    typing.hidden = !value;
    sendButton.disabled = value;
    input.disabled = value;
    if (value) list.scrollTop = list.scrollHeight;
  }

  function showStatus(text) {
    status.textContent = text ?? '';
    status.hidden = !text;
  }

  async function checkAvailability() {
    if (CONFIG.remoteServer) {
      // Server online mungkin sedang "tidur"; beri tahu siswa sambil menunggu.
      showStatus(STR.chat.connecting);
      form.hidden = true;
    }
    const state = await chatStatus();
    const messages = { offline: STR.chat.offline, noserver: STR.chat.noServer, nokey: STR.chat.noKey, off: STR.chat.off };
    const message = messages[state] ?? null;
    showStatus(message);
    form.hidden = Boolean(message);
    suggestions.hidden = Boolean(message) || messages.length > 0;
    return !message;
  }

  async function send(raw) {
    const text = raw.trim().slice(0, MAX_LENGTH);
    if (!text || busy) return;
    messages.push({ role: 'user', text });
    input.value = '';
    saveMessages(messages);
    render();
    setBusy(true);
    const conversation = messages
      .filter((message) => message.role !== 'notice')
      .slice(-MAX_SENT_MESSAGES)
      .map(({ role, text: content }) => ({ role, text: content }));
    const result = await sendChat({ messages: conversation, itemId: getChatContext() });
    setBusy(false);
    if (result.reply) {
      messages.push({ role: 'model', text: result.reply });
    } else {
      // Pesan siswa dibatalkan agar bisa dikirim ulang; tampilkan pemberitahuan yang ramah.
      messages.pop();
      input.value = text;
      messages.push({
        role: 'notice',
        text: result.offline ? STR.chat.offline : (result.error ?? STR.chat.failed),
      });
    }
    saveMessages(messages);
    render();
    input.focus();
  }

  function clear() {
    messages = [];
    saveMessages(messages);
    showStatus(null);
    render();
    checkAvailability();
    input.focus();
  }

  async function open() {
    lastFocus = document.activeElement;
    panel.hidden = false;
    fab.hidden = true;
    fab.setAttribute('aria-expanded', 'true');
    document.body.classList.add('chat-open');
    render();
    input.focus();
    await checkAvailability();
  }

  function close() {
    panel.hidden = true;
    fab.hidden = !visible;
    fab.setAttribute('aria-expanded', 'false');
    document.body.classList.remove('chat-open');
    (lastFocus instanceof HTMLElement ? lastFocus : fab).focus();
  }

  fab.addEventListener('click', open);
  panel.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') close();
  });
  onChatContextChange(() => {
    if (!panel.hidden) render();
  });
  window.addEventListener('online', () => !panel.hidden && checkAvailability());
  window.addEventListener('offline', () => !panel.hidden && checkAvailability());

  root.append(fab, panel);

  let visible = true;
  return {
    /** Sembunyikan chatbot (mis. selama kuis, agar tidak dipakai untuk menyontek). */
    setVisible(value) {
      visible = value;
      if (!value && !panel.hidden) close();
      fab.hidden = !value || !panel.hidden;
    },
  };
}
