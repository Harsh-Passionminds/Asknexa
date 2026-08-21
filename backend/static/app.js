/**
 * AskNexa bundled static UI — works offline without npm build
 */
const API = '/api';
let token = localStorage.getItem('asknexa_token');
let user = JSON.parse(localStorage.getItem('asknexa_user') || 'null');
let activeSession = null;
let ttsConfig = null;
let ttsAudioUrl = null;
let ttsGenerating = false;
let loggingOut = false;
let chatIndexedDocs = [];
let presentationConfig = null;
let presentationSlides = [];
let presentationTemplateId = null;
let presentationTemplateName = null;
let presentationTemplateBlob = null;
let presentationEditingId = null;
let presentationGenerating = false;
let presentationDownloadUrl = null;
let chatOperationId = null;
let chatGenerationActive = false;
const chatMessagesById = new Map();

const DEFAULT_PRESENTATION_LIMITS = {
  max_slides: 30,
  max_title_chars: 200,
  max_body_chars: 4000,
  max_narrator_chars: 3000,
};

const PROGRESS_POLL_MS = 500;
const PROGRESS_MAX_POLLS = 7200; // 60 minutes at 500ms
const PROGRESS_RECOVERY_POLLS = 120; // extra 60 seconds after main window
const TRANSIENT_STEP_PREFIXES = ['Reading section ', 'Reading:'];

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function isTransientProgressStep(step) {
  return TRANSIENT_STEP_PREFIXES.some((prefix) => String(step || '').startsWith(prefix));
}

const PRESENTATION_PROJECT_FORMAT = 'asknexa-presentation-project';
const PRESENTATION_PROJECT_VERSION = 1;
const PRESENTATION_TEMPLATE_EMBED_MAX_BYTES = 8 * 1024 * 1024;
const PRESENTATION_BLOCK_RE = /```asknexa-presentation\s*\n([\s\S]*?)\n```/i;
const LOOSE_JSON_SLIDES_RE = /\{[\s\S]*"slides"[\s\S]*\}/;

const isAdmin = () => user?.role === 'admin';

function byId(id) {
  return document.getElementById(id);
}

const PASSWORD_RULES = [
  { label: 'At least 8 characters', test: (password) => password.length >= 8 },
  { label: 'One uppercase letter (A-Z)', test: (password) => /[A-Z]/.test(password) },
  { label: 'One lowercase letter (a-z)', test: (password) => /[a-z]/.test(password) },
  { label: 'One number (0-9)', test: (password) => /[0-9]/.test(password) },
  { label: 'One special character (e.g. !@#$%^&*)', test: (password) => /[^A-Za-z0-9]/.test(password) },
];

function validatePasswordStrength(password) {
  const failures = PASSWORD_RULES.filter((rule) => !rule.test(password)).map((rule) => rule.label);
  return { ok: failures.length === 0, failures };
}

function passwordStrengthMessage(failures) {
  if (!failures.length) return 'Password does not meet requirements';
  return `Password does not meet requirements: ${failures.join('; ')}`;
}

function validateNewPassword(newPassword, confirmPassword) {
  if (confirmPassword !== undefined && newPassword !== confirmPassword) {
    return { ok: false, message: 'New passwords do not match' };
  }
  const strength = validatePasswordStrength(newPassword);
  if (!strength.ok) {
    return { ok: false, message: passwordStrengthMessage(strength.failures) };
  }
  return { ok: true };
}

function renderPasswordRequirements(...containerIds) {
  const markup = PASSWORD_RULES.map((rule) => `<li>${rule.label}</li>`).join('');
  containerIds.forEach((id) => {
    const node = byId(id);
    if (node) node.innerHTML = markup;
  });
}

function formatError(detail) {
  if (!detail) return 'Request failed';
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((item) => (typeof item === 'string' ? item : item?.msg || formatError(item)))
      .join('; ');
  }
  return String(detail);
}

async function api(path, opts = {}) {
  const headers = { ...(token ? { Authorization: `Bearer ${token}` } : {}), ...opts.headers };
  if (!(opts.body instanceof FormData)) headers['Content-Type'] = 'application/json';
  const res = await fetch(`${API}${path}`, { ...opts, headers, cache: 'no-store' });
  if (res.status === 401) {
    const err = await res.json().catch(() => ({}));
    const serverMsg = formatError(err.detail);
    if (token && !loggingOut) {
      logout();
      throw new Error('Session expired');
    }
    throw new Error(serverMsg || 'Incorrect password');
  }
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(formatError(err.detail));
  }
  return res.status === 204 ? null : res.json();
}

function userErrorMessage(error, fallback) {
  const message = error?.message || '';
  const defaultFallback = fallback || 'Something went wrong';
  if (isAdmin()) return message || defaultFallback;
  const safeMessages = [
    'Incorrect password',
    'Current password is incorrect',
    'Password changed successfully',
    'New passwords do not match',
    'Password does not meet requirements',
    'Session expired',
    'Select at least one document',
    'Response generation stopped.',
  ];
  if (
    message &&
    (safeMessages.some((safe) => message.toLowerCase().includes(safe.toLowerCase())) ||
      message.startsWith('Password does not meet requirements'))
  ) {
    return message;
  }
  return defaultFallback;
}

function setChatOptionsLocked(locked) {
  ['use-rag', 'include-suggested', 'show-sources'].forEach((id) => {
    const el = byId(id);
    if (el) el.disabled = locked;
  });
  ['chat-doc-select-all', 'chat-doc-clear'].forEach((id) => {
    const el = byId(id);
    if (el) {
      el.disabled = locked;
      el.setAttribute('aria-disabled', locked ? 'true' : 'false');
    }
  });
  document.querySelectorAll('.chat-doc-checkbox').forEach((cb) => {
    cb.disabled = locked;
  });
  const picker = byId('chat-doc-picker');
  if (picker) picker.classList.toggle('chat-options-locked', locked);
  const options = byId('chat-options');
  if (options) options.classList.toggle('chat-options-locked', locked);
}

function setChatGenerating(generating) {
  chatGenerationActive = generating;
  const sendBtn = byId('send-btn');
  const stopBtn = byId('stop-btn');
  if (generating) {
    sendBtn?.classList.add('hidden');
    stopBtn?.classList.remove('hidden');
  } else {
    sendBtn?.classList.remove('hidden');
    stopBtn?.classList.add('hidden');
  }
  const input = byId('chat-input');
  if (input) input.disabled = generating;
  setChatOptionsLocked(generating);
}

async function syncChatAfterStop() {
  try {
    const sessions = await api('/chat/sessions');
    if (sessions.length) {
      if (!activeSession) activeSession = sessions[0].id;
      await loadSessions();
      await loadMessages();
    } else {
      activeSession = null;
      await loadSessions();
      await loadMessages();
    }
  } catch (_) {
  }
}

async function stopChat() {
  if (!chatGenerationActive) return;
  chatGenerationActive = false;
  const opId = chatOperationId;
  setChatGenerating(false);
  removeThinkingBubble();
  if (opId) {
    try {
      await api(`/progress/${opId}/cancel`, { method: 'POST' });
    } catch (_) {
    }
  }
  await syncChatAfterStop();
  showProgress('chat-progress', 0, '');
  setMsg('chat-error', '');
}

function showProgress(id, pct, msg, keepVisible = false) {
  const root = byId(id);
  if (!root) return;
  const bar = root.querySelector('.progress-bar');
  const label = root.querySelector('.progress-msg');
  root.classList.remove('hidden');
  if (bar) bar.style.width = `${pct}%`;
  if (label) label.textContent = msg || '';
  if (pct >= 100 && !keepVisible) {
    setTimeout(() => root.classList.add('hidden'), 2000);
  }
}

function setMsg(id, text) {
  const node = byId(id);
  if (node) node.textContent = text || '';
}

function showPanel(name) {
  document.querySelectorAll('.nav button').forEach((btn) => {
    btn.classList.toggle('active', btn.dataset.panel === name);
  });
  const settingsBtn = byId('settings-btn');
  if (settingsBtn) settingsBtn.classList.toggle('active', name === 'settings');
  document.querySelectorAll('.panel').forEach((panel) => panel.classList.remove('active'));
  const panel = byId(`panel-${name}`);
  if (panel) panel.classList.add('active');
  if (name === 'chat') {
    loadMessages();
    loadChatDocuments();
  }
  if (name === 'documents') loadDocuments();
  if (name === 'tts') loadTtsPanel();
  if (name === 'presentations') loadPresentationPanel();
  if (name === 'settings') loadSettings();
}

function clearDocumentsUI() {
  const list = byId('doc-list');
  if (list) list.innerHTML = '<div class="empty">No documents uploaded</div>';
  setMsg('doc-error', '');
  setMsg('doc-success', '');
  const progress = byId('doc-progress');
  if (progress) progress.classList.add('hidden');
}

function logout() {
  if (loggingOut) return;
  loggingOut = true;
  try {
    token = null;
    user = null;
    activeSession = null;
    localStorage.removeItem('asknexa_token');
    localStorage.removeItem('asknexa_user');
    byId('app')?.classList.add('hidden');
    byId('pwd-screen')?.classList.add('hidden');
    byId('login-screen')?.classList.remove('hidden');
    byId('settings-btn')?.classList.remove('active');
    const chatMessages = byId('chat-messages');
    if (chatMessages) chatMessages.innerHTML = '';
    const sessionList = byId('session-list');
    if (sessionList) sessionList.innerHTML = '';
    clearDocumentsUI();
    clearTtsUI();
    clearPresentationUI();
    chatMessagesById.clear();
  } finally {
    loggingOut = false;
  }
}

