export const ACCEPTED_IMAGE_TYPES = ['image/jpeg', 'image/png', 'image/webp'];
export const ACCEPTED_EXTENSIONS = ['.jpg', '.jpeg', '.png', '.webp'];
export const MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024; // 10 MB

/**
 * Validate uploaded image file type, non-empty content, and size.
 * Returns { valid: boolean, error: string | null }.
 */
export function validateImageFile(file) {
  if (!file) {
    return { valid: false, error: 'No file selected.' };
  }

  const lowerName = (file.name || '').toLowerCase();
  const hasAcceptedMime = ACCEPTED_IMAGE_TYPES.includes(file.type);
  const hasAcceptedExt = ACCEPTED_EXTENSIONS.some((ext) => lowerName.endsWith(ext));

  if (!hasAcceptedMime && !(file.type === '' && hasAcceptedExt)) {
    return {
      valid: false,
      error: 'Unsupported format. Please upload a JPG, JPEG, PNG, or WEBP image.',
    };
  }

  if (file.size === 0) {
    return {
      valid: false,
      error: 'The selected file is empty. Please choose a valid portrait image.',
    };
  }

  if (file.size > MAX_FILE_SIZE_BYTES) {
    return {
      valid: false,
      error: 'File is too large. Please choose an image under 10 MB.',
    };
  }

  return { valid: true, error: null };
}

/**
 * Format byte size into a human-readable string (e.g., "1.4 MB").
 */
export function formatFileSize(bytes) {
  if (!Number.isFinite(bytes) || bytes < 0) return '0 B';
  if (bytes < 1024) return `${bytes} B`;
  const kb = bytes / 1024;
  if (kb < 1024) return `${kb.toFixed(1)} KB`;
  return `${(kb / 1024).toFixed(2)} MB`;
}

/**
 * Extract uppercase short format label from MIME type or filename.
 */
export function formatImageType(mimeType, filename = '') {
  if (mimeType && mimeType.includes('/')) {
    const subtype = mimeType.split('/')[1] || 'img';
    return subtype === 'jpeg' ? 'JPG' : subtype.toUpperCase();
  }
  const lowerName = filename.toLowerCase();
  if (lowerName.endsWith('.jpg') || lowerName.endsWith('.jpeg')) return 'JPG';
  if (lowerName.endsWith('.png')) return 'PNG';
  if (lowerName.endsWith('.webp')) return 'WEBP';
  return 'IMG';
}
