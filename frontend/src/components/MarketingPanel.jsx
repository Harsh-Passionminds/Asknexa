/**
 * AskNexa marketing content generation panel
 */
import { useState, useEffect } from 'react';
import { chat, isAdmin } from '../api';
import ProgressBar from './ProgressBar';

export default function MarketingPanel({ sessionId, onSessionChange, onResult }) {
  const [templates, setTemplates] = useState([]);
  const [selectedTemplate, setSelectedTemplate] = useState('');
  const [topic, setTopic] = useState('');
  const [additionalContext, setAdditionalContext] = useState('');
  const [loading, setLoading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [progressMsg, setProgressMsg] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    chat.templates().then(setTemplates).catch(() => {});
  }, []);

  const handleGenerate = async () => {
    if (!selectedTemplate || !topic.trim()) return;

    setLoading(true);
    setError('');
    setProgress(20);
    setProgressMsg('Generating marketing content...');

    try {
      setProgress(50);
      const result = await chat.generateMarketing({
        template_type: selectedTemplate,
        topic: topic.trim(),
        session_id: sessionId,
        additional_context: additionalContext,
      });

      setProgress(100);
      setProgressMsg('Content generated');

      if (!sessionId) {
        onSessionChange(result.session_id);
      }
      onResult(result.assistant_message);
    } catch (err) {
      setError(isAdmin() ? err.message : 'Content generation failed');
    } finally {
      setLoading(false);
      setTimeout(() => {
        setProgress(0);
        setProgressMsg('');
      }, 1500);
    }
  };

  return (
    <div className="admin-panel">
      <div className="admin-section">
        <h2>AskNexa Marketing Generator</h2>
        <p style={{ fontSize: '0.85rem', color: 'var(--asknexa-text-muted)', marginBottom: '1rem' }}>
          Generate LinkedIn posts, brochures, flyers, website content, and more using your documents.
        </p>

        <div className="marketing-grid">
          {templates.map((t) => (
            <div
              key={t.id}
              className={`template-card ${selectedTemplate === t.id ? 'selected' : ''}`}
              onClick={() => setSelectedTemplate(t.id)}
            >
              <h4>{t.name}</h4>
              <p>{t.description}</p>
            </div>
          ))}
        </div>

        <div className="form-group">
          <label>Topic / Product / Campaign</label>
          <input value={topic} onChange={(e) => setTopic(e.target.value)} placeholder="e.g. New product launch Q3 2026" />
        </div>

        <div className="form-group">
          <label>Additional Instructions (optional)</label>
          <textarea
            value={additionalContext}
            onChange={(e) => setAdditionalContext(e.target.value)}
            rows={3}
            placeholder="Tone, audience, specific requirements..."
          />
        </div>

        <ProgressBar progress={progress} message={progressMsg} visible={loading} />
        {error && <div className="error-message">{error}</div>}

        <button
          className="btn-primary"
          onClick={handleGenerate}
          disabled={loading || !selectedTemplate || !topic.trim()}
        >
          {loading ? 'Generating...' : 'Generate Content'}
        </button>
      </div>
    </div>
  );
}