async function initApp() {
  activeSession = null;
  clearDocumentsUI();
  byId('login-screen')?.classList.add('hidden');
  byId('pwd-screen')?.classList.add('hidden');
  byId('app')?.classList.remove('hidden');

  const usernameEl = byId('username-display');
  if (usernameEl && user) usernameEl.textContent = user.username;

  const settingsUsername = byId('settings-username');
  if (settingsUsername && user) settingsUsername.textContent = user.username;

  const chatMessages = byId('chat-messages');
  if (chatMessages) {
    chatMessages.innerHTML =
      '<div class="empty"><h3>Welcome to AskNexa</h3><p>Start a new chat below.</p><p class="empty-hint">Tip: ask for a slide deck from your documents, then use <strong>Export deck</strong> on the reply to open it in Presentations.</p></div>';
  }

  try {
    await ensurePresentationLimits();
    await loadSessions();
  } catch (e) {
    const list = byId('session-list');
    if (list) list.innerHTML = '<div class="empty">Could not load sessions</div>';
    setMsg('chat-error', userErrorMessage(e, 'Could not load chat sessions'));
  }

  showPanel('chat');
}

async function loadSessions() {
  const sessions = await api('/chat/sessions');
  const list = byId('session-list');
  if (!list) return;

  if (!sessions.length) {
    list.innerHTML = '<div class="empty">No sessions yet</div>';
    return;
  }

  list.innerHTML = sessions.map((s) =>
    `<div class="session-item ${s.id === activeSession ? 'active' : ''}" data-id="${s.id}">
      <span class="session-item-title" title="${esc(s.title)}">${esc(s.title)}</span>
      <button type="button" class="session-delete-btn" data-session-delete="${s.id}" title="Delete chat" aria-label="Delete chat">×</button>
    </div>`
  ).join('');

  list.querySelectorAll('.session-item[data-id]').forEach((item) => {
    item.addEventListener('click', (event) => {
      if (event.target.closest('.session-delete-btn')) return;
      activeSession = Number(item.dataset.id);
      loadMessages();
      loadSessions();
      showPanel('chat');
    });
  });

  list.querySelectorAll('[data-session-delete]').forEach((btn) => {
    btn.addEventListener('click', (event) => {
      deleteChatSession(Number(btn.dataset.sessionDelete), event);
    });
  });
}

async function deleteChatSession(sessionId, event) {
  event?.stopPropagation();
  event?.preventDefault();
  if (!window.confirm('Delete this chat from your history?')) return;

  setMsg('chat-error', '');
  try {
    await api(`/chat/sessions/${sessionId}`, { method: 'DELETE' });

    if (activeSession === sessionId) {
      activeSession = null;
      chatMessagesById.clear();
      await loadMessages();
    }

    const sessions = await api('/chat/sessions');
    if (!sessions.length) {
      await loadSessions();
      return;
    }

    if (!activeSession) {
      activeSession = sessions[0].id;
      await loadMessages();
    }

    await loadSessions();
  } catch (e) {
    setMsg('chat-error', userErrorMessage(e, 'Could not delete chat'));
  }
}

async function loadChatDocuments() {
  const list = byId('chat-doc-list');
  if (!list || !user) return;
  try {
    const docs = (await api('/documents/')).filter(
      (d) => d.uploaded_by === user.id && d.status === 'indexed' && d.chunk_count > 0,
    );
    chatIndexedDocs = docs;
    if (!docs.length) {
      list.innerHTML = '<div class="empty">No indexed documents — upload in Documents tab</div>';
      toggleChatDocPicker();
      return;
    }
    list.innerHTML = docs
      .map(
        (d) =>
          `<label class="chat-doc-item">
            <input type="checkbox" class="chat-doc-checkbox" data-id="${d.id}" checked />
            <span title="${esc(d.original_name)}">${esc(d.original_name)}</span>
          </label>`,
      )
      .join('');
  } catch {
    list.innerHTML = '<div class="empty">Could not load documents</div>';
  }
  toggleChatDocPicker();
}

function toggleChatDocPicker() {
  const useRag = byId('use-rag')?.checked ?? true;
  const picker = byId('chat-doc-picker');
  if (picker) picker.classList.toggle('hidden', !useRag);
}

function setAllChatDocSelection(checked) {
  document.querySelectorAll('.chat-doc-checkbox').forEach((cb) => {
    cb.checked = checked;
  });
}

function getSelectedDocumentIds() {
  const checkboxes = document.querySelectorAll('.chat-doc-checkbox');
  if (!checkboxes.length) return null;
  const selected = [...checkboxes].filter((cb) => cb.checked).map((cb) => Number(cb.dataset.id));
  if (!selected.length) return [];
  if (selected.length === checkboxes.length) return null;
  return selected;
}

async function ensurePresentationLimits() {
  if (presentationConfig) return presentationConfig;
  try {
    presentationConfig = await api('/presentations/config');
  } catch {
    presentationConfig = null;
  }
  return presentationConfig;
}

function getPresentationLimits() {
  if (!presentationConfig) return { ...DEFAULT_PRESENTATION_LIMITS };
  return {
    max_slides: presentationConfig.max_slides,
    max_title_chars: presentationConfig.max_title_chars,
    max_body_chars: presentationConfig.max_body_chars,
    max_narrator_chars: presentationConfig.max_narrator_chars,
  };
}

function contentLooksLikePresentationJson(text) {
  const stripped = (text || '').trim();
  if (!stripped) return false;
  if (PRESENTATION_BLOCK_RE.test(stripped)) return true;
  if (/```(?:json|asknexa-presentation)?\s*\n[\s\S]*?\n```/i.test(stripped)) return true;
  if (stripped.startsWith('{') && stripped.includes('"slides"')) return true;
  return LOOSE_JSON_SLIDES_RE.test(stripped);
}

function stripPresentationExportBlock(content) {
  let cleaned = (content || '')
    .replace(PRESENTATION_BLOCK_RE, '')
    .replace(/```(?:json|asknexa-presentation)?\s*\n[\s\S]*?\n```/gi, '')
    .trim();
  const loose = cleaned.match(LOOSE_JSON_SLIDES_RE);
  if (loose) cleaned = cleaned.replace(loose[0], '').trim();
  return cleaned;
}

function extractPresentationData(content) {
  if (!content) return null;

  const fenced = content.match(PRESENTATION_BLOCK_RE);
  if (fenced) {
    try {
      const data = JSON.parse(fenced[1].trim());
      if (data && typeof data === 'object') return data;
    } catch {
      /* continue */
    }
  }

  const fences = [...content.matchAll(/```(?:json|asknexa-presentation)?\s*\n([\s\S]*?)\n```/gi)];
  for (const match of fences) {
    try {
      const data = JSON.parse(match[1].trim());
      if (data && typeof data === 'object' && Array.isArray(data.slides)) return data;
    } catch {
      /* continue */
    }
  }

  const stripped = content.trim();
  if (stripped.startsWith('{')) {
    try {
      const data = JSON.parse(stripped);
      if (data && typeof data === 'object' && Array.isArray(data.slides)) return data;
    } catch {
      /* continue */
    }
  }

  const loose = content.match(LOOSE_JSON_SLIDES_RE);
  if (loose) {
    try {
      const data = JSON.parse(loose[0]);
      if (data && typeof data === 'object' && Array.isArray(data.slides)) return data;
    } catch {
      /* continue */
    }
  }

  return null;
}

function parsePresentationFromData(data, limits = getPresentationLimits()) {
  if (!data || typeof data !== 'object') return null;

  const slidesRaw = data.slides;
  if (!Array.isArray(slidesRaw) || !slidesRaw.length) return null;
  if (slidesRaw.length > limits.max_slides) return null;

  const slides = [];
  for (const slide of slidesRaw) {
    if (!slide || typeof slide !== 'object') return null;
    const title = String(slide.title || '').trim();
    const body = String(slide.body || '').replace(/\r\n/g, '\n').replace(/\r/g, '\n').trim();
    const narratorText = String(slide.narrator_text || '').trim();
    if (!title && !body) return null;
    if (title.length > limits.max_title_chars) return null;
    if (body.length > limits.max_body_chars) return null;
    if (narratorText.length > limits.max_narrator_chars) return null;
    slides.push({ title, body, narrator_text: narratorText });
  }

  const projectName = String(data.project_name || 'Chat export').trim() || 'Chat export';
  const outputFilename = sanitizeClientOutputFilename(
    data.output_filename || projectName,
    'presentation.pptx',
  );
  return { project_name: projectName, output_filename: outputFilename, slides };
}

function parsePresentationFromChat(content, limits = getPresentationLimits()) {
  const data = extractPresentationData(content);
  if (!data) return null;
  return parsePresentationFromData(data, limits);
}

function presentationDraftToDisplayText(draft) {
  const lines = [
    `## ${draft.project_name}`,
    '',
    `**Output file:** \`${draft.output_filename}\``,
    '',
  ];
  draft.slides.forEach((slide, index) => {
    const slideNum = index + 1;
    lines.push(`### Slide ${slideNum}`, '');
    lines.push(`**Title:** ${slide.title || `Slide ${slideNum}`}`);
    if (slide.body) {
      lines.push('', '**Slide main text:**', slide.body);
    }
    if (slide.narrator_text) {
      lines.push('', '**Narration text:**', slide.narrator_text);
    }
    lines.push('');
  });
  return lines.join('\n').trim();
}

