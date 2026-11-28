// Konteks chatbot: soal yang sedang terbuka di layar (dipasang oleh lesson.js, dihapus saat
// pindah halaman). Dengan konteks ini Asisten tahu soal yang dibahas, dan server bisa
// mencegah jawaban akhirnya disebut sebelum siswa mencoba sendiri.

let currentItemId = null;
const listeners = new Set();

export function setChatContext(itemId) {
  currentItemId = itemId ?? null;
  listeners.forEach((listener) => listener(currentItemId));
}

export function getChatContext() {
  return currentItemId;
}

export function onChatContextChange(listener) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}
