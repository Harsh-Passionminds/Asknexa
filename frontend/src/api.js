/**
 * AskNexa API client - communicates with FastAPI backend
 */

const API_BASE = '/api';

function getToken() {
  return localStorage.getItem('asknexa_token');
}

function getAuthHeaders() {
  const token = getToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function apiRequest(path, options = {}) {
  const headers = {
    ...getAuthHeaders(),
    ...options.headers,
  };

  if (!(options.body instanceof FormData)) {
    headers['Content-Type'] = 'application/json';
  }

  const response = await fetch(`${API_BASE}${path}`, { ...options, headers, cache: 'no-store' });

  if (response.status === 401) {
    localStorage.removeItem('asknexa_token');
    localStorage.removeItem('asknexa_user');
    window.location.href = '/login';
    throw new Error('Session expired');
  }

  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: 'Request failed' }));
    throw new Error(error.detail || 'Request failed');
  }

  if (response.status === 204) return null;
  return response.json();
}

export const auth = {
  login: (username, password) =>
    apiRequest('/auth/login/json', {
      method: 'POST',
      body: JSON.stringify({ username, password }),
    }),
  me: () => apiRequest('/auth/me'),
  changePassword: (current_password, new_password) =>
    apiRequest('/auth/change-password', {
      method: 'POST',
      body: JSON.stringify({ current_password, new_password }),
    }),
};

export const chat = {
  sessions: () => apiRequest('/chat/sessions'),
  messages: (sessionId) => apiRequest(`/chat/sessions/${sessionId}`),
  send: async (message, sessionId, useRag = true, documentIds = null, options = {}) => {
    const start = await apiRequest('/chat/send', {
      method: 'POST',
      body: JSON.stringify({
        message,
        session_id: sessionId,
        use_rag: useRag,
        include_suggested_content: options.includeSuggestedContent ?? true,
        show_sources: options.showSources ?? true,
        ...(useRag && documentIds ? { document_ids: documentIds } : {}),
      }),
    });
    return pollProgress(start.operation_id, options.onProgress);
  },
  deleteSession: (sessionId) =>
    apiRequest(`/chat/sessions/${sessionId}`, { method: 'DELETE' }),
  templates: () => apiRequest('/chat/templates'),
  generateMarketing: (data) =>
    apiRequest('/chat/generate-marketing', {
      method: 'POST',
      body: JSON.stringify(data),
    }),
};

export const documents = {
  list: () => apiRequest('/documents/'),
  upload: (file) => {
    const form = new FormData();
    form.append('file', file);
    return apiRequest('/documents/upload', { method: 'POST', body: form, headers: {} });
  },
  delete: (id) => apiRequest(`/documents/${id}`, { method: 'DELETE' }),
  reindex: (id) => apiRequest(`/documents/${id}/reindex`, { method: 'POST' }),
};

export const admin = {
  users: () => apiRequest('/admin/users'),
  createUser: (data) =>
    apiRequest('/admin/users', { method: 'POST', body: JSON.stringify(data) }),
  deactivateUser: (id) => apiRequest(`/admin/users/${id}`, { method: 'DELETE' }),
  getModels: () => apiRequest('/admin/models'),
  setModel: (active_llm_model) =>
    apiRequest('/admin/models', {
      method: 'PUT',
      body: JSON.stringify({ active_llm_model }),
    }),
  health: () => apiRequest('/admin/health'),
};

/**
 * Subscribe to AskNexa progress SSE stream for an operation
 */
export function subscribeProgress(operationId, onUpdate, onComplete) {
  const token = getToken();
  const eventSource = new EventSource(
    `${API_BASE}/progress/${operationId}?token=${token}`
  );

  // SSE doesn't support custom headers, so we use query param fallback
  // The backend auth uses Bearer token via oauth2 - we need to fix this
  // Actually EventSource can't send headers. Let me use fetch-based SSE or pass token differently.

  eventSource.addEventListener('progress', (e) => {
    const data = JSON.parse(e.data);
    onUpdate(data);
    if (data.done) {
      eventSource.close();
      onComplete(data);
    }
  });

  eventSource.addEventListener('error', () => {
    eventSource.close();
  });

  return () => eventSource.close();
}

/**
 * Fetch-based SSE for AskNexa progress (supports auth headers)
 */
export async function trackProgress(operationId, onUpdate) {
  const response = await fetch(`${API_BASE}/progress/${operationId}`, {
    headers: getAuthHeaders(),
  });

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split('\n');
    buffer = lines.pop() || '';

    for (const line of lines) {
      if (line.startsWith('data: ')) {
        try {
          const data = JSON.parse(line.slice(6));
          onUpdate(data);
          if (data.done) return data;
        } catch {}
      }
    }
  }
}

/**
 * Poll-based progress for AskNexa operations (chat, documents).
 */
export async function pollProgress(operationId, onUpdate) {
  for (let i = 0; i < 600; i++) {
    await new Promise((resolve) => setTimeout(resolve, 500));
    const data = await apiRequest(`/progress/${operationId}/status`);
    onUpdate?.(data);
    if (data.done) return data;
  }
  return { done: true, success: false, error: 'Progress tracking timed out' };
}

export function saveSession(token, user) {
  localStorage.setItem('asknexa_token', token);
  localStorage.setItem('asknexa_user', JSON.stringify(user));
}

export function getUser() {
  const raw = localStorage.getItem('asknexa_user');
  return raw ? JSON.parse(raw) : null;
}

export function logout() {
  localStorage.removeItem('asknexa_token');
  localStorage.removeItem('asknexa_user');
}

export function isAdmin() {
  const user = getUser();
  return user?.role === 'admin';
}