function getMessageDisplayContent(message) {
  if (!message || message.role !== 'assistant') return message?.content || '';

  if (message.presentation_export) {
    const stripped = stripPresentationExportBlock(message.content || '');
    if (!stripped || contentLooksLikePresentationJson(message.content)) {
      const draft = parsePresentationExportObject(message.presentation_export);
      if (draft) return presentationDraftToDisplayText(draft);
    }
    return stripped;
  }

  if (contentLooksLikePresentationJson(message.content)) {
    const draft = parsePresentationFromChat(message.content);
    if (draft) return presentationDraftToDisplayText(draft);
    return stripPresentationExportBlock(message.content);
  }

  return message.content || '';
}

function formatChatDisplayHtml(text) {
  let html = esc(text || '');
  html = html.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
  html = html.replace(/`([^`]+)`/g, '<code class="msg-inline-code">$1</code>');
  return html;
}

function parsePresentationExportObject(data, limits = getPresentationLimits()) {
  if (!data || typeof data !== 'object') return null;
  return parsePresentationFromData(data, limits);
}

function isPresentationExportable(content) {
  return !!parsePresentationFromChat(content);
}

function isPresentationExportableMessage(message) {
  if (!message) return false;
  if (message.presentation_export) {
    return !!parsePresentationExportObject(message.presentation_export);
  }
  return isPresentationExportable(message.content);
}

function buildChatPresentationProjectPayload(draft, messageId) {
  return {
    format: PRESENTATION_PROJECT_FORMAT,
    version: PRESENTATION_PROJECT_VERSION,
    exported_at: new Date().toISOString(),
    project_name: draft.project_name,
    output_filename: draft.output_filename,
    template_mode: 'black',
    template_original_name: null,
    template_embedded: false,
    template_base64: null,
    voice: null,
    slides: draft.slides.map((slide, index) => ({
      id: `slide-chat-${messageId}-${index + 1}`,
      title: slide.title,
      body: slide.body,
      narrator_text: slide.narrator_text,
    })),
    source: { message_id: messageId },
  };
}

function exportChatPresentationDeck(messageId) {
  const message = chatMessagesById.get(messageId);
  if (!message) return;

  const draft = message.presentation_export
    ? parsePresentationExportObject(message.presentation_export)
    : parsePresentationFromChat(message.content);
  if (!draft) return;

  const payload = buildChatPresentationProjectPayload(draft, messageId);
  const exportName = `${sanitizeProjectExportBasename(draft.project_name)}.asknexa-project.json`;
  downloadJsonFile(exportName, payload);
}

async function loadMessages() {
  const box = byId('chat-messages');
  if (!box) return;
  if (!activeSession) {
    box.innerHTML =
      '<div class="empty"><h3>Welcome to AskNexa</h3><p>Start a new chat below.</p><p class="empty-hint">Tip: ask for a slide deck from your documents, then use <strong>Export deck</strong> on the reply to open it in Presentations.</p></div>';
    chatMessagesById.clear();
    return;
  }
  await ensurePresentationLimits();
  const msgs = await api(`/chat/sessions/${activeSession}`);
  chatMessagesById.clear();
  msgs.forEach((m) => {
    if (m.id != null) chatMessagesById.set(m.id, m);
  });
  box.innerHTML = msgs.map((m) => chatMessageHtml(m)).join('');
  box.scrollTop = box.scrollHeight;
}

function chatMessageHtml(message) {
  const { role, id: messageId = null } = message;
  const displayContent = role === 'assistant' ? getMessageDisplayContent(message) : (message.content || '');
  const body = role === 'assistant' ? formatChatDisplayHtml(displayContent) : esc(displayContent);

  if (role === 'assistant') {
    const exportable = isPresentationExportableMessage(message);
    const exportTitle = exportable
      ? 'Download presentation project file for Presentations → Import project'
      : 'Available when the response includes a presentation deck block';
    const exportDisabled = exportable ? '' : ' disabled';
    const idAttr = messageId != null ? ` data-message-id="${messageId}"` : '';
    return `<div class="msg assistant">
      <div class="msg-body">
        <div class="msg-content">${body}</div>
        <div class="msg-actions">
          <button type="button" class="msg-action-btn msg-copy-btn" title="Copy response" aria-label="Copy response">Copy</button>
          <button type="button" class="msg-action-btn msg-export-deck-btn"${idAttr}${exportDisabled} title="${esc(exportTitle)}" aria-label="Export deck">Export deck</button>
        </div>
      </div>
    </div>`;
  }
  return `<div class="msg user"><div class="msg-content">${body}</div></div>`;
}

async function copyTextToClipboard(text) {
  if (!text) return false;
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const ta = document.createElement('textarea');
    ta.value = text;
    ta.setAttribute('readonly', '');
    ta.style.position = 'fixed';
    ta.style.left = '-9999px';
    document.body.appendChild(ta);
    ta.select();
    try {
      return document.execCommand('copy');
    } catch {
      return false;
    } finally {
      document.body.removeChild(ta);
    }
  }
}

function handleChatMessageClick(event) {
  const exportBtn = event.target.closest('.msg-export-deck-btn');
  if (exportBtn && !exportBtn.disabled) {
    const messageId = Number(exportBtn.dataset.messageId);
    if (messageId) exportChatPresentationDeck(messageId);
    return;
  }

  const btn = event.target.closest('.msg-copy-btn');
  if (!btn) return;
  const content = btn.closest('.msg')?.querySelector('.msg-content')?.textContent;
  if (!content) return;
  const original = btn.textContent;
  copyTextToClipboard(content).then((ok) => {
    btn.textContent = ok ? 'Copied!' : 'Failed';
    btn.classList.toggle('msg-action-btn-failed', !ok);
    setTimeout(() => {
      btn.textContent = original;
      btn.classList.remove('msg-action-btn-failed');
    }, 1500);
  });
}

function thinkingBubbleHtml(steps, current) {
  const milestones = (steps || []).filter((step) => !isTransientProgressStep(step));
  const recent = milestones.slice(-4);
  const completed = recent.map((step) => `<li class="done">${esc(step)}</li>`).join('');
  const active = current ? `<li class="active">${esc(current)}</li>` : '';
  return `<div class="msg assistant thinking" id="chat-thinking">
    <div class="thinking-title">Working on your answer…</div>
    <ul class="thinking-steps">${completed}${active}</ul>
  </div>`;
}

function updateThinkingBubble(steps, current) {
  const el = byId('chat-thinking');
  if (!el) return;
  el.outerHTML = thinkingBubbleHtml(steps, current);
}

function removeThinkingBubble() {
  byId('chat-thinking')?.remove();
}

async function pollOperationProgress(opId, onUpdate, shouldStop = () => false) {
  for (let i = 0; i < PROGRESS_MAX_POLLS; i++) {
    if (shouldStop()) {
      return { done: true, success: false, cancelled: true };
    }
    await sleep(PROGRESS_POLL_MS);
    try {
      const data = await api(`/progress/${opId}/status`);
      if (shouldStop() || data.cancelled) {
        return { ...data, done: true, success: false, cancelled: true };
      }
      onUpdate?.(data);
      if (data.done) return data;
    } catch {
      break;
    }
  }

  for (let i = 0; i < PROGRESS_RECOVERY_POLLS; i++) {
    await sleep(PROGRESS_POLL_MS);
    try {
      const data = await api(`/progress/${opId}/status`);
      onUpdate?.(data);
      if (data.done) return data;
    } catch {
      break;
    }
  }

  return { done: true, success: false, error: 'Progress tracking timed out' };
}

async function tryRecoverCompletedChat(opId) {
  try {
    const data = await api(`/progress/${opId}/status`);
    if (data.done && data.success && data.result) {
      return data.result;
    }
    await syncChatAfterStop();
    const box = byId('chat-messages');
    if (box?.querySelector('.msg.assistant:not(.thinking)')) {
      return { session_id: activeSession };
    }
  } catch (_) {
  }
  return null;
}

async function trackChatProgress(opId) {
  return pollOperationProgress(
    opId,
    (data) => {
      updateThinkingBubble(data.steps, data.message);
      showProgress('chat-progress', data.progress, data.message);
    },
    () => !chatGenerationActive,
  );
}

async function sendChat() {
  const input = byId('chat-input');
  const msg = input?.value.trim();
  if (!msg || chatGenerationActive) return;
  input.value = '';
  const useRag = byId('use-rag')?.checked ?? true;
  let documentIds = null;
  if (useRag) {
    documentIds = getSelectedDocumentIds();
    if (documentIds && documentIds.length === 0) {
      setMsg('chat-error', 'Select at least one document, or turn off document context.');
      return;
    }
  }
  setMsg('chat-error', '');
  const includeSuggested = byId('include-suggested')?.checked ?? true;
  const showSources = byId('show-sources')?.checked ?? true;
  showProgress('chat-progress', 5, 'Starting…');
  setChatGenerating(true);
  chatOperationId = null;

  const box = byId('chat-messages');
  const empty = box?.querySelector('.empty');
  if (empty) empty.remove();
  if (box) {
    box.insertAdjacentHTML('beforeend', chatMessageHtml({ role: 'user', content: msg }));
    box.insertAdjacentHTML('beforeend', thinkingBubbleHtml([], 'Reading your question…'));
    box.scrollTop = box.scrollHeight;
  }

  try {
    const payload = {
      message: msg,
      session_id: activeSession,
      use_rag: useRag,
      include_suggested_content: includeSuggested,
      show_sources: showSources,
    };
    if (useRag && documentIds) payload.document_ids = documentIds;
    const start = await api('/chat/send', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    chatOperationId = start.operation_id;
    if (!chatGenerationActive) {
      try {
        await api(`/progress/${start.operation_id}/cancel`, { method: 'POST' });
      } catch (_) {
      }
      await syncChatAfterStop();
      return;
    }
    const progress = await trackChatProgress(start.operation_id);
    removeThinkingBubble();

    if (progress.cancelled) {
      await syncChatAfterStop();
      return;
    }

    if (!progress.success) {
      if (progress.error === 'Progress tracking timed out') {
        const recovered = await tryRecoverCompletedChat(start.operation_id);
        if (recovered) {
          activeSession = recovered.session_id ?? activeSession;
          await loadSessions();
          await loadMessages();
          showProgress('chat-progress', 100, 'Done');
          return;
        }
      }
      throw new Error(progress.error || 'Failed to get response');
    }

    const res = progress.result;
    activeSession = res.session_id;
    await loadSessions();
    await loadMessages();
    showProgress('chat-progress', 100, 'Done');
  } catch (e) {
    removeThinkingBubble();
    await syncChatAfterStop();
    setMsg('chat-error', userErrorMessage(e, 'Something went wrong'));
    showProgress('chat-progress', 0, '');
  } finally {
    setChatGenerating(false);
    chatOperationId = null;
  }
}

async function loadDocuments() {
  if (!user) return;
  const list = byId('doc-list');
  if (!list) return;
  const docs = (await api('/documents/')).filter((d) => d.uploaded_by === user.id);
  list.innerHTML = docs.length ? docs.map((d) =>
    `<div class="doc-item">
      <span>${esc(d.original_name)}
        <span class="badge ${d.status}">${d.status}</span>
        ${d.chunk_count > 0 ? `<span style="color:var(--muted);font-size:0.75rem"> (${d.chunk_count} chunks)</span>` : ''}
      </span>
      <div class="doc-item-actions">
        <button type="button" class="btn-secondary" onclick="reindexDoc(${d.id})" ${d.status === 'processing' ? 'disabled' : ''}>Re-index</button>
        <button type="button" class="btn-secondary" onclick="deleteDoc(${d.id})">Delete</button>
      </div>
    </div>`
  ).join('') : '<div class="empty">No documents uploaded</div>';
}

async function reindexDoc(id) {
  setMsg('doc-error', '');
  setMsg('doc-success', '');
  showProgress('doc-progress', 5, 'Starting re-index...', true);
  try {
    const res = await api(`/documents/${id}/reindex`, { method: 'POST' });
    const result = await trackProgress(res.operation_id, 'doc-progress');
    await loadDocuments();
    await loadChatDocuments();

    if (result?.success) {
      setMsg(
        'doc-success',
        documentIndexSuccessMessage(
          result,
          '✓ Document re-indexed with latest section-aware indexing.',
        ),
      );
      showProgress('doc-progress', 100, 'Complete', true);
    } else {
      const errText = isAdmin() ? (result?.error || 'Re-indexing failed') : 'Document re-indexing failed';
      setMsg('doc-error', errText);
    }
  } catch (e) {
    setMsg('doc-error', userErrorMessage(e, 'Re-index failed'));
    byId('doc-progress')?.classList.add('hidden');
  }
}

async function uploadDoc(file) {
  setMsg('doc-error', '');
  setMsg('doc-success', '');
  showProgress('doc-progress', 5, `Uploading ${file.name}...`, true);

  try {
    const form = new FormData();
    form.append('file', file);
    const res = await fetch(`${API}/documents/upload`, {
      method: 'POST',
      headers: { Authorization: `Bearer ${token}` },
      body: form,
      cache: 'no-store',
    });
    if (!res.ok) throw new Error(formatError((await res.json()).detail) || 'Upload failed');
    const { operation_id } = await res.json();

    const result = await trackProgress(operation_id, 'doc-progress');
    await loadDocuments();
    await loadChatDocuments();

    if (result?.success) {
      setMsg(
        'doc-success',
        documentIndexSuccessMessage(
          result,
          `✓ ${file.name} indexed successfully and ready for chat.`,
        ),
      );
      showProgress('doc-progress', 100, 'Complete', true);
    } else {
      const errText = isAdmin() ? (result?.error || 'Processing failed') : 'Document processing failed';
      setMsg('doc-error', errText);
    }
  } catch (e) {
    setMsg('doc-error', userErrorMessage(e, 'Upload failed'));
    byId('doc-progress')?.classList.add('hidden');
  }
}

async function deleteDoc(id) {
  showProgress('doc-progress', 50, 'Deleting...');
  try {
    await api(`/documents/${id}`, { method: 'DELETE' });
    showProgress('doc-progress', 100, 'Deleted');
    await loadDocuments();
    await loadChatDocuments();
  } catch (e) {
    setMsg('doc-error', userErrorMessage(e, 'Delete failed'));
  }
}

function documentIndexSuccessMessage(result, defaultMsg) {
  const progressMsg = (result?.message || '').trim();
  const ocrMatch = progressMsg.match(/\(image text: \d+ of \d+ images\)/i);
  if (!ocrMatch) return defaultMsg;
  return `${defaultMsg.replace(/\.\s*$/, '')} ${ocrMatch[0]}.`;
}

async function trackProgress(opId, elId) {
  return pollOperationProgress(opId, (data) => {
    showProgress(elId, data.progress, data.message, !data.done);
  });
}

function voiceIdFromPrefs(accent, gender) {
  const normalizedAccent = String(accent || 'en-US');
  const normalizedGender = String(gender || 'female').toLowerCase();
  const map = {
    'en-US': { female: 'en_us_female', male: 'en_us_male' },
    'en-GB': { female: 'en_gb_female', male: 'en_gb_male' },
    'en-IN': { female: 'en_in_female', male: 'en_in_male' },
  };
  const mappedVoice = map[normalizedAccent]?.[normalizedGender];
  if (mappedVoice) return mappedVoice;
  return normalizedAccent === 'en-IN' ? 'en_in_male' : 'en_us_female';
}

function loadTtsPreferences() {
  const prefs = JSON.parse(localStorage.getItem('asknexa_tts_prefs') || '{}');
  const accentEl = byId('tts-accent');
  const genderEl = byId('tts-gender');
  const speedEl = byId('tts-speed');
  if (prefs.accent && accentEl) accentEl.value = prefs.accent;
  if (prefs.gender && genderEl) genderEl.value = prefs.gender;
  if (prefs.speed && speedEl) {
    speedEl.value = prefs.speed;
    const speedValue = byId('tts-speed-value');
    if (speedValue) speedValue.textContent = Number(prefs.speed).toFixed(2);
  }
}

function saveTtsPreferences() {
  localStorage.setItem('asknexa_tts_prefs', JSON.stringify({
    accent: byId('tts-accent')?.value,
    gender: byId('tts-gender')?.value,
    speed: byId('tts-speed')?.value,
  }));
}

function clearTtsUI() {
  setMsg('tts-error', '');
  setMsg('tts-success', '');
  byId('tts-result')?.classList.add('hidden');
  byId('tts-progress')?.classList.add('hidden');
  if (ttsAudioUrl) {
    URL.revokeObjectURL(ttsAudioUrl);
    ttsAudioUrl = null;
  }
  const audio = byId('tts-audio');
  if (audio) audio.removeAttribute('src');
}

function updateTtsCharCount() {
  const text = byId('tts-text')?.value || '';
  const current = byId('tts-char-current');
  const max = ttsConfig?.max_chars || 3000;
  if (current) current.textContent = text.length;
  const maxEl = byId('tts-char-max');
  if (maxEl) maxEl.textContent = max;
}

async function loadTtsPanel() {
  clearTtsUI();
  loadTtsPreferences();
  updateTtsCharCount();
  try {
    ttsConfig = await api('/tts/config');
    const warning = byId('tts-engine-warning');
    const generateBtn = byId('tts-generate-btn');
    const speedEl = byId('tts-speed');
    if (speedEl) {
      speedEl.min = ttsConfig.min_speed;
      speedEl.max = ttsConfig.max_speed;
      if (!speedEl.value || Number(speedEl.value) < ttsConfig.min_speed) {
        speedEl.value = ttsConfig.default_speed;
        const speedValue = byId('tts-speed-value');
        if (speedValue) speedValue.textContent = Number(ttsConfig.default_speed).toFixed(2);
      }
    }
    updateTtsCharCount();
    if (!ttsConfig.enabled) {
      if (warning) {
        warning.textContent = 'Text to audio is disabled on this server.';
        warning.classList.remove('hidden');
      }
      if (generateBtn) generateBtn.disabled = true;
    } else if (!ttsConfig.engine_ready) {
      if (warning) {
        warning.textContent = 'TTS engine or voice models are not installed. Run the AskNexa bundle download script on a Linux machine, then reinstall.';
        warning.classList.remove('hidden');
      }
      if (generateBtn) generateBtn.disabled = true;
    } else {
      warning?.classList.add('hidden');
      if (generateBtn) generateBtn.disabled = false;
    }
  } catch (e) {
    setMsg('tts-error', userErrorMessage(e, 'Failed to load text-to-audio settings'));
  }
}

async function generateTts() {
  if (ttsGenerating) return;
  const text = byId('tts-text')?.value || '';
  const accent = byId('tts-accent')?.value || 'en-US';
  const gender = byId('tts-gender')?.value || 'female';
  const speed = Number(byId('tts-speed')?.value || 1);
  const voiceId = voiceIdFromPrefs(accent, gender);

  setMsg('tts-error', '');
  setMsg('tts-success', '');
  byId('tts-result')?.classList.add('hidden');
  saveTtsPreferences();

  if (!text.trim()) {
    setMsg('tts-error', 'Please enter some text.');
    return;
  }

  ttsGenerating = true;
  const generateBtn = byId('tts-generate-btn');
  if (generateBtn) generateBtn.disabled = true;
  showProgress('tts-progress', 5, 'Starting speech generation...', true);

  try {
    const res = await api('/tts/synthesize', {
      method: 'POST',
      body: JSON.stringify({ text, voice_id: voiceId, speed }),
    });
    const result = await trackProgress(res.operation_id, 'tts-progress');
    if (!result?.success) {
      throw new Error(result?.error || 'Speech generation failed');
    }

    const downloadPath = res.download_url.startsWith('/api/')
      ? res.download_url
      : `${API}${res.download_url}`;
    const audioRes = await fetch(downloadPath, {
      headers: { Authorization: `Bearer ${token}` },
      cache: 'no-store',
    });
    if (!audioRes.ok) throw new Error('Failed to fetch generated audio');

    const blob = await audioRes.blob();
    if (ttsAudioUrl) URL.revokeObjectURL(ttsAudioUrl);
    ttsAudioUrl = URL.createObjectURL(blob);

    const audio = byId('tts-audio');
    if (audio) audio.src = ttsAudioUrl;
    const downloadLink = byId('tts-download-link');
    if (downloadLink) {
      downloadLink.href = ttsAudioUrl;
      downloadLink.download = 'speech.wav';
    }

    byId('tts-result')?.classList.remove('hidden');
    setMsg('tts-success', 'Audio generated successfully. Preview below or download the WAV file.');
    showProgress('tts-progress', 100, 'Complete', true);
  } catch (e) {
    setMsg('tts-error', userErrorMessage(e, 'Speech generation failed'));
    byId('tts-progress')?.classList.add('hidden');
  } finally {
    ttsGenerating = false;
    if (generateBtn) generateBtn.disabled = !(ttsConfig?.enabled && ttsConfig?.engine_ready);
  }
}

function clearPresentationUI() {
  presentationConfig = null;
  presentationSlides = [];
  presentationTemplateId = null;
  presentationTemplateName = null;
  presentationTemplateBlob = null;
  presentationEditingId = null;
  presentationGenerating = false;
  if (presentationDownloadUrl) {
    URL.revokeObjectURL(presentationDownloadUrl);
    presentationDownloadUrl = null;
  }
  setMsg('pres-error', '');
  setMsg('pres-success', '');
  byId('pres-result')?.classList.add('hidden');
  byId('pres-progress')?.classList.add('hidden');
  byId('pres-template-input') && (byId('pres-template-input').value = '');
  byId('pres-project-name') && (byId('pres-project-name').value = '');
  byId('pres-output-filename') && (byId('pres-output-filename').value = '');
  byId('pres-slide-form')?.reset();
  byId('pres-cancel-edit-btn')?.classList.add('hidden');
  byId('pres-template-clear')?.classList.add('hidden');
  const status = byId('pres-template-status');
  if (status) {
    status.textContent = '';
    status.className = 'pres-template-status';
  }
  renderPresentationSlideList();
  updatePresentationNarratorCount();
}

function sanitizeClientOutputFilename(value, fallback = 'presentation.pptx') {
  let cleaned = (value || '').trim();
  if (!cleaned) return fallback;
  cleaned = cleaned.replace(/\\/g, '/').split('/').pop() || fallback;
  if (!/\.pptx$/i.test(cleaned)) cleaned = `${cleaned}.pptx`;
  let stem = cleaned.replace(/\.pptx$/i, '');
  stem = stem.replace(/[^\w\s.\-()]/g, '').trim().replace(/\s+/g, ' ');
  if (!stem) return fallback;
  if (stem.length > 123) stem = stem.slice(0, 123).trim();
  return `${stem}.pptx`;
}

function sanitizeProjectExportBasename(name) {
  const stem = (name || 'presentation-project').trim().replace(/[^\w\s.\-()]/g, '').trim().replace(/\s+/g, '-');
  return stem || 'presentation-project';
}

function blobToBase64(blob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const result = reader.result || '';
      const base64 = String(result).split(',')[1] || '';
      resolve(base64);
    };
    reader.onerror = () => reject(new Error('Could not read template file.'));
    reader.readAsDataURL(blob);
  });
}

function base64ToBlob(base64, mimeType) {
  const binary = atob(base64);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) bytes[i] = binary.charCodeAt(i);
  return new Blob([bytes], { type: mimeType });
}

function downloadJsonFile(filename, data) {
  const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

function getPresentationVoiceSettings() {
  const accent = byId('pres-accent')?.value || 'en-US';
  const gender = byId('pres-gender')?.value || 'female';
  const speed = Number(byId('pres-speed')?.value || 1);
  return { accent, gender, speed, voice_id: voiceIdFromPrefs(accent, gender) };
}

function applyPresentationVoiceSettings(voice) {
  if (!voice) return;
  if (voice.accent && byId('pres-accent')) byId('pres-accent').value = voice.accent;
  if (voice.gender && byId('pres-gender')) byId('pres-gender').value = voice.gender;
  if (voice.speed && byId('pres-speed')) {
    byId('pres-speed').value = String(voice.speed);
    const speedValue = byId('pres-speed-value');
    if (speedValue) speedValue.textContent = Number(voice.speed).toFixed(2);
  }
  savePresentationPreferences();
}

async function fetchTemplateBlobForExport() {
  if (presentationTemplateBlob) return presentationTemplateBlob;
  if (!presentationTemplateId) return null;
  const path = `${API}/presentations/templates/${presentationTemplateId}/download`;
  const res = await fetch(path, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
    cache: 'no-store',
  });
  if (!res.ok) return null;
  return res.blob();
}

async function exportPresentationProject() {
  setMsg('pres-error', '');
  setMsg('pres-success', '');

  if (!presentationSlides.length) {
    setMsg('pres-error', 'Add at least one slide before exporting a project.');
    return;
  }

  const projectName = (byId('pres-project-name')?.value || '').trim() || 'Untitled presentation';
  const outputFilename = sanitizeClientOutputFilename(
    byId('pres-output-filename')?.value || projectName,
    'presentation.pptx',
  );
  byId('pres-output-filename') && (byId('pres-output-filename').value = outputFilename);

  const voice = getPresentationVoiceSettings();
  const templateMode = presentationTemplateId || presentationTemplateBlob ? 'custom' : 'black';
  let templateBase64 = null;
  let templateEmbedded = false;
  let templateOriginalName = presentationTemplateName || null;

  if (templateMode === 'custom') {
    try {
      const blob = await fetchTemplateBlobForExport();
      if (blob && blob.size <= PRESENTATION_TEMPLATE_EMBED_MAX_BYTES) {
        templateBase64 = await blobToBase64(blob);
        templateEmbedded = true;
        if (!templateOriginalName) templateOriginalName = 'template.pptx';
      } else if (blob) {
        setMsg(
          'pres-error',
          'Template is too large to embed in the project file. Export slides anyway, then re-upload the template when you import on another machine.',
        );
      }
    } catch {
      templateBase64 = null;
      templateEmbedded = false;
    }
  }

  const payload = {
    format: PRESENTATION_PROJECT_FORMAT,
    version: PRESENTATION_PROJECT_VERSION,
    exported_at: new Date().toISOString(),
    project_name: projectName,
    output_filename: outputFilename,
    template_mode: templateMode,
    template_original_name: templateOriginalName,
    template_embedded: templateEmbedded,
    template_base64: templateBase64,
    voice,
    slides: presentationSlides.map((slide) => ({
      id: slide.id,
      title: slide.title || '',
      body: slide.body || '',
      narrator_text: slide.narrator_text || '',
    })),
  };

  const exportName = `${sanitizeProjectExportBasename(projectName)}.asknexa-project.json`;
  downloadJsonFile(exportName, payload);
  setMsg(
    'pres-success',
    templateMode === 'custom' && !templateEmbedded
      ? `Project exported as ${exportName}. Re-upload your template after import.`
      : `Project exported as ${exportName}. Keep this file on your computer to edit later.`,
  );
}

async function importPresentationProject(file) {
  setMsg('pres-error', '');
  setMsg('pres-success', '');

  let data;
  try {
    const text = await file.text();
    data = JSON.parse(text);
  } catch {
    setMsg('pres-error', 'This does not look like a valid AskNexa project file.');
    return;
  }

  if (data.format !== PRESENTATION_PROJECT_FORMAT) {
    setMsg('pres-error', 'Unsupported project file format.');
    return;
  }
  if (!Array.isArray(data.slides) || !data.slides.length) {
    setMsg('pres-error', 'Project file has no slides.');
    return;
  }

  const maxSlides = presentationConfig?.max_slides || 30;
  if (data.slides.length > maxSlides) {
    setMsg('pres-error', `This project has ${data.slides.length} slides. The limit is ${maxSlides}.`);
    return;
  }

  presentationSlides = data.slides.map((slide, index) => ({
    id: slide.id || `slide-import-${Date.now()}-${index}`,
    title: slide.title || '',
    body: slide.body || '',
    narrator_text: slide.narrator_text || '',
  }));

  byId('pres-project-name') && (byId('pres-project-name').value = data.project_name || '');
  byId('pres-output-filename') && (
    byId('pres-output-filename').value = sanitizeClientOutputFilename(
      data.output_filename || data.project_name || 'presentation.pptx',
    )
  );

  applyPresentationVoiceSettings(data.voice);
  resetPresentationSlideForm();
  renderPresentationSlideList();

  clearPresentationTemplate();
  presentationTemplateBlob = null;

  if (data.template_mode === 'custom') {
    if (data.template_embedded && data.template_base64) {
      try {
        const blob = base64ToBlob(
          data.template_base64,
          'application/vnd.openxmlformats-officedocument.presentationml.presentation',
        );
        const filename = data.template_original_name || 'template.pptx';
        presentationTemplateBlob = blob;
        const templateFile = new File([blob], filename, {
          type: 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
        });
        await uploadPresentationTemplate(templateFile);
        setMsg('pres-success', `Imported project "${data.project_name || file.name}" with template and ${presentationSlides.length} slide(s).`);
      } catch (err) {
        setMsg('pres-error', userErrorMessage(err, 'Imported slides but could not restore the template. Please upload it again.'));
      }
    } else {
      const status = byId('pres-template-status');
      if (status) {
        status.textContent = data.template_original_name
          ? `Please re-upload template: ${data.template_original_name}`
          : 'Please re-upload your .pptx template for this project.';
        status.className = 'pres-template-status';
      }
      setMsg(
        'pres-success',
        `Imported ${presentationSlides.length} slide(s). Upload the template "${data.template_original_name || 'template.pptx'}" before generating.`,
      );
    }
  } else {
    const status = byId('pres-template-status');
    if (status) {
      status.textContent = 'No template uploaded. A black slide design will be used.';
      status.className = 'pres-template-status';
    }
    setMsg('pres-success', `Imported project "${data.project_name || file.name}" with ${presentationSlides.length} slide(s).`);
  }
}

function startNewPresentationProject() {
  if (presentationSlides.length && !window.confirm('Start a new project? Unsaved slide changes in the editor will be cleared.')) {
    return;
  }
  presentationSlides = [];
  presentationEditingId = null;
  presentationTemplateId = null;
  presentationTemplateName = null;
  presentationTemplateBlob = null;
  byId('pres-project-name') && (byId('pres-project-name').value = '');
  byId('pres-output-filename') && (byId('pres-output-filename').value = '');
  byId('pres-template-input') && (byId('pres-template-input').value = '');
  byId('pres-template-clear')?.classList.add('hidden');
  byId('pres-result')?.classList.add('hidden');
  resetPresentationSlideForm();
  renderPresentationSlideList();
  const status = byId('pres-template-status');
  if (status) {
    status.textContent = 'No template uploaded. A black slide design will be used.';
    status.className = 'pres-template-status';
  }
  setMsg('pres-success', 'New project started.');
  setMsg('pres-error', '');
}

function loadPresentationPreferences() {
  const prefs = JSON.parse(localStorage.getItem('asknexa_pres_prefs') || '{}');
  if (prefs.accent && byId('pres-accent')) byId('pres-accent').value = prefs.accent;
  if (prefs.gender && byId('pres-gender')) byId('pres-gender').value = prefs.gender;
  if (prefs.speed && byId('pres-speed')) {
    byId('pres-speed').value = prefs.speed;
    const speedValue = byId('pres-speed-value');
    if (speedValue) speedValue.textContent = Number(prefs.speed).toFixed(2);
  }
}

function savePresentationPreferences() {
  localStorage.setItem('asknexa_pres_prefs', JSON.stringify({
    accent: byId('pres-accent')?.value,
    gender: byId('pres-gender')?.value,
    speed: byId('pres-speed')?.value,
  }));
}

function updatePresentationNarratorCount() {
  const text = byId('pres-slide-narrator')?.value || '';
  const current = byId('pres-narrator-current');
  if (current) current.textContent = String(text.length);
  const maxEl = byId('pres-narrator-max');
  if (maxEl && presentationConfig) maxEl.textContent = String(presentationConfig.max_narrator_chars);
}

function resetPresentationSlideForm() {
  byId('pres-slide-title') && (byId('pres-slide-title').value = '');
  byId('pres-slide-body') && (byId('pres-slide-body').value = '');
  byId('pres-slide-narrator') && (byId('pres-slide-narrator').value = '');
  presentationEditingId = null;
  byId('pres-cancel-edit-btn')?.classList.add('hidden');
  const addBtn = byId('pres-add-slide-btn');
  if (addBtn) addBtn.textContent = 'Add slide';
  updatePresentationNarratorCount();
}

function renderPresentationSlideList() {
  const list = byId('pres-slide-list');
  const countEl = byId('pres-slide-count');
  const maxEl = byId('pres-slide-max');
  if (countEl) countEl.textContent = String(presentationSlides.length);
  if (maxEl && presentationConfig) maxEl.textContent = String(presentationConfig.max_slides);
  if (!list) return;

  if (!presentationSlides.length) {
    list.innerHTML = '<div class="empty">No slides added yet. Fill in the form above and click Add slide.</div>';
    return;
  }

  list.innerHTML = presentationSlides.map((slide, index) => {
    const title = slide.title || '(No title)';
    const bodyPreview = (slide.body || '').split('\n').filter(Boolean).slice(0, 2).join(' · ') || 'No slide text';
    const narratorLabel = slide.narrator_text ? 'With narration' : 'No narration';
    return `<div class="pres-slide-card" data-slide-id="${slide.id}">
      <div class="pres-slide-card-header">
        <div>
          <div class="pres-slide-card-title">${index + 1}. ${esc(title)}</div>
          <div class="pres-slide-card-meta">${esc(bodyPreview)} · ${narratorLabel}</div>
        </div>
        <div class="pres-slide-card-actions">
          <button type="button" class="btn-secondary" data-pres-move="up" data-slide-id="${slide.id}" ${index === 0 ? 'disabled' : ''}>↑</button>
          <button type="button" class="btn-secondary" data-pres-move="down" data-slide-id="${slide.id}" ${index === presentationSlides.length - 1 ? 'disabled' : ''}>↓</button>
          <button type="button" class="btn-secondary" data-pres-edit="${slide.id}">Edit</button>
          <button type="button" class="btn-secondary" data-pres-delete="${slide.id}">Delete</button>
        </div>
      </div>
    </div>`;
  }).join('');

  list.querySelectorAll('[data-pres-move]').forEach((btn) => {
    btn.addEventListener('click', () => movePresentationSlide(btn.dataset.slideId, btn.dataset.presMove));
  });
  list.querySelectorAll('[data-pres-edit]').forEach((btn) => {
    btn.addEventListener('click', () => editPresentationSlide(btn.dataset.presEdit));
  });
  list.querySelectorAll('[data-pres-delete]').forEach((btn) => {
    btn.addEventListener('click', () => deletePresentationSlide(btn.dataset.presDelete));
  });
}

function movePresentationSlide(slideId, direction) {
  const index = presentationSlides.findIndex((slide) => slide.id === slideId);
  if (index < 0) return;
  const target = direction === 'up' ? index - 1 : index + 1;
  if (target < 0 || target >= presentationSlides.length) return;
  const updated = [...presentationSlides];
  [updated[index], updated[target]] = [updated[target], updated[index]];
  presentationSlides = updated;
  renderPresentationSlideList();
}

function editPresentationSlide(slideId) {
  const slide = presentationSlides.find((item) => item.id === slideId);
  if (!slide) return;
  presentationEditingId = slideId;
  byId('pres-slide-title') && (byId('pres-slide-title').value = slide.title || '');
  byId('pres-slide-body') && (byId('pres-slide-body').value = slide.body || '');
  byId('pres-slide-narrator') && (byId('pres-slide-narrator').value = slide.narrator_text || '');
  byId('pres-cancel-edit-btn')?.classList.remove('hidden');
  const addBtn = byId('pres-add-slide-btn');
  if (addBtn) addBtn.textContent = 'Save slide';
  updatePresentationNarratorCount();
  byId('pres-slide-title')?.focus();
}

function deletePresentationSlide(slideId) {
  presentationSlides = presentationSlides.filter((slide) => slide.id !== slideId);
  if (presentationEditingId === slideId) resetPresentationSlideForm();
  renderPresentationSlideList();
}

function addOrUpdatePresentationSlide(e) {
  e.preventDefault();
  setMsg('pres-error', '');

  const title = byId('pres-slide-title')?.value || '';
  const body = byId('pres-slide-body')?.value || '';
  const narrator_text = byId('pres-slide-narrator')?.value || '';

  if (!title.trim() && !body.trim()) {
    setMsg('pres-error', 'Please enter a title or slide text.');
    return;
  }

  const maxSlides = presentationConfig?.max_slides || 30;
  if (!presentationEditingId && presentationSlides.length >= maxSlides) {
    setMsg('pres-error', `You can add up to ${maxSlides} slides.`);
    return;
  }

  if (presentationEditingId) {
    presentationSlides = presentationSlides.map((slide) =>
      slide.id === presentationEditingId
        ? { ...slide, title, body, narrator_text }
        : slide
    );
    setMsg('pres-success', 'Slide updated.');
  } else {
    presentationSlides.push({
      id: `slide-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
      title,
      body,
      narrator_text,
    });
    setMsg('pres-success', 'Slide added.');
  }

  resetPresentationSlideForm();
  renderPresentationSlideList();
}

