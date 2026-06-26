/**
 * AskNexa document management component
 */
import { useState, useEffect, useRef } from 'react';
import { documents, trackProgress, isAdmin, getUser } from '../api';
import ProgressBar from './ProgressBar';

export default function DocumentManager() {
  const [docs, setDocs] = useState([]);
  const [loading, setLoading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [progressMsg, setProgressMsg] = useState('');
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const fileRef = useRef(null);

  useEffect(() => {
    loadDocs();
  }, []);

  const loadDocs = async () => {
    try {
      const currentUser = getUser();
      const list = await documents.list();
      const owned = currentUser ? list.filter((d) => d.uploaded_by === currentUser.id) : list;
      setDocs(owned);
    } catch (err) {
      setError(isAdmin() ? err.message : 'Failed to load documents');
    }
  };

  const handleUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;

    setLoading(true);
    setError('');
    setSuccess('');
    setProgress(5);
    setProgressMsg('Uploading document...');

    try {
      const result = await documents.upload(file);
      setProgress(10);
      setProgressMsg('Processing document...');

      await trackProgress(result.operation_id, (data) => {
        setProgress(data.progress);
        setProgressMsg(data.message);
        if (data.done) {
          if (data.success) {
            setSuccess('Document processed successfully');
          } else {
            setError(isAdmin() ? (data.error || 'Processing failed') : 'Document processing failed');
          }
        }
      });

      await loadDocs();
    } catch (err) {
      setError(isAdmin() ? err.message : 'Upload failed');
    } finally {
      setLoading(false);
      if (fileRef.current) fileRef.current.value = '';
      setTimeout(() => {
        setProgress(0);
        setProgressMsg('');
      }, 2000);
    }
  };

  const handleReindex = async (doc) => {
    setLoading(true);
    setError('');
    setSuccess('');
    setProgress(5);
    setProgressMsg(`Re-indexing ${doc.original_name}...`);

    try {
      const result = await documents.reindex(doc.id);
      await trackProgress(result.operation_id, (data) => {
        setProgress(data.progress);
        setProgressMsg(data.message);
        if (data.done) {
          if (data.success) {
            setSuccess(`${doc.original_name} re-indexed successfully`);
          } else {
            setError(isAdmin() ? (data.error || 'Re-indexing failed') : 'Document re-indexing failed');
          }
        }
      });
      await loadDocs();
    } catch (err) {
      setError(isAdmin() ? err.message : 'Re-index failed');
    } finally {
      setLoading(false);
      setTimeout(() => {
        setProgress(0);
        setProgressMsg('');
      }, 2000);
    }
  };

  const handleDelete = async (id) => {
    setLoading(true);
    setProgress(50);
    setProgressMsg('Deleting document...');
    setError('');
    try {
      await documents.delete(id);
      setProgress(100);
      setProgressMsg('Document deleted');
      setSuccess('Document removed');
      await loadDocs();
    } catch (err) {
      setError(isAdmin() ? err.message : 'Delete failed');
    } finally {
      setLoading(false);
      setTimeout(() => {
        setProgress(0);
        setProgressMsg('');
      }, 1000);
    }
  };

  return (
    <div className="admin-panel">
      <div className="admin-section">
        <h2>AskNexa Documents</h2>
        <p style={{ fontSize: '0.85rem', color: 'var(--asknexa-text-muted)', marginBottom: '1rem' }}>
          Upload PDF, DOCX, TXT, XLSX, or CSV files for RAG-powered chat.
        </p>

        <input
          ref={fileRef}
          type="file"
          accept=".pdf,.docx,.txt,.xlsx,.csv"
          onChange={handleUpload}
          disabled={loading}
          style={{ marginBottom: '1rem' }}
        />

        <ProgressBar progress={progress} message={progressMsg} visible={loading || progress > 0} />
        {error && <div className="error-message">{error}</div>}
        {success && <div className="success-message">{success}</div>}

        <ul className="doc-list">
          {docs.map((doc) => (
            <li key={doc.id} className="doc-item">
              <div>
                <strong>{doc.original_name}</strong>
                <span className={`doc-status ${doc.status}`} style={{ marginLeft: '0.5rem' }}>
                  {doc.status}
                </span>
                {doc.chunk_count > 0 && (
                  <span style={{ fontSize: '0.75rem', color: 'var(--asknexa-text-muted)', marginLeft: '0.5rem' }}>
                    {doc.chunk_count} chunks
                  </span>
                )}
              </div>
              <div className="doc-item-actions">
                <button
                  className="btn-secondary"
                  onClick={() => handleReindex(doc)}
                  disabled={loading || doc.status === 'processing'}
                  style={{ padding: '0.3rem 0.6rem', fontSize: '0.75rem' }}
                >
                  Re-index
                </button>
                <button className="btn-danger" onClick={() => handleDelete(doc.id)} disabled={loading} style={{ padding: '0.3rem 0.6rem', fontSize: '0.75rem' }}>
                  Delete
                </button>
              </div>
            </li>
          ))}
        </ul>
        {docs.length === 0 && (
          <div className="empty-state">
            <p>No documents uploaded yet.</p>
          </div>
        )}
      </div>
    </div>
  );
}
