import { useCallback, useRef, useState } from 'react';
import { AlertCircle, ImagePlus, UploadCloud } from 'lucide-react';
import './UploadDropzone.css';

/**
 * Accessible drag-and-drop photo uploader with click-to-browse fallback.
 */
export function UploadDropzone({ onFileSelect, error = null }) {
  const [isDragging, setIsDragging] = useState(false);
  const inputRef = useRef(null);

  const handleDragOver = useCallback((event) => {
    event.preventDefault();
    event.stopPropagation();
    setIsDragging(true);
  }, []);

  const handleDragLeave = useCallback((event) => {
    event.preventDefault();
    event.stopPropagation();
    setIsDragging(false);
  }, []);

  const handleDrop = useCallback(
    (event) => {
      event.preventDefault();
      event.stopPropagation();
      setIsDragging(false);

      const file = event.dataTransfer?.files?.[0];
      if (file) {
        onFileSelect(file);
      }
    },
    [onFileSelect],
  );

  const handleInputChange = useCallback(
    (event) => {
      const file = event.target.files?.[0];
      if (file) {
        onFileSelect(file);
      }
      // Reset so selecting the same file again still triggers onChange
      event.target.value = '';
    },
    [onFileSelect],
  );

  const openFilePicker = useCallback(() => {
    inputRef.current?.click();
  }, []);

  const handleKeyDown = useCallback(
    (event) => {
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault();
        openFilePicker();
      }
    },
    [openFilePicker],
  );

  return (
    <div className="dropzone-wrapper">
      <div
        role="button"
        tabIndex={0}
        aria-label="Upload portrait photo by dragging and dropping or clicking to browse"
        className={[
          'dropzone',
          isDragging ? 'dropzone--active' : '',
          error ? 'dropzone--error' : '',
        ]
          .filter(Boolean)
          .join(' ')}
        onDragOver={handleDragOver}
        onDragEnter={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
        onClick={openFilePicker}
        onKeyDown={handleKeyDown}
      >
        <input
          ref={inputRef}
          type="file"
          accept="image/jpeg,image/png,image/webp,.jpg,.jpeg,.png,.webp"
          className="sr-only"
          onChange={handleInputChange}
          aria-hidden="true"
          tabIndex={-1}
        />

        <div className="dropzone__icon-ring" aria-hidden="true">
          {isDragging ? <ImagePlus size={30} /> : <UploadCloud size={30} />}
        </div>

        <div className="dropzone__copy">
          <p className="dropzone__title">
            {isDragging ? 'Release to load your portrait' : 'Drop your portrait here'}
          </p>
          <p className="dropzone__subtitle">
            or <span className="dropzone__link">browse from your device</span>
          </p>
        </div>

        <div className="dropzone__formats" aria-label="Accepted image formats">
          <span>JPG</span>
          <span>PNG</span>
          <span>WEBP</span>
          <span>Max 10 MB</span>
        </div>
      </div>

      {error && (
        <p className="dropzone__error" role="alert">
          <AlertCircle size={15} aria-hidden="true" />
          <span>{error}</span>
        </p>
      )}
    </div>
  );
}