async function uploadPresentationTemplate(file) {
  setMsg('pres-error', '');
  const status = byId('pres-template-status');
  if (status) {
    status.textContent = 'Checking your template...';
    status.className = 'pres-template-status';
  }

  const formData = new FormData();
  formData.append('file', file);

  try {
    const res = await fetch(`${API}/presentations/templates/upload`, {
      method: 'POST',
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      body: formData,
      cache: 'no-store',
    });
    const payload = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(formatError(payload.detail));

    presentationTemplateId = payload.template_id;
    presentationTemplateName = payload.filename;
    presentationTemplateBlob = file;
    if (status) {
      status.textContent = payload.message || 'Your template looks good.';
      status.className = 'pres-template-status ok';
    }
    byId('pres-template-clear')?.classList.remove('hidden');
    setMsg('pres-success', 'Template uploaded successfully.');
  } catch (err) {
    presentationTemplateId = null;
    presentationTemplateName = null;
    presentationTemplateBlob = null;
    if (status) {
      status.textContent = userErrorMessage(err, 'Could not use this template.');
      status.className = 'pres-template-status';
    }
    setMsg('pres-error', userErrorMessage(err, 'Could not use this template.'));
  }
}

function clearPresentationTemplate() {
  presentationTemplateId = null;
  presentationTemplateName = null;
  presentationTemplateBlob = null;
  byId('pres-template-input') && (byId('pres-template-input').value = '');
  byId('pres-template-clear')?.classList.add('hidden');
  const status = byId('pres-template-status');
  if (status) {
    status.textContent = 'No template uploaded. A black slide design will be used.';
    status.className = 'pres-template-status';
  }
}

