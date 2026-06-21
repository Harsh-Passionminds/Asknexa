/**
 * AskNexa progress bar component for UI operations
 */
export default function ProgressBar({ progress, message, visible }) {
  if (!visible) return null;

  return (
    <div className="progress-container">
      <div className="progress-bar-track">
        <div className="progress-bar-fill" style={{ width: `${progress}%` }} />
      </div>
      {message && <div className="progress-message">{message}</div>}
    </div>
  );
}
