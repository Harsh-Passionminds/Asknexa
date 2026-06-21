/**
 * AskNexa admin panel - user management and model selection
 */
import { useState, useEffect } from 'react';
import { admin } from '../api';
import ProgressBar from './ProgressBar';

export default function AdminPanel() {
  const [users, setUsers] = useState([]);
  const [models, setModels] = useState({ active_llm_model: '', available_models: [] });
  const [health, setHealth] = useState(null);
  const [newUser, setNewUser] = useState({ username: '', password: '', role: 'user' });
  const [loading, setLoading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [progressMsg, setProgressMsg] = useState('');
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  useEffect(() => {
    loadAll();
  }, []);

  const loadAll = async () => {
    try {
      const [u, m, h] = await Promise.all([admin.users(), admin.getModels(), admin.health()]);
      setUsers(u);
      setModels(m);
      setHealth(h);
    } catch (err) {
      setError(err.message);
    }
  };

  const handleCreateUser = async (e) => {
    e.preventDefault();
    setLoading(true);
    setProgress(30);
    setProgressMsg('Creating user...');
    setError('');
    try {
      await admin.createUser(newUser);
      setProgress(100);
      setProgressMsg('User created');
      setSuccess(`User ${newUser.username} created (must change password on first login)`);
      setNewUser({ username: '', password: '', role: 'user' });
      await loadAll();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
      setTimeout(() => { setProgress(0); setProgressMsg(''); }, 1500);
    }
  };

  const handleDeactivate = async (id) => {
    setLoading(true);
    setProgress(50);
    setProgressMsg('Deactivating user...');
    try {
      await admin.deactivateUser(id);
      setSuccess('User deactivated');
      await loadAll();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
      setProgress(100);
      setTimeout(() => { setProgress(0); setProgressMsg(''); }, 1000);
    }
  };

  const handleModelChange = async (model) => {
    setLoading(true);
    setProgress(40);
    setProgressMsg('Updating model...');
    setError('');
    try {
      const result = await admin.setModel(model);
      setModels(result);
      setSuccess(`Active model set to ${model}`);
      setProgress(100);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
      setTimeout(() => { setProgress(0); setProgressMsg(''); }, 1500);
    }
  };

  return (
    <div className="admin-panel">
      <ProgressBar progress={progress} message={progressMsg} visible={loading} />
      {error && <div className="error-message">{error}</div>}
      {success && <div className="success-message">{success}</div>}

      <div className="admin-section">
        <h2>AskNexa System Health</h2>
        {health && (
          <div className="card" style={{ fontSize: '0.85rem' }}>
            <p>Version: {health.asknexa_version}</p>
            <p>Ollama: {health.ollama_reachable ? 'Connected' : 'Not reachable'}</p>
            <p>Ollama URL: {health.ollama_url}</p>
            <p>Default Model: {health.default_model}</p>
          </div>
        )}
      </div>

      <div className="admin-section">
        <h2>LLM Model Selection</h2>
        <div className="form-group" style={{ maxWidth: '400px' }}>
          <label>Active Model</label>
          <select
            value={models.active_llm_model}
            onChange={(e) => handleModelChange(e.target.value)}
            disabled={loading}
          >
            {models.available_models.map((m) => (
              <option key={m} value={m}>{m}</option>
            ))}
          </select>
        </div>
      </div>

      <div className="admin-section">
        <h2>User Management</h2>
        <form onSubmit={handleCreateUser} className="inline-form" style={{ marginBottom: '1.5rem' }}>
          <div className="form-group">
            <label>Username</label>
            <input value={newUser.username} onChange={(e) => setNewUser({ ...newUser, username: e.target.value })} required />
          </div>
          <div className="form-group">
            <label>Password</label>
            <input type="password" value={newUser.password} onChange={(e) => setNewUser({ ...newUser, password: e.target.value })} required minLength={8} />
          </div>
          <div className="form-group">
            <label>Role</label>
            <select value={newUser.role} onChange={(e) => setNewUser({ ...newUser, role: e.target.value })}>
              <option value="user">User</option>
              <option value="admin">Admin</option>
            </select>
          </div>
          <button type="submit" className="btn-primary" disabled={loading}>Add User</button>
        </form>

        <table className="table">
          <thead>
            <tr>
              <th>Username</th>
              <th>Role</th>
              <th>Status</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {users.map((u) => (
              <tr key={u.id}>
                <td>{u.username}</td>
                <td><span className={`badge badge-${u.role}`}>{u.role}</span></td>
                <td>{u.is_active ? 'Active' : 'Inactive'}{u.must_change_password ? ' (pwd change required)' : ''}</td>
                <td>
                  {u.is_active && (
                    <button className="btn-danger" style={{ padding: '0.3rem 0.6rem', fontSize: '0.75rem' }} onClick={() => handleDeactivate(u.id)} disabled={loading}>
                      Deactivate
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