async function loadPresentationPanel() {
  setMsg('pres-error', '');
  setMsg('pres-success', '');
  loadPresentationPreferences();

  try {
    presentationConfig = await api('/presentations/config');
    updatePresentationNarratorCount();
    renderPresentationSlideList();

    const speedEl = byId('pres-speed');
    if (speedEl && presentationConfig) {
      speedEl.min = String(presentationConfig.min_speed);
      speedEl.max = String(presentationConfig.max_speed);
      if (!byId('pres-speed').value) {
        byId('pres-speed').value = String(presentationConfig.default_speed);
      }
    }

    const disabledWarning = byId('pres-disabled-warning');
    const generateBtn = byId('pres-generate-btn');
    if (!presentationConfig?.enabled) {
      disabledWarning?.classList.remove('hidden');
      if (disabledWarning) disabledWarning.textContent = 'Presentation builder is turned off on this server.';
      if (generateBtn) generateBtn.disabled = true;
    } else {
      disabledWarning?.classList.add('hidden');
      if (generateBtn) generateBtn.disabled = presentationGenerating;
    }

    const ttsWarning = byId('pres-tts-warning');
    if (ttsWarning) {
      const reason = presentationConfig?.narration_unavailable_reason;
      if (reason) {
        ttsWarning.classList.remove('hidden');
        ttsWarning.textContent = `${reason} You can still build slides without narrator text.`;
      } else {
        ttsWarning.classList.add('hidden');
      }
    }

    const status = byId('pres-template-status');
    if (status && !presentationTemplateId) {
      status.textContent = 'No template uploaded. A black slide design will be used.';
    } else if (status && presentationTemplateName) {
      status.textContent = `Using template: ${presentationTemplateName}`;
      status.className = 'pres-template-status ok';
      byId('pres-template-clear')?.classList.remove('hidden');
    }
  } catch (err) {
    setMsg('pres-error', userErrorMessage(err, 'Could not load presentation settings'));
  }
}

