// app.js: chat client. Loaded under a strict CSP (no inline script).
"use strict";

// --- Safe markdown rendering ------------------------------------------------
// Model output can carry prompt-injected content from ingested documents, so:
//   * raw HTML in markdown is dropped,
//   * images are never loaded (a remote image URL is a data-exfiltration channel),
//   * links are kept only for http(s) and open in a new tab without a referrer.
const SAFE_LINK = /^https?:\/\//i;
const escapeHtml = (s) => String(s).replace(/[&<>"']/g, (c) => (
  { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

marked.use({
  renderer: {
    html() { return ""; },
    image({ text }) { return escapeHtml(text || ""); },
    link({ href, tokens }) {
      const label = this.parser.parseInline(tokens);
      if (!SAFE_LINK.test(href || "")) return label;
      return `<a href="${escapeHtml(href)}" target="_blank" rel="noopener noreferrer">${label}</a>`;
    },
  },
});

// --- Session ------------------------------------------------------------------
const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
let SESSION_ID = localStorage.getItem("session_id");
if (!UUID_RE.test(SESSION_ID || "")) {
  SESSION_ID = crypto.randomUUID();
  localStorage.setItem("session_id", SESSION_ID);
}

const chat = document.getElementById("chat");
const inputField = document.getElementById("input");
const ragBox = document.getElementById("use-rag");

async function newChat() {
  if (!confirm("Clear this chat and start a new session?")) return;
  try {
    await fetch(`/history/${SESSION_ID}`, { method: "DELETE" });
  } catch (err) {
    console.error("Failed to delete session history:", err);
  }
  SESSION_ID = crypto.randomUUID();
  localStorage.setItem("session_id", SESSION_ID);
  chat.replaceChildren();
}

function updateRagLabel() {
  document.getElementById("rag-label").classList.toggle("active", ragBox.checked);
}

async function loadModel() {
  const label = document.getElementById("model-name");
  try {
    const res = await fetch("/model");
    if (!res.ok) throw new Error("Status " + res.status);
    label.textContent = "model: " + (await res.json()).model;
  } catch (err) {
    label.textContent = "server offline";
  }
}

async function loadHistory() {
  try {
    const res = await fetch(`/history/${SESSION_ID}`);
    if (!res.ok) return;
    for (const msg of await res.json()) addMessage(msg.role, msg.content, false);
  } catch (err) {
    console.error("Failed to load history:", err);
  }
}

function render(div, text) {
  div.innerHTML = marked.parse(text || "");
}

function addMessage(role, text, animate = true) {
  const div = document.createElement("div");
  div.className = `msg ${role}`;
  if (!animate) div.style.animation = "none";
  if (role === "user") div.textContent = text;
  else render(div, text);
  chat.appendChild(div);
  chat.scrollTop = chat.scrollHeight;
  return div;
}

async function send() {
  const question = inputField.value.trim();
  if (!question) return;
  inputField.value = "";
  addMessage("user", question);
  const assistantDiv = addMessage("assistant", "...");

  try {
    const res = await fetch("/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, session_id: SESSION_ID, use_rag: ragBox.checked }),
    });
    if (!res.ok) {
      const detail = (await res.json().catch(() => ({}))).detail || res.status;
      throw new Error(detail);
    }
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let full = "";
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      full += decoder.decode(value, { stream: true });
      render(assistantDiv, full);
      chat.scrollTop = chat.scrollHeight;
    }
  } catch (err) {
    assistantDiv.textContent = "Error: " + err.message;
  }
}

// --- Wiring -------------------------------------------------------------------
document.getElementById("new-chat-btn").addEventListener("click", newChat);
document.getElementById("send-btn").addEventListener("click", send);
document.getElementById("rag-toggle").addEventListener("click", () => {
  ragBox.checked = !ragBox.checked;
  updateRagLabel();
});
document.getElementById("rag-switch").addEventListener("click", (e) => e.stopPropagation());
ragBox.addEventListener("change", updateRagLabel);
inputField.addEventListener("keydown", (e) => {
  if (e.key === "Enter") { e.preventDefault(); send(); }
});

updateRagLabel();
loadModel().then(loadHistory);
