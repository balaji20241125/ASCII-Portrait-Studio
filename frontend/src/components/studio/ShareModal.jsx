import { useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  Check,
  CheckCircle2,
  Copy,
  ExternalLink,
  KeyRound,
  Share2,
  ShieldCheck,
  X,
} from 'lucide-react';
import { Button } from '../ui/Button';
import {
  createPublicShare,
  extractApiErrorMessage,
  isRequestCancelled,
} from '../../services/api';
import { buildShareUrl, copyToClipboard, saveDeleteToken } from '../../utils/shareHelpers';
import './ShareModal.css';

/**
 * Dialog allowing users to explicitly share ONLY the generated ASCII PNG artwork
 * to Supabase Storage and receive a public share URL plus one-time delete token.
 */
export function ShareModal({ isOpen, onClose, result, originalFilename, onNavigate }) {
  const [title, setTitle] = useState('');
  const [includeAsciiText, setIncludeAsciiText] = useState(true);
  const [isSharing, setIsSharing] = useState(false);
  const [shareError, setShareError] = useState(null);
  const [createdShare, setCreatedShare] = useState(null);
  const [copiedField, setCopiedField] = useState(null); // 'link' | 'token' | null

  const abortRef = useRef(null);
  const copyTimerRef = useRef(null);

  useEffect(() => {
    return () => {
      if (copyTimerRef.current) clearTimeout(copyTimerRef.current);
    };
  }, []);

  useEffect(() => {
    if (isOpen) {
      const defaultTitle = (originalFilename || 'ASCII Portrait')
        .replace(/\.[^/.]+$/, '')
        .slice(0, 100);
      setTitle(defaultTitle);
      setIncludeAsciiText(true);
      setShareError(null);
      setCreatedShare(null);
      setCopiedField(null);
    } else {
      abortRef.current?.abort();
      abortRef.current = null;
      setIsSharing(false);
    }
  }, [isOpen, originalFilename]);

  useEffect(() => {
    if (!isOpen) return;
    const handleKeyDown = (event) => {
      if (event.key === 'Escape' && !isSharing) {
        onClose();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, isSharing, onClose]);

  if (!isOpen || !result) return null;

  const handleShare = async () => {
    if (isSharing) return;
    setShareError(null);
    setIsSharing(true);

    const controller = new AbortController();
    abortRef.current = controller;

    try {
      const data = await createPublicShare(
        {
          image_base64: result.image_base64,
          ascii_art: includeAsciiText ? result.ascii_art : null,
          original_filename: originalFilename || null,
          title: title.trim() || null,
          metadata: result.metadata,
        },
        { signal: controller.signal },
      );

      saveDeleteToken(data.share_id, data.delete_token);
      setCreatedShare({
        ...data,
        displayUrl: buildShareUrl(data.share_id),
      });
    } catch (error) {
      if (isRequestCancelled(error)) return;
      setShareError(extractApiErrorMessage(error));
    } finally {
      if (abortRef.current === controller) {
        abortRef.current = null;
        setIsSharing(false);
      }
    }
  };

  const handleCopy = async (text, field) => {
    try {
      await copyToClipboard(text);
      setCopiedField(field);
      if (copyTimerRef.current) clearTimeout(copyTimerRef.current);
      copyTimerRef.current = setTimeout(
        () => setCopiedField((prev) => (prev === field ? null : prev)),
        2200,
      );
    } catch {
      setShareError('Could not copy automatically. Please select the text and copy manually.');
    }
  };

  const handleOpenSharePage = () => {
    if (!createdShare) return;
    onClose();
    if (onNavigate) {
      onNavigate(createdShare.share_path);
    } else {
      window.location.assign(createdShare.share_path);
    }
  };

  return (
    <div
      className="export-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="share-modal-title"
      onClick={(e) => {
        if (e.target === e.currentTarget && !isSharing) {
          onClose();
        }
      }}
    >
      <div className="export-modal share-modal">
        <div className="export-modal__header">
          <div>
            <h2 id="share-modal-title" className="export-modal__title">
              Share Portrait
            </h2>
            <p className="export-modal__subtitle">
              Create a unique public link for this ASCII artwork
            </p>
          </div>
          <button
            type="button"
            className="export-modal__close"
            onClick={onClose}
            disabled={isSharing}
            aria-label="Close share dialog"
          >
            <X size={18} aria-hidden="true" />
          </button>
        </div>

        <div className="export-modal__body">
          {!createdShare ? (
            <>
              <div className="share-privacy-note">
                <ShieldCheck size={16} aria-hidden="true" />
                <span>
                  Only the generated ASCII PNG artwork is uploaded. Your original
                  photograph is <strong>never</strong> stored on the server.
                </span>
              </div>

              <div className="export-field">
                <label htmlFor="share-title" className="export-field__label">
                  Portrait Title (optional)
                </label>
                <div className="export-filename-wrap">
                  <input
                    id="share-title"
                    type="text"
                    value={title}
                    disabled={isSharing}
                    maxLength={120}
                    onChange={(e) => setTitle(e.target.value)}
                    placeholder="My ASCII Portrait"
                    className="export-filename-input"
                  />
                </div>
              </div>

              <label className="share-checkbox" htmlFor="share-include-txt">
                <input
                  id="share-include-txt"
                  type="checkbox"
                  checked={includeAsciiText}
                  disabled={isSharing}
                  onChange={(e) => setIncludeAsciiText(e.target.checked)}
                />
                <span>Include ASCII plain text so viewers can also download .txt</span>
              </label>

              {shareError && (
                <div className="export-feedback export-feedback--error" role="alert">
                  <AlertCircle size={15} aria-hidden="true" />
                  <span>{shareError}</span>
                </div>
              )}
            </>
          ) : (
            <div className="share-success-box">
              <div className="export-feedback export-feedback--success" role="status">
                <CheckCircle2 size={15} aria-hidden="true" />
                <span>Your ASCII portrait is live and ready to share.</span>
              </div>

              <div className="export-field">
                <span className="export-field__label">Public Share Link</span>
                <div className="share-copy-row">
                  <input
                    type="text"
                    readOnly
                    value={createdShare.displayUrl}
                    aria-label="Public share URL"
                    className="share-copy-input"
                    onFocus={(e) => e.target.select()}
                  />
                  <Button
                    variant="secondary"
                    size="sm"
                    icon={copiedField === 'link' ? Check : Copy}
                    onClick={() => handleCopy(createdShare.displayUrl, 'link')}
                  >
                    {copiedField === 'link' ? 'Copied' : 'Copy'}
                  </Button>
                </div>
              </div>

              <div className="export-field">
                <span className="export-field__label">
                  <KeyRound size={12} className="share-inline-icon" aria-hidden="true" />
                  One-Time Deletion Token
                </span>
                <div className="share-copy-row">
                  <input
                    type="text"
                    readOnly
                    value={createdShare.delete_token}
                    aria-label="One-time deletion token"
                    className="share-copy-input share-copy-input--secret"
                    onFocus={(e) => e.target.select()}
                  />
                  <Button
                    variant="ghost"
                    size="sm"
                    icon={copiedField === 'token' ? Check : Copy}
                    onClick={() => handleCopy(createdShare.delete_token, 'token')}
                  >
                    {copiedField === 'token' ? 'Copied' : 'Copy'}
                  </Button>
                </div>
                <span className="export-field__hint">
                  Saved locally in this browser for easy deletion. Keep a copy if you want
                  to delete this share from another device.
                </span>
              </div>

              {shareError && (
                <div className="export-feedback export-feedback--error" role="alert">
                  <AlertCircle size={15} aria-hidden="true" />
                  <span>{shareError}</span>
                </div>
              )}
            </div>
          )}
        </div>

        <div className="export-modal__footer">
          <Button variant="ghost" size="md" disabled={isSharing} onClick={onClose}>
            {createdShare ? 'Done' : 'Cancel'}
          </Button>

          {!createdShare ? (
            <Button
              variant="primary"
              size="md"
              icon={Share2}
              loading={isSharing}
              onClick={handleShare}
            >
              {isSharing ? 'Uploading...' : 'Share Portrait'}
            </Button>
          ) : (
            <Button
              variant="primary"
              size="md"
              icon={ExternalLink}
              onClick={handleOpenSharePage}
            >
              Open Share Page
            </Button>
          )}
        </div>
      </div>
    </div>
  );
}