async function generatePresentation() {
  if (presentationGenerating) return;
  setMsg('pres-error', '');
  setMsg('pres-success', '');
  byId('pres-result')?.classList.add('hidden');
  savePresentationPreferences();

  if (!presentationSlides.length) {
    setMsg('pres-error', 'Please add at least one slide.');
    return;
  }

  const accent = byId('pres-accent')?.value || 'en-US';
  const gender = byId('pres-gender')?.value || 'female';
  const speed = Number(byId('pres-speed')?.value || 1);
  const voiceId = voiceIdFromPrefs(accent, gender);
  const projectName = (byId('pres-project-name')?.value || '').trim();
  const outputFilename = sanitizeClientOutputFilename(
    byId('pres-output-filename')?.value || projectName || 'presentation.pptx',
  );
  byId('pres-output-filename') && (byId('pres-output-filename').value = outputFilename);

  presentationGenerating = true;
  const generateBtn = byId('pres-generate-btn');
  if (generateBtn) generateBtn.disabled = true;
  showProgress('pres-progress', 5, 'Starting...', true);

  try {
    const res = await api('/presentations/generate', {
      method: 'POST',
      body: JSON.stringify({
        template_id: presentationTemplateId,
        voice_id: voiceId,
        speed,
        output_filename: outputFilename,
        slides: presentationSlides.map((slide) => ({
          title: slide.title,
          body: slide.body,
          narrator_text: slide.narrator_text || '',
        })),
      }),
    });
    const result = await trackProgress(res.operation_id, 'pres-progress');
    if (!result?.success) {
      throw new Error(result?.error || 'Presentation generation failed');
    }

    const downloadPath = res.download_url.startsWith('/api/')
      ? res.download_url
      : `${API}${res.download_url}`;
    const fileRes = await fetch(downloadPath, {
      headers: { Authorization: `Bearer ${token}` },
      cache: 'no-store',
    });
    if (!fileRes.ok) throw new Error('Could not download your presentation');

    const blob = await fileRes.blob();
    if (presentationDownloadUrl) URL.revokeObjectURL(presentationDownloadUrl);
    presentationDownloadUrl = URL.createObjectURL(blob);

    const downloadLink = byId('pres-download-link');
    if (downloadLink) {
      downloadLink.href = presentationDownloadUrl;
      downloadLink.download = outputFilename;
    }

    byId('pres-result')?.classList.remove('hidden');
    setMsg('pres-success', 'Your presentation is ready. Download the file below.');
    showProgress('pres-progress', 100, 'Complete', true);
  } catch (err) {
    setMsg('pres-error', userErrorMessage(err, 'Presentation generation failed'));
    byId('pres-progress')?.classList.add('hidden');
  } finally {
    presentationGenerating = false;
    if (generateBtn) generateBtn.disabled = !presentationConfig?.enabled;
  }
}

