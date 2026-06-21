/**
 * AskNexa bundled static UI — works offline without npm build
 */
const API = '/api';
let token = localStorage.getItem('asknexa_token');
let user = JSON.parse(localStorage.getItem('asknexa_user') || 'null');
let activeSession = null;
let isAdmin = () => user?.role === 'admin';

async function api(path, opts = {}) {
  const headers = { ...(token ? { Authorization: `Bearer ${token}` } : {}), ...opts.headers };
  if (!(opts.body instanceof FormData)) headers['Content-Type'] = 'application/json';
  const res = await fetch(`${API}${path}`, { ...opts, headers, cache: 'no-store' });
  if (res.status === 401) { logout(); throw new Error('Session expired'); }
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Request failed');
  }
  return res.status === 204 ? null : res.json();
}

function showProgress(id, pct, msg, keepVisible = false) {
  const el = document.getElementById(id);
  if (!el) return;
  el.classList.remove('hidden');
  el.querySelector('.progress-bar').style.width = `${pct}%`;
  el.querySelector('.progress-msg').textContent = msg || '';
  if (pct >= 100 && !keepVisible) setTimeout(() => el.classList.add('hidden'), 2000);
}

function setMsg(id, text) {
  const el = document.getElementById(id);
  if (el) el.textContent = text || '';
}

function showPanel(name) {
  document.querySelectorAll('.nav button').forEach(b => b.classList.toggle('active', b.dataset.panel === name));
  document.querySelectorAll('.panel').forEach(p => p.classList.remove('active'));
  const panel = document.getElementById(`panel-${name}`);
  if (panel) panel.classList.add('active');
  if (name === 'chat') loadMessages();
  if (name === 'documents') loadDocuments();
  if (name === 'admin') loadAdmin();
}

function clearDocumentsUI() {
  const list = document.getElementById('doc-list');
  if (list) list.innerHTML = '<div class="empty">No documents uploaded</div>';
  setMsg('doc-error', '');
  setMsg('doc-success', '');
  const progress = document.getElementById('doc-progress');
  if (progress) progress.classList.add('hidden');
}

function logout() {
  token = null;
  user = null;
  activeSession = null;
  localStorage.removeItem('asknexa_token');
  localStorage.removeItem('asknexa_user');
  document.getElementById('app').classList.add('hidden');
  document.getElementById('login-screen').classList.remove('hidden');
  document.getElementById('chat-messages').innerHTML = '';
  document.getElementById('session-list').innerHTML = '';
  clearDocumentsUI();
}

async function initApp() {
  activeSession = null;
  clearDocumentsUI();
  document.getElementById('login-screen').classList.add('hidden');
  document.getElementById('app').classList.remove('hidden');
  document.getElementById('username-display').textContent = user.username;
  document.getElementById('admin-nav').classList.toggle('hidden', !isAdmin());
  document.getElementById('chat-messages').innerHTML =
    '<div class="empty"><h3>Welcome to AskNexa</h3><p>Start a new chat below.</p></div>';
  await loadSessions();
  showPanel('chat');
}

async function loadSessions() {
  const sessions = await api('/chat/sessions');
  const list = document.getElementById('session-list');
  list.innerHTML = sessions.map(s =>
    `<div class="session-item ${s.id === activeSession ? 'active' : ''}" data-id="${s.id}">${esc(s.title)}</div>`
  ).join('') || '<div class="empty">No sessions yet</div>';
  list.querySelectorAll('.session-item[data-id]').forEach(el => {
    el.onclick = () => { activeSession = +el.dataset.id; loadMessages(); loadSessions(); showPanel('chat'); };
  });
}

async function loadMessages() {
  const box = document.getElementById('chat-messages');
  if (!activeSession) { box.innerHTML = '<div class="empty"><h3>Welcome to AskNexa</h3><p>Start a new chat below.</p></div>'; return; }
  const msgs = await api(`/chat/sessions/${activeSession}`);
  box.innerHTML = msgs.map(m => `<div class="msg ${m.role}">${esc(m.content)}</div>`).join('');
  box.scrollTop = box.scrollHeight;
}

async function sendChat() {
  const input = document.getElementById('chat-input');
  const msg = input.value.trim();
  if (!msg) return;
  input.value = '';
  const useRag = document.getElementById('use-rag').checked;
  setMsg('chat-error', '');
  showProgress('chat-progress', 30, useRag ? 'Searching documents and generating response...' : 'Generating response...');
  try {
    const res = await api('/chat/send', { method: 'POST', body: JSON.stringify({ message: msg, session_id: activeSession, use_rag: useRag }) });
    activeSession = res.session_id;
    await loadSessions();
    await loadMessages();
    showProgress('chat-progress', 100, 'Done');
  } catch (e) {
    document.getElementById('chat-error').textContent = isAdmin() ? e.message : 'Failed to get response';
    showProgress('chat-progress', 0, '');
  }
}

async function loadDocuments() {
  if (!user) return;
  const docs = (await api('/documents/')).filter((d) => d.uploaded_by === user.id);
  document.getElementById('doc-list').innerHTML = docs.length ? docs.map(d =>
    `<div class="doc-item">
      <span>${esc(d.original_name)}
        <span class="badge ${d.status}">${d.status}</span>
        ${d.chunk_count > 0 ? `<span style="color:var(--muted);font-size:0.75rem"> (${d.chunk_count} chunks)</span>` : ''}
      </span>
      <button class="btn-secondary" onclick="deleteDoc(${d.id})">Delete</button>
    </div>`
  ).join('') : '<div class="empty">No documents uploaded</div>';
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
    if (!res.ok) throw new Error((await res.json()).detail || 'Upload failed');
    const { operation_id } = await res.json();

    const result = await trackProgress(operation_id, 'doc-progress');
    await loadDocuments();

    if (result?.success) {
      setMsg('doc-success', `✓ ${file.name} indexed successfully and ready for chat.`);
      showProgress('doc-progress', 100, 'Complete', true);
    } else {
      const errText = isAdmin() ? (result?.error || 'Processing failed') : 'Document processing failed';
      setMsg('doc-error', errText);
    }
  } catch (e) {
    setMsg('doc-error', isAdmin() ? e.message : 'Upload failed');
    document.getElementById('doc-progress').classList.add('hidden');
  }
}

