import { RotateCcw, TerminalSquare } from 'lucide-react';
import { StatusBadge } from '../ui/StatusBadge';
import './Header.css';

/**
 * Frosted top studio header displaying branding, optional New Photo action,
 * phase indicator, and live backend API health status.
 */
export function Header({
  backendStatus,
  backendVersion,
  onRetryStatus,
  hasImage = false,
  onResetWorkspace,
  onNavigateHome,
}) {
  const handleBrandClick = (event) => {
    if (onNavigateHome) {
      event.preventDefault();
      onNavigateHome();
    }
  };

  return (
    <header className="site-header">
      <div className="container site-header__inner">
        <a
          href="/"
          className="brand"
          onClick={handleBrandClick}
          aria-label="ASCII Portrait Generator home"
        >
          <span className="brand__icon-wrap" aria-hidden="true">
            <TerminalSquare size={19} strokeWidth={2.1} />
          </span>
          <span className="brand__text">
            <span className="brand__name">ASCII Portrait</span>
            <span className="brand__tag">Studio</span>
          </span>
        </a>

        <div className="site-header__meta">
          {hasImage && onResetWorkspace && (
            <button
              type="button"
              className="header-reset-btn"
              onClick={onResetWorkspace}
              title="Close current portrait and upload another"
            >
              <RotateCcw size={13} aria-hidden="true" />
              <span>New Photo</span>
            </button>
          )}
          <span className="phase-pill">v1.0 · Studio</span>
          <StatusBadge
            status={backendStatus}
            version={backendVersion}
            onRetry={onRetryStatus}
          />
        </div>
      </div>
    </header>
  );
}