async function savePresentationMaxSlides() {
  const input = byId('pres-max-slides-input');
  const value = Number(input?.value || 0);
  if (!value || value < 1 || value > 200) {
    setMsg('admin-error', 'Enter a number between 1 and 200.');
    return;
  }
  showProgress('admin-progress', 50, 'Saving presentation settings...');
  try {
    await api('/admin/presentation-settings', {
      method: 'PUT',
      body: JSON.stringify({ max_slides: value }),
    });
    showProgress('admin-progress', 100, 'Presentation settings saved');
    setMsg('admin-success', 'Presentation slide limit updated.');
    if (presentationConfig) presentationConfig.max_slides = value;
    renderPresentationSlideList();
  } catch (ex) {
    setMsg('admin-error', userErrorMessage(ex, 'Could not save presentation settings'));
  }
}

async function loadSettings() {
  const settingsUsername = byId('settings-username');
  if (settingsUsername && user) settingsUsername.textContent = user.username;
  setMsg('change-password-error', '');
  setMsg('change-password-success', '');
  const adminSection = byId('admin-settings-section');
  if (adminSection) adminSection.classList.toggle('hidden', !isAdmin());
  if (isAdmin()) await loadAdmin();
}

async function changePasswordInSettings(e) {
  e.preventDefault();
  setMsg('change-password-error', '');
  setMsg('change-password-success', '');

  const currentPassword = byId('settings-current-pass')?.value || '';
  const newPassword = byId('settings-new-pass')?.value || '';
  const confirmPassword = byId('settings-confirm-pass')?.value || '';

  const validation = validateNewPassword(newPassword, confirmPassword);
  if (!validation.ok) {
    setMsg('change-password-error', validation.message);
    return;
  }

  try {
    await api('/auth/change-password', {
      method: 'POST',
      body: JSON.stringify({
        current_password: currentPassword,
        new_password: newPassword,
      }),
    });
    byId('change-password-form')?.reset();
    if (user) {
      user.must_change_password = false;
      localStorage.setItem('asknexa_user', JSON.stringify(user));
    }
    setMsg('change-password-success', 'Password changed successfully');
  } catch (ex) {
    setMsg('change-password-error', userErrorMessage(ex, 'Could not change password'));
  }
}

async function resetUserPassword(userId, newPassword) {
  const validation = validateNewPassword(newPassword);
  if (!validation.ok) {
    setMsg('admin-error', validation.message);
    return;
  }
  try {
    const result = await api(`/admin/users/${userId}/reset-password`, {
      method: 'POST',
      body: JSON.stringify({ new_password: newPassword }),
    });
    setMsg('admin-error', '');
    setMsg('admin-success', result.message || 'Password reset successfully');
    await loadAdmin();
  } catch (ex) {
    setMsg('admin-error', userErrorMessage(ex, 'Could not reset password'));
  }
}

