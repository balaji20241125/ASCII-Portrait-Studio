import { memo, useRef } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  Columns2,
  Download,
  FileText,
  Image as ImageIcon,
  Loader2,
  Maximize2,
  RefreshCw,
  Share2,
  SlidersHorizontal,
  Trash2,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import { ComparisonSlider } from './ComparisonSlider';
import { formatFileSize, formatImageType } from '../../utils/fileValidation';
import './OutputPanel.css';

const ZOOM_STEPS = [0.5, 0.75, 1, 1.25, 1.5, 2, 2.5];

const VIEW_MODES = [
  { id: 'side-by-side', label: 'Split', icon: Columns2, title: 'Side-by-side comparison' },
  { id: 'compare', label: 'Compare', icon: SlidersHorizontal, title: 'Interactive split slider' },
  { id: 'png', label: 'PNG', icon: ImageIcon, title: 'Generated ASCII PNG' },
  { id: 'text', label: 'Text', icon: FileText, title: 'Raw ASCII text' },
];

/**
 * Primary editing canvas supporting side-by-side view, interactive before/after
 * comparison slider, zoomed PNG preview, ASCII text output, and non-destructive
 * processing overlays. Download & cloud sharing are intentionally deferred.
 */
export const OutputPanel = memo(function OutputPanel({
  file,
  originalUrl,
  result,
  isConverting,
  error,
  viewMode,
  onViewModeChange,
  zoom,
  onZoomChange,
  onReplaceFile,
  onRemoveFile,
  onOpenExport,
  onOpenShare,
}) {
  const replaceInputRef = useRef(null);
  const meta = result?.metadata;

  const canZoom = Boolean(result || originalUrl) && viewMode !== 'text';

  const handleZoomOut = () => {
    const next = [...ZOOM_STEPS].reverse().find((step) => step < zoom - 0.01);
    onZoomChange(next ?? ZOOM_STEPS[0]);
  };

  const handleZoomIn = () => {
    const next = ZOOM_STEPS.find((step) => step > zoom + 0.01);
    onZoomChange(next ?? ZOOM_STEPS[ZOOM_STEPS.length - 1]);
  };

  const handleFit = () => {
    onZoomChange(1);
  };

  const handleReplaceChange = (event) => {
    const nextFile = event.target.files?.[0];
    if (nextFile) {
      onReplaceFile(nextFile);
    }
    event.target.value = '';
  };

  return (
    <section className="canvas-panel" aria-label="Portrait editor canvas">
      {/* Top Studio Toolbar */}
      <div className="canvas-toolbar">
        <div className="canvas-toolbar__group" role="tablist" aria-label="Canvas view mode">
          {VIEW_MODES.map(({ id, label, icon: Icon, title }) => {
            const disabled = !result && (id === 'compare' || id === 'png' || id === 'text');
            const active = viewMode === id;
            return (
              <button
                key={id}
                type="button"
                role="tab"
                title={disabled ? 'Generate ASCII first to unlock this view' : title}
                aria-selected={active}
                disabled={disabled}
                onClick={() => onViewModeChange(id)}
                className={`toolbar-tab ${active ? 'toolbar-tab--active' : ''}`}
              >
                <Icon size={14} aria-hidden="true" />
                <span>{label}</span>
              </button>
            );
          })}
        </div>

        <div className="canvas-toolbar__controls">
          <div className="zoom-bar" aria-label="Preview zoom controls">
            <button
              type="button"
              className="zoom-btn"
              onClick={handleZoomOut}
              disabled={!canZoom || zoom <= ZOOM_STEPS[0]}
              title="Zoom out"
              aria-label="Zoom out"
            >
              <ZoomOut size={14} aria-hidden="true" />
            </button>
            <span className="zoom-readout" aria-live="polite">
              {Math.round(zoom * 100)}%
            </span>
            <button
              type="button"
              className="zoom-btn"
              onClick={handleZoomIn}
              disabled={!canZoom || zoom >= ZOOM_STEPS[ZOOM_STEPS.length - 1]}
              title="Zoom in"
              aria-label="Zoom in"
            >
              <ZoomIn size={14} aria-hidden="true" />
            </button>
            <button
              type="button"
              className="zoom-btn zoom-btn--fit"
              onClick={handleFit}
              disabled={!canZoom || zoom === 1}
              title="Fit to screen"
              aria-label="Fit preview to screen"
            >
              <Maximize2 size={13} aria-hidden="true" />
              <span>Fit</span>
            </button>
          </div>

          <input
            ref={replaceInputRef}
            type="file"
            accept="image/jpeg,image/png,image/webp,.jpg,.jpeg,.png,.webp"
            className="sr-only"
            onChange={handleReplaceChange}
            aria-hidden="true"
            tabIndex={-1}
          />
          <div className="canvas-file-actions">
            <button
              type="button"
              className="share-trigger-btn"
              onClick={onOpenShare}
              disabled={!result || isConverting}
              title={result ? 'Share public link to this ASCII portrait' : 'Generate ASCII first to share'}
              aria-label="Share portrait"
            >
              <Share2 size={14} aria-hidden="true" />
              <span>Share</span>
            </button>
            <button
              type="button"
              className="export-trigger-btn"
              onClick={onOpenExport}
              disabled={!result || isConverting}
              title={result ? 'Export PNG or TXT portrait' : 'Generate ASCII first to export'}
              aria-label="Export portrait"
            >
              <Download size={14} aria-hidden="true" />
              <span>Export</span>
            </button>
            <button
              type="button"
              className="icon-action"
              onClick={() => replaceInputRef.current?.click()}
              title="Replace source image"
              aria-label="Replace source image"
            >
              <RefreshCw size={14} aria-hidden="true" />
            </button>
            <button
              type="button"
              className="icon-action icon-action--danger"
              onClick={onRemoveFile}
              title="Remove image and reset workspace"
              aria-label="Remove image and reset workspace"
            >
              <Trash2 size={14} aria-hidden="true" />
            </button>
          </div>
        </div>
      </div>

      {/* Feedback Banners */}
      {error && (
        <div className="canvas-banner canvas-banner--error" role="alert">
          <AlertCircle size={15} aria-hidden="true" />
          <span>{error}</span>
        </div>
      )}

      {result && !error && !isConverting && (
        <div className="canvas-banner canvas-banner--success" role="status">
          <CheckCircle2 size={15} aria-hidden="true" />
          <span>
            <strong>{meta.ascii_width}×{meta.ascii_height}</strong> chars ·{' '}
            {meta.png_width}×{meta.png_height} px PNG · {meta.ramp_name} ({meta.detail_level}) ·{' '}
            {meta.processing_time_ms} ms
          </span>
        </div>
      )}

      {/* Main Viewport Stage */}
      <div className="canvas-viewport">
        {/* Non-destructive overlay preserves prior preview while regenerating */}
        {isConverting && (
          <div className="canvas-overlay" role="status" aria-live="polite">
            <div className="canvas-overlay__pill">
              <Loader2 size={18} className="canvas-overlay__spinner" aria-hidden="true" />
              <div>
                <p className="canvas-overlay__title">
                  {result ? 'Regenerating portrait...' : 'Rendering ASCII portrait...'}
                </p>
                <p className="canvas-overlay__sub">
                  Processing with FastAPI · Pillow · NumPy
                </p>
              </div>
            </div>
          </div>
        )}

        <div
          className={`canvas-content ${isConverting && result ? 'canvas-content--blur' : ''}`}
        >
          {viewMode === 'side-by-side' && (
            <div className="side-by-side-grid">
              <figure className="art-frame">
                <figcaption className="art-frame__cap">
                  <span className="art-frame__label">Original</span>
                  <span className="art-frame__meta">
                    {formatImageType(file.type, file.name)} · {formatFileSize(file.size)}
                  </span>
                </figcaption>
                <div className="art-frame__stage">
                  <img
                    src={originalUrl}
                    alt={`Original portrait: ${file.name}`}
                    className="art-frame__img"
                    style={{ transform: `scale(${zoom})`, transformOrigin: 'center center' }}
                  />
                </div>
              </figure>

              <figure className="art-frame">
                <figcaption className="art-frame__cap">
                  <span className="art-frame__label art-frame__label--accent">
                    ASCII Portrait
                  </span>
                  <span className="art-frame__meta">
                    {meta ? `${meta.png_width}×${meta.png_height} px` : 'Awaiting render'}
                  </span>
                </figcaption>
                <div className="art-frame__stage art-frame__stage--output">
                  {result ? (
                    <img
                      src={result.image_data_url}
                      alt={`Generated ASCII portrait (${meta.png_width} by ${meta.png_height} pixels)`}
                      className="art-frame__img"
                      style={{ transform: `scale(${zoom})`, transformOrigin: 'center center' }}
                    />
                  ) : (
                    <div className="art-placeholder">
                      <span className="art-placeholder__glyph" aria-hidden="true">
                        @#*+=-:.
                      </span>
                      <p className="art-placeholder__title">Ready to generate</p>
                      <p className="art-placeholder__sub">
                        Pick a preset in the Studio Inspector and click{' '}
                        <strong>Generate ASCII</strong>.
                      </p>
                    </div>
                  )}
                </div>
              </figure>
            </div>
          )}

          {viewMode === 'compare' && result && (
            <ComparisonSlider
              originalUrl={originalUrl}
              generatedUrl={result.image_data_url}
              originalAlt={`Original portrait: ${file.name}`}
              generatedAlt="Generated ASCII portrait PNG"
              zoom={zoom}
            />
          )}

          {viewMode === 'png' && result && (
            <div className="single-png-stage">
              <img
                src={result.image_data_url}
                alt={`Generated ASCII portrait PNG (${meta.png_width} by ${meta.png_height} pixels)`}
                className="single-png-img"
                style={{ transform: `scale(${zoom})`, transformOrigin: 'center center' }}
              />
            </div>
          )}

          {viewMode === 'text' && result && (
            <div
              className="single-text-stage"
              style={{ backgroundColor: meta.background_color }}
            >
              <pre
                className="single-ascii-pre"
                style={{ color: meta.foreground_color }}
                tabIndex={0}
                aria-label="Generated ASCII art text"
              >
                {result.ascii_art}
              </pre>
            </div>
          )}
        </div>
      </div>

      {/* Subtle Bottom File Strip */}
      <div className="canvas-footer">
        <span className="canvas-footer__file" title={file.name}>
          {file.name}
        </span>
        <span className="canvas-footer__meta">
          {meta
            ? `Font: ${meta.font_name} (${meta.font_size} px) · Aspect ratio preserved`
            : 'Original and generated previews stay preserved separately'}
        </span>
      </div>
    </section>
  );
});