async function deleteDoc(id) {
  showProgress('doc-progress', 50, 'Deleting...');
  try {
    await api(`/documents/${id}`, { method: 'DELETE' });
    showProgress('doc-progress', 100, 'Deleted');
    await loadDocuments();
  } catch (e) {
    document.getElementById('doc-error').textContent = isAdmin() ? e.message : 'Delete failed';
  }
}

async function trackProgress(opId, elId) {
  // Poll progress — reliable across browsers (SSE parsing can fail)
  for (let i = 0; i < 600; i++) {
    await new Promise(r => setTimeout(r, 500));
    try {
      const data = await api(`/progress/${opId}/status`);
      showProgress(elId, data.progress, data.message, !data.done);
      if (data.done) return data;
    } catch {
      break;
    }
  }
  return { done: true, success: false, error: 'Progress tracking timed out' };
}

async function loadAdmin() {
  if (!isAdmin()) return;
  const [users, models, health] = await Promise.all([api('/admin/users'), api('/admin/models'), api('/admin/health')]);
  document.getElementById('health-info').innerHTML =
    `<p>Version: ${health.asknexa_version}</p>
     <p>Ollama: ${health.ollama_reachable ? 'OK' : 'Not reachable'}</p>
     <p>Indexed chunks: ${health.indexed_chunks ?? 0}</p>`;
  const sel = document.getElementById('model-select');
  sel.innerHTML = models.available_models.map(m => `<option value="${m}" ${m === models.active_llm_model ? 'selected' : ''}>${m}</option>`).join('');
  document.getElementById('user-table').innerHTML = users.map(u =>
    `<tr><td>${esc(u.username)}</td><td>${u.role}</td><td>${u.is_active ? 'Active' : 'Inactive'}</td></tr>`
  ).join('');
}

function esc(s) { const d = document.createElement('div'); d.textContent = s; return d.innerHTML; }

document.getElementById('login-form').onsubmit = async (e) => {
  e.preventDefault();
  const err = document.getElementById('login-error');
  err.textContent = '';
  try {
    const username = document.getElementById('login-user').value;
    const password = document.getElementById('login-pass').value;
    const res = await api('/auth/login/json', { method: 'POST', body: JSON.stringify({ username, password }) });
    token = res.access_token;
    localStorage.setItem('asknexa_token', token);
    user = await api('/auth/me');
    localStorage.setItem('asknexa_user', JSON.stringify(user));
    if (res.must_change_password) {
      document.getElementById('login-screen').classList.add('hidden');
      document.getElementById('pwd-screen').classList.remove('hidden');
    } else {
      await initApp();
    }
  } catch (ex) { err.textContent = ex.message; }
};

document.getElementById('pwd-form').onsubmit = async (e) => {
  e.preventDefault();
  const err = document.getElementById('pwd-error');
  err.textContent = '';
  try {
    await api('/auth/change-password', {
      method: 'POST',
      body: JSON.stringify({
        current_password: document.getElementById('pwd-current').value,
        new_password: document.getElementById('pwd-new').value,
      }),
    });
    user.must_change_password = false;
    localStorage.setItem('asknexa_user', JSON.stringify(user));
    document.getElementById('pwd-screen').classList.add('hidden');
    await initApp();
  } catch (ex) { err.textContent = ex.message; }
};

document.getElementById('logout-btn').onclick = logout;
document.getElementById('new-chat-btn').onclick = () => { activeSession = null; loadMessages(); loadSessions(); showPanel('chat'); };
document.getElementById('send-btn').onclick = sendChat;
document.getElementById('chat-input').onkeydown = (e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendChat(); } };
document.getElementById('file-input').onchange = (e) => { if (e.target.files[0]) uploadDoc(e.target.files[0]); e.target.value = ''; };
document.getElementById('model-select')?.addEventListener('change', async (e) => {
  showProgress('admin-progress', 50, 'Updating model...');
  try {
    await api('/admin/models', { method: 'PUT', body: JSON.stringify({ active_llm_model: e.target.value }) });
    showProgress('admin-progress', 100, 'Model updated');
  } catch (ex) { document.getElementById('admin-error').textContent = ex.message; }
});
document.getElementById('add-user-form')?.addEventListener('submit', async (e) => {
  e.preventDefault();
  try {
    await api('/admin/users', { method: 'POST', body: JSON.stringify({
      username: document.getElementById('new-user').value,
      password: document.getElementById('new-pass').value,
      role: document.getElementById('new-role').value,
    })});
    document.getElementById('add-user-form').reset();
    await loadAdmin();
  } catch (ex) { document.getElementById('admin-error').textContent = ex.message; }
});
document.querySelectorAll('.nav button').forEach(b => b.onclick = () => showPanel(b.dataset.panel));

if (token && user) {
  api('/auth/me').then(() => user.must_change_password
    ? (document.getElementById('login-screen').classList.add('hidden'), document.getElementById('pwd-screen').classList.remove('hidden'))
    : initApp()
  ).catch(logout);
}
