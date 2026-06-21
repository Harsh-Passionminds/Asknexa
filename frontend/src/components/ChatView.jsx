/**
 * AskNexa chat interface component
 */
import { useState, useRef, useEffect } from 'react';
import { chat, isAdmin } from '../api';
import ProgressBar from './ProgressBar';

export default function ChatView({ sessionId, onSessionChange }) {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [progressMsg, setProgressMsg] = useState('');
  const [error, setError] = useState('');
  const [useRag, setUseRag] = useState(true);
  const bottomRef = useRef(null);

  useEffect(() => {
    if (sessionId) {
      loadMessages(sessionId);
    } else {
      setMessages([]);
    }
  }, [sessionId]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const loadMessages = async (id) => {
    try {
      const msgs = await chat.messages(id);
      setMessages(msgs);
    } catch (err) {
      setError(isAdmin() ? err.message : 'Failed to load chat');
    }
  };

  const handleSend = async () => {
    if (!input.trim() || loading) return;

    const userMessage = input.trim();
    setInput('');
    setLoading(true);
    setError('');
    setProgress(20);
    setProgressMsg('Generating response...');

    const tempUser = { role: 'user', content: userMessage, id: Date.now() };
    setMessages((prev) => [...prev, tempUser]);

    try {
      setProgress(50);
      const result = await chat.send(userMessage, sessionId, useRag);
      setProgress(100);
      setProgressMsg('Response received');

      if (!sessionId) {
        onSessionChange(result.session_id);
      }

      setMessages((prev) => [
        ...prev.filter((m) => m.id !== tempUser.id),
        result.message,
        result.assistant_message,
      ]);
    } catch (err) {
      setMessages((prev) => prev.filter((m) => m.id !== tempUser.id));
      setError(isAdmin() ? err.message : 'Failed to get response. Please try again.');
    } finally {
      setLoading(false);
      setTimeout(() => {
        setProgress(0);
        setProgressMsg('');
      }, 1000);
    }
  };

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  return (
    <>
      <div className="chat-area">
        {messages.length === 0 && (
          <div className="empty-state">
            <h3>Welcome to AskNexa</h3>
            <p>Ask questions about your uploaded documents or start a new conversation.</p>
          </div>
        )}
        {messages.map((msg) => (
          <div key={msg.id} className={`message ${msg.role}`}>
            {msg.content}
          </div>
        ))}
        <div ref={bottomRef} />
      </div>

      <ProgressBar progress={progress} message={progressMsg} visible={loading} />
      {error && <div className="error-message" style={{ padding: '0 1.5rem' }}>{error}</div>}

      <div className="chat-input-area">
        <label style={{ display: 'flex', alignItems: 'center', gap: '0.3rem', fontSize: '0.75rem', whiteSpace: 'nowrap' }}>
          <input type="checkbox" checked={useRag} onChange={(e) => setUseRag(e.target.checked)} />
          Use documents
        </label>
        <textarea
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Ask AskNexa anything..."
          rows={1}
          disabled={loading}
        />
        <button className="btn-primary" onClick={handleSend} disabled={loading || !input.trim()}>
          Send
        </button>
      </div>
    </>
  );
}
