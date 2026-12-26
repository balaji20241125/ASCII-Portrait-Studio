import { Layers } from 'lucide-react';
import './Footer.css';

/**
 * Minimal application footer with architecture stack summary.
 */
export function Footer() {
  return (
    <footer className="site-footer">
      <div className="container site-footer__inner">
        <p className="site-footer__brand">
          <Layers size={14} aria-hidden="true" />
          <span>ASCII Portrait Generator</span>
        </p>
        <p className="site-footer__stack">
          React + Vite · FastAPI · Pillow + NumPy
        </p>
      </div>
    </footer>
  );
}
