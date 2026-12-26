import { useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  Download,
  FileText,
  Image as ImageIcon,
  X,
} from 'lucide-react';
import { Button } from '../ui/Button';
import { extractApiErrorMessage, isRequestCancelled, requestExportPng } from '../../services/api';
import {
  EXPORT_RESOLUTIONS,
  base64ToPngBlob,
  buildDefaultExportName,
  downloadAsciiText,
  estimateExportDimensions,
  sanitizeFilenameStem,
  triggerBlobDownload,
} from '../../utils/exportHelpers';
import { formatFileSize } from '../../utils/fileValidation';
import './ExportModal.css';

/**
 * Clean modal for exporting the currently generated ASCII portrait as a
 * scaled high-resolution PNG or UTF-8 plain-text TXT file without re-converting.
 */
export function ExportModal({ isOpen, onClose, result, originalFilename }) {
  const [format, setFormat] = useState('png');
  const [scale, setScale] = useState(2);
  const [filenameStem, setFilenameStem] = useState('');
  const [isExporting, setIsExporting] = useState(false);
  const [exportError, setExportError] = useState(null);
  const [exportSuccess, setExportSuccess] = useState(null);

  const abortRef = useRef(null);
  const nameInputRef = useRef(null);

  const meta = result?.metadata;

  // Initialize sensible default filename whenever the modal opens or format/scale changes
  // (only resets when opening fresh).
  useEffect(() => {
    let focusTimer = null;
    if (isOpen) {
      setExportError(null);
      setExportSuccess(null);
      setFilenameStem(buildDefaultExportName(originalFilename, 'png', 2));
      setFormat('png');
      setScale(2);
      focusTimer = setTimeout(() => nameInputRef.current?.focus(), 40);
    } else {
      abortRef.current?.abort();
      abortRef.current = null;
      setIsExporting(false);
    }
    return () => {
      if (focusTimer) clearTimeout(focusTimer);
    };
  }, [isOpen, originalFilename]);

  // Close cleanly on Escape when not exporting.
  useEffect(() => {
    if (!isOpen) return;
    const handleKeyDown = (event) => {
      if (event.key === 'Escape' && !isExporting) {
        onClose();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, isExporting, onClose]);

  const handleFormatChange = (nextFormat) => {
    setFormat(nextFormat);
    setExportError(null);
    setExportSuccess(null);
    const defaultPrev = buildDefaultExportName(originalFilename, format, scale);
    if (!filenameStem.trim() || filenameStem === defaultPrev) {
      setFilenameStem(buildDefaultExportName(originalFilename, nextFormat, scale));
    }
  };

  const handleScaleChange = (nextScale) => {
    setScale(nextScale);
    setExportError(null);
    setExportSuccess(null);
    const defaultPrev = buildDefaultExportName(originalFilename, format, scale);
    if (!filenameStem.trim() || filenameStem === defaultPrev) {
      setFilenameStem(buildDefaultExportName(originalFilename, format, nextScale));
    }
  };

  const resolutionEstimates = useMemo(
    () =>
      EXPORT_RESOLUTIONS.map((preset) => ({
        ...preset,
        estimate: estimateExportDimensions(meta, preset.scale),
      })),
    [meta],
  );

  const selectedEstimate = resolutionEstimates.find((item) => item.scale === scale)?.estimate;
  const safeStem = sanitizeFilenameStem(filenameStem, 'ascii-portrait');
  const resolvedFilename = `${safeStem}.${format}`;

  if (!isOpen || !result || !meta) {
    return null;
  }

  const handleDownload = async () => {
    if (isExporting) return;
    setExportError(null);
    setExportSuccess(null);

    if (format === 'txt') {
      try {
        const { filename, bytes } = downloadAsciiText(result.ascii_art, safeStem);
        setExportSuccess(`Downloaded ${filename} (${formatFileSize(bytes)}, UTF-8).`);
      } catch {
        setExportError('Failed to generate the TXT file. Please try again.');
      }
      return;
    }

    // Standard 1x PNG downloads instantaneously from the existing preview payload (0 API calls).
    if (scale === 1) {
      try {
        const blob = base64ToPngBlob(result.image_base64);
        triggerBlobDownload(blob, resolvedFilename);
        setExportSuccess(
          `Downloaded ${resolvedFilename} (${meta.png_width}×${meta.png_height} px, ${formatFileSize(blob.size)}).`,
        );
      } catch {
        setExportError('Failed to prepare the PNG download. Please try again.');
      }
      return;
    }

    if (selectedEstimate?.exceedsLimit) {
      setExportError(
        `Estimated dimensions (${selectedEstimate.width}×${selectedEstimate.height} px) exceed the safe 32 MP export limit. Choose a lower resolution.`,
      );
      return;
    }

    // High (2x) and Ultra (3x) PNGs render directly from the existing ASCII grid on the backend.
    const controller = new AbortController();
    abortRef.current = controller;
    setIsExporting(true);

    try {
      const exported = await requestExportPng(
        {
          ascii_art: result.ascii_art,
          filename: resolvedFilename,
          scale,
          font_size: meta.font_size,
          line_spacing: meta.line_spacing,
          letter_spacing: meta.letter_spacing,
          padding: meta.padding,
          background_color: meta.background_color,
          foreground_color: meta.foreground_color,
        },
        { signal: controller.signal },
      );

      triggerBlobDownload(exported.blob, resolvedFilename);
      const dims =
        exported.width && exported.height
          ? `${exported.width}×${exported.height} px`
          : `${scale}× scale`;
      setExportSuccess(
        `Downloaded ${resolvedFilename} (${dims}, ${formatFileSize(exported.blob.size)}).`,
      );
    } catch (error) {
      if (isRequestCancelled(error)) return;
      setExportError(extractApiErrorMessage(error));
    } finally {
      if (abortRef.current === controller) {
        abortRef.current = null;
        setIsExporting(false);
      }
    }
  };

  return (
    <div
      className="export-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="export-modal-title"
      onClick={(e) => {
        if (e.target === e.currentTarget && !isExporting) {
          onClose();
        }
      }}
    >
      <div className="export-modal">
        <div className="export-modal__header">
          <div>
            <h2 id="export-modal-title" className="export-modal__title">
              Export Portrait
            </h2>
            <p className="export-modal__subtitle">
              Exports the current result without re-running conversion
            </p>
          </div>
          <button
            type="button"
            className="export-modal__close"
            onClick={onClose}
            disabled={isExporting}
            aria-label="Close export dialog"
          >
            <X size={18} aria-hidden="true" />
          </button>
        </div>

        <div className="export-modal__body">
          {/* Format Selection */}
          <div className="export-field">
            <span className="export-field__label">Format</span>
            <div className="export-format-grid" role="radiogroup" aria-label="Export format">
              <button
                type="button"
                role="radio"
                aria-checked={format === 'png'}
                disabled={isExporting}
                onClick={() => handleFormatChange('png')}
                className={`export-format-card ${format === 'png' ? 'export-format-card--active' : ''}`}
              >
                <ImageIcon size={18} aria-hidden="true" />
                <span>
                  <strong>PNG Image</strong>
                  <small>Preserves colors, font &amp; spacing</small>
                </span>
              </button>

              <button
                type="button"
                role="radio"
                aria-checked={format === 'txt'}
                disabled={isExporting}
                onClick={() => handleFormatChange('txt')}
                className={`export-format-card ${format === 'txt' ? 'export-format-card--active' : ''}`}
              >
                <FileText size={18} aria-hidden="true" />
                <span>
                  <strong>TXT Plain Text</strong>
                  <small>UTF-8 exact ASCII character grid</small>
                </span>
              </button>
            </div>
          </div>

          {/* PNG Resolution Options */}
          {format === 'png' && (
            <div className="export-field">
              <span className="export-field__label">Resolution</span>
              <div className="export-res-list" role="radiogroup" aria-label="PNG export resolution">
                {resolutionEstimates.map((item) => {
                  const isSelected = scale === item.scale;
                  const disabled = isExporting || item.estimate.exceedsLimit;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      role="radio"
                      aria-checked={isSelected}
                      disabled={disabled}
                      onClick={() => handleScaleChange(item.scale)}
                      className={`export-res-row ${isSelected ? 'export-res-row--active' : ''}`}
                    >
                      <span className="export-res-row__badge">{item.badge}</span>
                      <span className="export-res-row__copy">
                        <strong>{item.label}</strong>
                        <small>
                          {item.estimate.exceedsLimit
                            ? 'Exceeds safe 32 MP export limit'
                            : item.description}
                        </small>
                      </span>
                      <span className="export-res-row__dims">
                        ~{item.estimate.width}×{item.estimate.height}
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>
          )}

          {/* Filename Customization */}
          <div className="export-field">
            <label htmlFor="export-filename" className="export-field__label">
              File Name
            </label>
            <div className="export-filename-wrap">
              <input
                ref={nameInputRef}
                id="export-filename"
                type="text"
                value={filenameStem}
                disabled={isExporting}
                maxLength={80}
                onChange={(e) => {
                  setFilenameStem(e.target.value);
                  setExportSuccess(null);
                }}
                placeholder="ascii-portrait"
                className="export-filename-input"
              />
              <span className="export-filename-ext">.{format}</span>
            </div>
            <span className="export-field__hint">
              Saves as <code>{resolvedFilename}</code>
              {format === 'png'
                ? ` · ${meta.font_name} · ${meta.background_color.toUpperCase()} / ${meta.foreground_color.toUpperCase()}`
                : ` · ${meta.ascii_width}×${meta.ascii_height} chars · UTF-8`}
            </span>
          </div>

          {exportError && (
            <div className="export-feedback export-feedback--error" role="alert">
              <AlertCircle size={15} aria-hidden="true" />
              <span>{exportError}</span>
            </div>
          )}

          {exportSuccess && (
            <div className="export-feedback export-feedback--success" role="status">
              <CheckCircle2 size={15} aria-hidden="true" />
              <span>{exportSuccess}</span>
            </div>
          )}
        </div>

        <div className="export-modal__footer">
          <Button variant="ghost" size="md" disabled={isExporting} onClick={onClose}>
            Close
          </Button>
          <Button
            variant="primary"
            size="md"
            icon={Download}
            loading={isExporting}
            disabled={format === 'png' && selectedEstimate?.exceedsLimit}
            onClick={handleDownload}
          >
            {isExporting
              ? 'Preparing PNG...'
              : `Download .${format.toUpperCase()}`}
          </Button>
        </div>
      </div>
    </div>
  );
}
