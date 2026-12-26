import { useRef, useState } from 'react';
import { RefreshCw, Trash2 } from 'lucide-react';
import { Button } from '../ui/Button';
import { formatFileSize, formatImageType } from '../../utils/fileValidation';
import './ImagePreview.css';

/**
 * Displays the selected portrait image preview, metadata, and replace/remove actions.
 */
export function ImagePreview({ file, previewUrl, onReplace, onRemove, disabled = false }) {
  const [dimensions, setDimensions] = useState(null);
  const inputRef = useRef(null);

  const handleImageLoad = (event) => {
    const { naturalWidth, naturalHeight } = event.currentTarget;
    setDimensions({ width: naturalWidth, height: naturalHeight });
  };

  const handleReplaceChange = (event) => {
    const nextFile = event.target.files?.[0];
    if (nextFile) {
      setDimensions(null);
      onReplace(nextFile);
    }
    event.target.value = '';
  };

  return (
    <div className="preview">
      <div className="preview__stage">
        <img
          src={previewUrl}
          alt={`Uploaded portrait preview: ${file.name}`}
          className="preview__image"
          onLoad={handleImageLoad}
        />
        <span className="preview__format-badge">
          {formatImageType(file.type, file.name)}
        </span>
      </div>

      <div className="preview__meta-row">
        <div className="preview__file-info">
          <p className="preview__filename" title={file.name}>
            {file.name}
          </p>
          <p className="preview__specs">
            {formatFileSize(file.size)}
            {dimensions ? ` · ${dimensions.width} × ${dimensions.height} px` : ''}
          </p>
        </div>

        <div className="preview__controls">
          <input
            ref={inputRef}
            type="file"
            accept="image/jpeg,image/png,image/webp,.jpg,.jpeg,.png,.webp"
            className="sr-only"
            onChange={handleReplaceChange}
            aria-hidden="true"
            tabIndex={-1}
          />
          <Button
            variant="ghost"
            size="sm"
            icon={RefreshCw}
            disabled={disabled}
            onClick={() => inputRef.current?.click()}
            aria-label="Replace uploaded image"
          >
            Replace
          </Button>
          <Button
            variant="danger"
            size="sm"
            icon={Trash2}
            disabled={disabled}
            onClick={onRemove}
            aria-label="Remove uploaded image"
          >
            Remove
          </Button>
        </div>
      </div>
    </div>
  );
}
