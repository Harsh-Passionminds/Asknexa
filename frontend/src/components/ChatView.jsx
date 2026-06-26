/**
 * AskNexa chat interface component
 */
import { useState, useRef, useEffect } from 'react';
import { chat, documents, isAdmin } from '../api';
import ProgressBar from './ProgressBar';

function ThinkingMessage({ steps, current }) {
  return (
    <div className="message assistant thinking">
      <div className="thinking-title">Working on your answer…</div>
      <ul className="thinking-steps">
        {(steps || []).map((step, index) => (
          <li key={`${step}-${index}`} className="done">
            {step}
          </li>
        ))}
        {current ? <li className="active">{current}</li> : null}
      </ul>
    </div>
  );
}

export default function ChatView({ sessionId, onSessionChange }) {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [progressMsg, setProgressMsg] = useState('');
  const [error, setError] = useState('');
  const [useRag, setUseRag] = useState(true);
  const [includeSuggested, setIncludeSuggested] = useState(true);
  const [showSources, setShowSources] = useState(true);
  const [indexedDocs, setIndexedDocs] = useState([]);
  const [selectedDocIds, setSelectedDocIds] = useState(new Set());
  const [thinking, setThinking] = useState(null);
  const bottomRef = useRef(null);

  useEffect(() => {
    if (sessionId) {
      loadMessages(sessionId);
    } else {
      setMessages([]);
    }
  }, [sessionId]);

  useEffect(() => {
    loadIndexedDocs();
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, thinking]);

  const loadIndexedDocs = async () => {
    try {
      const docs = (await documents.list()).filter(
        (d) => d.status === 'indexed' && d.chunk_count > 0,
      );
      setIndexedDocs(docs);
      setSelectedDocIds(new Set(docs.map((d) => d.id)));
    } catch {
      setIndexedDocs([]);
      setSelectedDocIds(new Set());
    }
  };

  const loadMessages = async (id) => {
    try {
      const msgs = await chat.messages(id);
      setMessages(msgs);
    } catch (err) {
      setError(isAdmin() ? err.message : 'Failed to load chat');
    }
  };

  const toggleDocSelection = (docId) => {
    setSelectedDocIds((prev) => {
      const next = new Set(prev);
      if (next.has(docId)) next.delete(docId);
      else next.add(docId);
      return next;
    });
  };

  const getDocumentIdsPayload = () => {
    if (!useRag || !indexedDocs.length) return null;
    if (!selectedDocIds.size) return [];
    if (selectedDocIds.size === indexedDocs.length) return null;
    return [...selectedDocIds];
  };

  const handleSend = async () => {
    if (!input.trim() || loading) return;

    const documentIds = getDocumentIdsPayload();
    if (useRag && documentIds && documentIds.length === 0) {
      setError('Select at least one document, or turn off document context.');
      return;
    }

    const userMessage = input.trim();
    setInput('');
    setLoading(true);
    setError('');
    setProgress(5);
    setProgressMsg('Reading your question…');
    setThinking({ steps: [], current: 'Reading your question…' });

    const tempUser = { role: 'user', content: userMessage, id: Date.now() };
    setMessages((prev) => [...prev, tempUser]);

    try {
      const progressData = await chat.send(userMessage, sessionId, useRag, documentIds, {
        includeSuggestedContent: includeSuggested,
        showSources,
        onProgress: (data) => {
          setProgress(data.progress);
          setProgressMsg(data.message);
          setThinking({ steps: data.steps || [], current: data.message });
        },
      });

      setThinking(null);

      if (!progressData.success) {
        throw new Error(progressData.error || 'Failed to get response');
      }

      const result = progressData.result;
      setProgress(100);
      setProgressMsg('Done');

      if (!sessionId) {
        onSessionChange(result.session_id);
      }

      setMessages((prev) => [
        ...prev.filter((m) => m.id !== tempUser.id),
        result.message,
        result.assistant_message,
      ]);
    } catch (err) {
      setThinking(null);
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
        {messages.length === 0 && !thinking && (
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
        {thinking ? <ThinkingMessage steps={thinking.steps} current={thinking.current} /> : null}
        <div ref={bottomRef} />
      </div>

      <ProgressBar progress={progress} message={progressMsg} visible={loading} />
      {error && <div className="error-message" style={{ padding: '0 1.5rem' }}>{error}</div>}

      <div className="chat-input-area">
        <div className="chat-rag-options">
          <label style={{ display: 'flex', alignItems: 'center', gap: '0.3rem', fontSize: '0.75rem', whiteSpace: 'nowrap' }}>
            <input type="checkbox" checked={useRag} onChange={(e) => setUseRag(e.target.checked)} />
            Use uploaded documents
          </label>
          {useRag && (
            <div className="chat-doc-picker">
              <div className="chat-doc-picker-header">
                <span>Select documents for context</span>
                <div>
                  <button type="button" className="btn-link" onClick={() => setSelectedDocIds(new Set(indexedDocs.map((d) => d.id)))}>
                    All
                  </button>
                  <button type="button" className="btn-link" onClick={() => setSelectedDocIds(new Set())}>
                    None
                  </button>
                </div>
              </div>
              <div className="chat-doc-list">
                {!indexedDocs.length ? (
                  <div className="chat-doc-empty">No indexed documents — upload in Documents tab</div>
                ) : (
                  indexedDocs.map((doc) => (
                    <label key={doc.id} className="chat-doc-item">
                      <input
                        type="checkbox"
                        checked={selectedDocIds.has(doc.id)}
                        onChange={() => toggleDocSelection(doc.id)}
                      />
                      <span title={doc.original_name}>{doc.original_name}</span>
                    </label>
                  ))
                )}
              </div>
            </div>
          )}
          <div className="chat-generation-options">
            <label className="chat-option-item">
              <input
                type="checkbox"
                checked={includeSuggested}
                onChange={(e) => setIncludeSuggested(e.target.checked)}
              />
              Add suggested content (not from document)
            </label>
            <label className="chat-option-item">
              <input type="checkbox" checked={showSources} onChange={(e) => setShowSources(e.target.checked)} />
              Show sources in grounded content
            </label>
          </div>
        </div>
        <div className="chat-input-row">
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
      </div>
    </>
  );
}
