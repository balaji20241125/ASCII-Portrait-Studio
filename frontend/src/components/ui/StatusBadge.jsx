import { RefreshCw } from 'lucide-react';
import './StatusBadge.css';

const STATUS_LABELS = {
  checking: 'Checking API...',
  online: 'API Connected',
  offline: 'API Offline',
};

/**
 * Displays live backend health connectivity status with click-to-retry.
 */
export function StatusBadge({ status = 'checking', version = null, onRetry }) {
  const label = STATUS_LABELS[status] || STATUS_LABELS.offline;
  const title =
    status === 'online' && version
      ? `FastAPI backend v${version} connected. Click to recheck.`
      : 'Click to recheck backend connection.';

  return (
    <button
      type="button"
      className={`status-badge status-badge--${status}`}
      onClick={onRetry}
      title={title}
      aria-label={`${label}. ${title}`}
    >
      <span className="status-badge__dot" aria-hidden="true" />
      <span className="status-badge__text">{label}</span>
      {status === 'offline' && (
        <RefreshCw size={12} className="status-badge__icon" aria-hidden="true" />
      )}
    </button>
  );
}