async function loadAdmin() {
  if (!isAdmin()) return;
  setMsg('admin-error', '');
  setMsg('admin-success', '');
  const [users, models, health, presSettings] = await Promise.all([
    api('/admin/users'),
    api('/admin/models'),
    api('/admin/health'),
    api('/admin/presentation-settings'),
  ]);
  const healthInfo = byId('health-info');
  if (healthInfo) {
    healthInfo.innerHTML =
      `<p>Version: ${health.asknexa_version}</p>
       <p>Ollama: ${health.ollama_reachable ? 'OK' : 'Not reachable'}</p>
       <p>Text to Audio: ${health.tts_engine_ready ? 'OK' : 'Not ready'}</p>
       ${health.tts_unavailable_reason ? `<p>TTS note: ${esc(health.tts_unavailable_reason)}</p>` : ''}
       <p>Piper engine: ${health.tts_piper_installed ? 'Found' : 'Missing'}</p>
       <p>Voice models: ${health.tts_voices_available ? 'Available' : 'Missing'}</p>
       <p>Image text (OCR): ${health.ocr_available ? 'OK' : 'Not ready'}</p>
       ${health.ocr_unavailable_reason ? `<p>OCR note: ${esc(health.ocr_unavailable_reason)}</p>` : ''}
       <p>Tesseract: ${health.ocr_tesseract_installed ? 'Found' : 'Missing'}</p>
       ${health.ocr_languages ? `<p>OCR languages: ${esc(health.ocr_languages)}</p>` : ''}
       <p>Indexed chunks: ${health.indexed_chunks ?? 0}</p>`;
  }
  const sel = byId('model-select');
  if (sel) {
    sel.innerHTML = models.available_models.map((m) =>
      `<option value="${m}" ${m === models.active_llm_model ? 'selected' : ''}>${m}</option>`
    ).join('');
  }
  const presMaxInput = byId('pres-max-slides-input');
  if (presMaxInput && presSettings) presMaxInput.value = String(presSettings.max_slides);
  const userTable = byId('user-table');
  if (userTable) {
    userTable.innerHTML = users.map((u) => {
      const resetCell = u.id === user.id
        ? '<td></td>'
        : `<td>
            <form class="settings-reset-form" data-reset-user-id="${u.id}">
              <input type="password" placeholder="New password" required />
              <button type="submit" class="btn-secondary">Reset</button>
            </form>
          </td>`;
      return `<tr>
        <td>${esc(u.username)}</td>
        <td>${u.role}</td>
        <td>${u.is_active ? 'Active' : 'Inactive'}</td>
        ${resetCell}
      </tr>`;
    }).join('');

    userTable.querySelectorAll('form[data-reset-user-id]').forEach((form) => {
      form.addEventListener('submit', async (ev) => {
        ev.preventDefault();
        const userId = Number(form.dataset.resetUserId);
        const newPass = form.querySelector('input[type="password"]')?.value || '';
        await resetUserPassword(userId, newPass);
        form.reset();
      });
    });
  }
}

function esc(s) {
  const d = document.createElement('div');
  d.textContent = s;
  return d.innerHTML;
}

function bindEvents() {
  byId('login-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    setMsg('login-error', '');
    try {
      const username = byId('login-user')?.value;
      const password = byId('login-pass')?.value;
      const res = await api('/auth/login/json', {
        method: 'POST',
        body: JSON.stringify({ username, password }),
      });
      token = res.access_token;
      localStorage.setItem('asknexa_token', token);
      user = await api('/auth/me');
      localStorage.setItem('asknexa_user', JSON.stringify(user));
      if (res.must_change_password) {
        byId('login-screen')?.classList.add('hidden');
        byId('pwd-screen')?.classList.remove('hidden');
      } else {
        await initApp();
      }
    } catch (ex) {
      setMsg('login-error', userErrorMessage(ex, 'Incorrect password'));
    }
  });

  byId('pwd-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    setMsg('pwd-error', '');
    const newPassword = byId('pwd-new')?.value || '';
    const validation = validateNewPassword(newPassword);
    if (!validation.ok) {
      setMsg('pwd-error', validation.message);
      return;
    }
    try {
      await api('/auth/change-password', {
        method: 'POST',
        body: JSON.stringify({
          current_password: byId('pwd-current')?.value,
          new_password: byId('pwd-new')?.value,
        }),
      });
      user.must_change_password = false;
      localStorage.setItem('asknexa_user', JSON.stringify(user));
      byId('pwd-screen')?.classList.add('hidden');
      await initApp();
    } catch (ex) {
      setMsg('pwd-error', userErrorMessage(ex, 'Could not change password'));
    }
  });

  byId('change-password-form')?.addEventListener('submit', changePasswordInSettings);

  byId('logout-btn')?.addEventListener('click', logout);
  byId('settings-btn')?.addEventListener('click', () => showPanel('settings'));
  byId('new-chat-btn')?.addEventListener('click', () => {
    activeSession = null;
    loadMessages();
    loadSessions();
    showPanel('chat');
  });
  byId('send-btn')?.addEventListener('click', sendChat);
  byId('stop-btn')?.addEventListener('click', stopChat);
  byId('chat-messages')?.addEventListener('click', handleChatMessageClick);
  byId('use-rag')?.addEventListener('change', toggleChatDocPicker);
  byId('chat-doc-select-all')?.addEventListener('click', () => setAllChatDocSelection(true));
  byId('chat-doc-clear')?.addEventListener('click', () => setAllChatDocSelection(false));
  byId('chat-input')?.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      if (!chatGenerationActive) sendChat();
    }
  });
  byId('file-input')?.addEventListener('change', (e) => {
    if (e.target.files?.[0]) uploadDoc(e.target.files[0]);
    e.target.value = '';
  });
  byId('model-select')?.addEventListener('change', async (e) => {
    showProgress('admin-progress', 50, 'Updating model...');
    try {
      await api('/admin/models', { method: 'PUT', body: JSON.stringify({ active_llm_model: e.target.value }) });
      showProgress('admin-progress', 100, 'Model updated');
    } catch (ex) {
      setMsg('admin-error', userErrorMessage(ex, 'Could not update model'));
    }
  });
  byId('add-user-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const newPassword = byId('new-pass')?.value || '';
    const validation = validateNewPassword(newPassword);
    if (!validation.ok) {
      setMsg('admin-error', validation.message);
      return;
    }
    try {
      await api('/admin/users', {
        method: 'POST',
        body: JSON.stringify({
          username: byId('new-user')?.value,
          password: byId('new-pass')?.value,
          role: byId('new-role')?.value,
        }),
      });
      byId('add-user-form')?.reset();
      await loadAdmin();
    } catch (ex) {
      setMsg('admin-error', userErrorMessage(ex, 'Could not add user'));
    }
  });
  document.querySelectorAll('.nav button').forEach((btn) => {
    btn.addEventListener('click', () => showPanel(btn.dataset.panel));
  });
  byId('tts-generate-btn')?.addEventListener('click', generateTts);
  byId('tts-text')?.addEventListener('input', updateTtsCharCount);
  byId('tts-speed')?.addEventListener('input', (e) => {
    const speedValue = byId('tts-speed-value');
    if (speedValue) speedValue.textContent = Number(e.target.value).toFixed(2);
  });
  byId('tts-accent')?.addEventListener('change', saveTtsPreferences);
  byId('tts-gender')?.addEventListener('change', saveTtsPreferences);
  byId('tts-speed')?.addEventListener('change', saveTtsPreferences);
  byId('pres-slide-form')?.addEventListener('submit', addOrUpdatePresentationSlide);
  byId('pres-cancel-edit-btn')?.addEventListener('click', resetPresentationSlideForm);
  byId('pres-slide-narrator')?.addEventListener('input', updatePresentationNarratorCount);
  byId('pres-template-input')?.addEventListener('change', (e) => {
    const file = e.target.files?.[0];
    if (file) uploadPresentationTemplate(file);
    e.target.value = '';
  });
  byId('pres-template-clear')?.addEventListener('click', clearPresentationTemplate);
  byId('pres-generate-btn')?.addEventListener('click', generatePresentation);
  byId('pres-export-project-btn')?.addEventListener('click', exportPresentationProject);
  byId('pres-import-project-btn')?.addEventListener('click', () => byId('pres-import-input')?.click());
  byId('pres-import-input')?.addEventListener('change', (e) => {
    const file = e.target.files?.[0];
    if (file) importPresentationProject(file);
    e.target.value = '';
  });
  byId('pres-new-project-btn')?.addEventListener('click', startNewPresentationProject);
  byId('pres-max-slides-save')?.addEventListener('click', savePresentationMaxSlides);
  byId('pres-accent')?.addEventListener('change', savePresentationPreferences);
  byId('pres-gender')?.addEventListener('change', savePresentationPreferences);
  byId('pres-speed')?.addEventListener('input', (e) => {
    const speedValue = byId('pres-speed-value');
    if (speedValue) speedValue.textContent = Number(e.target.value).toFixed(2);
  });
  byId('pres-speed')?.addEventListener('change', savePresentationPreferences);
}

renderPasswordRequirements('pwd-requirements', 'settings-password-requirements', 'admin-password-requirements');
bindEvents();

if (token && user) {
  api('/auth/me')
    .then((me) => {
      user = me;
      localStorage.setItem('asknexa_user', JSON.stringify(user));
      if (user.must_change_password) {
        byId('login-screen')?.classList.add('hidden');
        byId('pwd-screen')?.classList.remove('hidden');
      } else {
        return initApp();
      }
    })
    .catch(() => logout());
}
