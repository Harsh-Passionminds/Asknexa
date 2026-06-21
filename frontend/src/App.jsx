/**
 * AskNexa main application layout
 */
import { useState, useEffect } from 'react';
import { chat, getUser, logout, isAdmin } from './api';
import ChatView from './components/ChatView';
import DocumentManager from './components/DocumentManager';
import MarketingPanel from './components/MarketingPanel';
import AdminPanel from './components/AdminPanel';
import Login from './components/Login';
import ChangePassword from './components/ChangePassword';

export default function App() {
  const [authenticated, setAuthenticated] = useState(false);
  const [mustChangePassword, setMustChangePassword] = useState(false);
  const [user, setUser] = useState(null);
  const [view, setView] = useState('chat');
  const [sessions, setSessions] = useState([]);
  const [activeSession, setActiveSession] = useState(null);

  useEffect(() => {
    const saved = getUser();
    const token = localStorage.getItem('asknexa_token');
    if (saved && token) {
      setUser(saved);
      setAuthenticated(true);
      setMustChangePassword(saved.must_change_password);
      loadSessions();
    }
  }, []);

  const loadSessions = async () => {
    try {
      const list = await chat.sessions();
      setSessions(list);
    } catch {}
  };

  const handleLogin = (result, userData) => {
    setAuthenticated(true);
    setUser(userData);
    setMustChangePassword(result.must_change_password);
    setActiveSession(null);
    setSessions([]);
    loadSessions();
  };

  const handlePasswordChanged = () => {
    setMustChangePassword(false);
    const updated = { ...user, must_change_password: false };
    setUser(updated);
    localStorage.setItem('asknexa_user', JSON.stringify(updated));
  };

  const handleLogout = () => {
    logout();
    setAuthenticated(false);
    setUser(null);
    setSessions([]);
    setActiveSession(null);
  };

  const handleNewChat = () => {
    setActiveSession(null);
    setView('chat');
  };

  const handleSelectSession = (id) => {
    setActiveSession(id);
    setView('chat');
  };

  const handleDeleteSession = async (id, e) => {
    e.stopPropagation();
    try {
      await chat.deleteSession(id);
      if (activeSession === id) setActiveSession(null);
      loadSessions();
    } catch {}
  };

  const handleSessionChange = (id) => {
    setActiveSession(id);
    loadSessions();
  };

  if (!authenticated) {
    return <Login onLogin={handleLogin} />;
  }

  if (mustChangePassword) {
    return <ChangePassword onComplete={handlePasswordChanged} />;
  }

  return (
    <div className="app-layout">
      <aside className="sidebar">
        <div className="sidebar-header">
          <h1>AskNexa</h1>
          <p>Offline Document AI</p>
        </div>

        <div className="sidebar-nav">
          <button className={`nav-item ${view === 'chat' ? 'active' : ''}`} onClick={() => { setView('chat'); }}>
            Chat
          </button>
          <button className={`nav-item ${view === 'documents' ? 'active' : ''}`} onClick={() => setView('documents')}>
            Documents
          </button>
          <button className={`nav-item ${view === 'marketing' ? 'active' : ''}`} onClick={() => setView('marketing')}>
            Marketing
          </button>
          {isAdmin() && (
            <button className={`nav-item ${view === 'admin' ? 'active' : ''}`} onClick={() => setView('admin')}>
              Admin
            </button>
          )}
        </div>

        <button className="btn-primary" style={{ margin: '0.5rem', fontSize: '0.8rem' }} onClick={handleNewChat}>
          + New Chat
        </button>

        <div className="session-list">
          {sessions.map((s) => (
            <div
              key={s.id}
              className={`session-item ${activeSession === s.id ? 'active' : ''}`}
              onClick={() => handleSelectSession(s.id)}
            >
              <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{s.title}</span>
              <button className="delete-btn" onClick={(e) => handleDeleteSession(s.id, e)}>×</button>
            </div>
          ))}
        </div>

        <div className="user-bar">
          <span className="username">{user?.username}</span>
          <button className="btn-secondary" style={{ padding: '0.3rem 0.6rem', fontSize: '0.75rem' }} onClick={handleLogout}>
            Logout
          </button>
        </div>
      </aside>

      <main className="main-content">
        {view === 'chat' && (
          <ChatView sessionId={activeSession} onSessionChange={handleSessionChange} />
        )}
        {view === 'documents' && <DocumentManager key={user?.id} />}
        {view === 'marketing' && (
          <MarketingPanel
            sessionId={activeSession}
            onSessionChange={handleSessionChange}
            onResult={() => { setView('chat'); loadSessions(); }}
          />
        )}
        {view === 'admin' && isAdmin() && <AdminPanel />}
      </main>
    </div>
  );
}
