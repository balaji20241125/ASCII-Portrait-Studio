import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertCircle,
  ArrowLeft,
  Check,
  CheckCircle2,
  Copy,
  Download,
  FileText,
  Image as ImageIcon,
  KeyRound,
  Loader2,
  Trash2,
} from 'lucide-react';
import { Button } from '../ui/Button';
import {
  deletePublicShare,
  extractApiErrorMessage,
  fetchPublicShare,
  isRequestCancelled,
} from '../../services/api';
import {
  downloadAsciiText,
  sanitizeFilenameStem,
  triggerBlobDownload,
} from '../../utils/exportHelpers';
import { formatFileSize } from '../../utils/fileValidation';
import {
  buildShareUrl,
  copyToClipboard,
  getSavedDeleteToken,
  removeSavedDeleteToken,
} from '../../utils/shareHelpers';
import './SharePage.css';

/**
 * Public view page for /share/{shareId} displaying the shared ASCII PNG artwork,
 * optional plain-text grid, download options, copy-link, and token-authorized deletion.
 */
export function SharePage({ shareId, onNavigateHome }) {
  const [share, setShare] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [viewTab, setViewTab] = useState('png');

  const [copied, setCopied] = useState(false);
  const [actionMessage, setActionMessage] = useState(null);
  const [actionError, setActionError] = useState(null);

  const [showDeletePanel, setShowDeletePanel] = useState(false);
  const [deleteTokenInput, setDeleteTokenInput] = useState('');
  const [isDeleting, setIsDeleting] = useState(false);
  const [deleted, setDeleted] = useState(false);
  const [isDownloadingPng, setIsDownloadingPng] = useState(false);

  const copyTimerRef = useRef(null);
  const downloadAbortRef = useRef(null);

  useEffect(() => {
    return () => {
      if (copyTimerRef.current) clearTimeout(copyTimerRef.current);
      downloadAbortRef.current?.abort();
    };
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    setDeleted(false);
    setShowDeletePanel(false);
    setDeleteTokenInput(getSavedDeleteToken(shareId));

    fetchPublicShare(shareId, { signal: controller.signal })
      .then((data) => {
        setShare(data);
        setViewTab('png');
      })
      .catch((err) => {
        if (isRequestCancelled(err)) return;
        setError(extractApiErrorMessage(err));
      })
      .finally(() => {
        setLoading(false);
      });

    return () => controller.abort();
  }, [shareId]);

  const handleCopyLink = useCallback(async () => {
    setActionError(null);
    try {
      await copyToClipboard(buildShareUrl(shareId));
      setCopied(true);
      setActionMessage('Share link copied to clipboard.');
      if (copyTimerRef.current) clearTimeout(copyTimerRef.current);
      copyTimerRef.current = setTimeout(() => setCopied(false), 2200);
    } catch {
      setActionError('Could not copy link automatically. Copy the URL from your browser bar.');
    }
  }, [shareId]);

  const handleDownloadPng = useCallback(async () => {
    if (!share || isDownloadingPng) return;
    setActionError(null);
    setIsDownloadingPng(true);
    const stem = sanitizeFilenameStem(share.title || share.original_filename, 'ascii-portrait');
    downloadAbortRef.current?.abort();
    const controller = new AbortController();
    downloadAbortRef.current = controller;
    try {
      const resp = await fetch(share.image_url, { signal: controller.signal });
      if (!resp.ok) throw new Error('Failed to fetch PNG image.');
      const blob = await resp.blob();
      triggerBlobDownload(blob, `${stem}.png`);
      setActionMessage(`Downloaded ${stem}.png.`);
    } catch (err) {
      if (err?.name === 'AbortError') return;
      setActionError('Could not download the PNG file directly. Try opening the image in a new tab.');
    } finally {
      if (downloadAbortRef.current === controller) {
        downloadAbortRef.current = null;
        setIsDownloadingPng(false);
      }
    }
  }, [share, isDownloadingPng]);

  const handleDownloadTxt = useCallback(() => {
    if (!share?.ascii_art) return;
    setActionError(null);
    const stem = sanitizeFilenameStem(share.title || share.original_filename, 'ascii-portrait');
    const { filename } = downloadAsciiText(share.ascii_art, stem);
    setActionMessage(`Downloaded ${filename} (UTF-8).`);
  }, [share]);

  const handleDelete = useCallback(async () => {
    const token = deleteTokenInput.trim();
    if (!token) {
      setActionError('Please enter your creator deletion token.');
      return;
    }

    setActionError(null);
    setActionMessage(null);
    setIsDeleting(true);
    try {
      await deletePublicShare(shareId, token);
      removeSavedDeleteToken(shareId);
      setDeleted(true);
      setShare(null);
      setShowDeletePanel(false);
    } catch (err) {
      setActionError(extractApiErrorMessage(err));
    } finally {
      setIsDeleting(false);
    }
  }, [shareId, deleteTokenInput]);

  const hasSavedToken = useMemo(
    () => Boolean(!deleted && getSavedDeleteToken(shareId)),
    [shareId, deleted],
  );

  if (loading) {
    return (
      <section className="share-state-card" role="status">
        <Loader2 size={30} className="share-state-card__spinner" aria-hidden="true" />
        <p className="share-state-card__title">Loading shared portrait...</p>
      </section>
    );
  }

  if (deleted) {
    return (
      <section className="share-state-card" role="status">
        <CheckCircle2 size={36} className="share-state-card__success" aria-hidden="true" />
        <h1 className="share-state-card__title">Shared portrait deleted</h1>
        <p className="share-state-card__sub">
          This portrait and its public link have been removed from cloud storage.
        </p>
        <Button variant="primary" size="md" icon={ArrowLeft} onClick={onNavigateHome}>
          Create a New Portrait
        </Button>
      </section>
    );
  }

  if (error || !share) {
    return (
      <section className="share-state-card" role="alert">
        <AlertCircle size={36} className="share-state-card__error" aria-hidden="true" />
        <h1 className="share-state-card__title">Portrait not available</h1>
        <p className="share-state-card__sub">
          {error || 'This shared portrait could not be found or may have been deleted.'}
        </p>
        <Button variant="primary" size="md" icon={ArrowLeft} onClick={onNavigateHome}>
          Back to Studio
        </Button>
      </section>
    );
  }

  const meta = share.metadata || {};
  const createdLabel = share.created_at
    ? new Date(share.created_at).toLocaleDateString(undefined, {
        year: 'numeric',
        month: 'short',
        day: 'numeric',
      })
    : '';

  return (
    <section className="share-page">
      <div className="share-page__top-bar">
        <button type="button" className="share-back-link" onClick={onNavigateHome}>
          <ArrowLeft size={15} aria-hidden="true" />
          <span>Back to Studio</span>
        </button>

        <div className="share-page__actions">
          <Button
            variant="secondary"
            size="sm"
            icon={copied ? Check : Copy}
            onClick={handleCopyLink}
          >
            {copied ? 'Copied' : 'Copy Link'}
          </Button>
          <Button
            variant="primary"
            size="sm"
            icon={Download}
            loading={isDownloadingPng}
            onClick={handleDownloadPng}
          >
            PNG
          </Button>
          {share.ascii_art && (
            <Button
              variant="secondary"
              size="sm"
              icon={FileText}
              onClick={handleDownloadTxt}
            >
              TXT
            </Button>
          )}
        </div>
      </div>

      {actionMessage && (
        <div className="canvas-banner canvas-banner--success share-banner" role="status">
          <CheckCircle2 size={15} aria-hidden="true" />
          <span>{actionMessage}</span>
        </div>
      )}

      {actionError && (
        <div className="canvas-banner canvas-banner--error share-banner" role="alert">
          <AlertCircle size={15} aria-hidden="true" />
          <span>{actionError}</span>
        </div>
      )}

      <article className="studio-card share-artwork-card">
        <div className="studio-card-header">
          <div className="share-title-block">
            <h1 className="share-artwork-title">
              {share.title || share.original_filename || 'Shared ASCII Portrait'}
            </h1>
            <p className="share-artwork-meta">
              {share.png_width}×{share.png_height} px · {formatFileSize(share.file_size_bytes)}
              {meta.ramp_name ? ` · ${meta.ramp_name}` : ''}
              {meta.detail_level ? ` (${meta.detail_level})` : ''}
              {createdLabel ? ` · ${createdLabel}` : ''}
            </p>
          </div>

          {share.ascii_art && (
            <div className="canvas-toolbar__group" role="tablist" aria-label="Shared artwork view">
              <button
                type="button"
                role="tab"
                aria-selected={viewTab === 'png'}
                onClick={() => setViewTab('png')}
                className={`toolbar-tab ${viewTab === 'png' ? 'toolbar-tab--active' : ''}`}
              >
                <ImageIcon size={14} aria-hidden="true" />
                <span>PNG</span>
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={viewTab === 'text'}
                onClick={() => setViewTab('text')}
                className={`toolbar-tab ${viewTab === 'text' ? 'toolbar-tab--active' : ''}`}
              >
                <FileText size={14} aria-hidden="true" />
                <span>Text</span>
              </button>
            </div>
          )}
        </div>

        <div className="share-artwork-stage">
          {viewTab === 'png' ? (
            <img
              src={share.image_url}
              alt={share.title || 'Shared ASCII portrait'}
              className="share-artwork-img"
            />
          ) : (
            <div
              className="single-text-stage"
              style={{ backgroundColor: meta.background_color || '#0b1120' }}
            >
              <pre
                className="single-ascii-pre"
                style={{ color: meta.foreground_color || '#e2e8f0' }}
                tabIndex={0}
              >
                {share.ascii_art}
              </pre>
            </div>
          )}
        </div>

        <div className="share-artwork-footer">
          <span className="canvas-footer__meta">
            {meta.ascii_width && meta.ascii_height
              ? `${meta.ascii_width}×${meta.ascii_height} chars · `
              : ''}
            {meta.font_name ? `Font: ${meta.font_name}` : 'Shared via ASCII Portrait Studio'}
          </span>

          <button
            type="button"
            className="share-delete-toggle"
            onClick={() => setShowDeletePanel((prev) => !prev)}
          >
            <Trash2 size={13} aria-hidden="true" />
            <span>{hasSavedToken ? 'Delete Portrait' : 'Creator Delete'}</span>
          </button>
        </div>

        {showDeletePanel && (
          <div className="share-delete-panel">
            <div className="share-delete-panel__copy">
              <KeyRound size={15} aria-hidden="true" />
              <span>
                {hasSavedToken
                  ? 'Your deletion token was found in this browser. Confirm below to permanently delete this share.'
                  : 'Enter the one-time deletion token generated when this portrait was shared.'}
              </span>
            </div>

            <div className="share-delete-panel__controls">
              <input
                type="password"
                value={deleteTokenInput}
                disabled={isDeleting}
                onChange={(e) => setDeleteTokenInput(e.target.value)}
                placeholder="Paste deletion token..."
                aria-label="Creator deletion token"
                className="share-copy-input"
              />
              <Button
                variant="danger"
                size="sm"
                icon={Trash2}
                loading={isDeleting}
                onClick={handleDelete}
              >
                Confirm Delete
              </Button>
            </div>
          </div>
        )}
      </article>
    </section>
  );
}
