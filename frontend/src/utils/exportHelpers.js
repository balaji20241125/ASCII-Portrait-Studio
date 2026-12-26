/**
 * Export resolution presets and browser download helpers (UTF-8 TXT & PNG).
 */

export const MAX_EXPORT_PNG_PIXELS = 32_000_000;

export const EXPORT_RESOLUTIONS = [
  {
    id: 'standard',
    scale: 1,
    label: 'Standard',
    badge: '1×',
    description: 'Matches preview resolution (instant download)',
  },
  {
    id: 'high',
    scale: 2,
    label: 'High Resolution',
    badge: '2×',
    description: 'Sharp retina & presentation quality',
  },
  {
    id: 'ultra',
    scale: 3,
    label: 'Ultra Resolution',
    badge: '3×',
    description: 'Maximum print & poster sharpness',
  },
];

/**
 * Strip directory paths, extension, and unsafe filesystem characters from a filename stem.
 */
export function sanitizeFilenameStem(raw, fallback = 'ascii-portrait') {
  if (!raw || typeof raw !== 'string') return fallback;
  const withoutExt = raw.trim().replace(/\.[^/.]+$/, '');
  const cleaned = withoutExt
    .toLowerCase()
    .replace(/[^a-z0-9._-]+/g, '-')
    .replace(/-+/g, '-')
    .replace(/^[._-]+|[._-]+$/g, '');
  return cleaned.slice(0, 80) || fallback;
}

/**
 * Build a meaningful default filename stem from the original photo name and export mode.
 */
export function buildDefaultExportName(originalFilename, format, scale = 1) {
  const stem = sanitizeFilenameStem(originalFilename, 'portrait');
  if (format === 'txt') {
    return `${stem}-ascii`;
  }
  return scale > 1 ? `${stem}-ascii-${scale}x` : `${stem}-ascii`;
}

/**
 * Estimate exported PNG pixel dimensions from base preview metadata and scale.
 */
export function estimateExportDimensions(metadata, scale = 1) {
  const baseW = metadata?.png_width || 0;
  const baseH = metadata?.png_height || 0;
  const width = Math.round(baseW * scale);
  const height = Math.round(baseH * scale);
  const pixels = width * height;
  return {
    width,
    height,
    pixels,
    exceedsLimit: pixels > MAX_EXPORT_PNG_PIXELS,
  };
}

/**
 * Trigger a browser download for a Blob and revoke the temporary object URL safely.
 */
export function triggerBlobDownload(blob, filename) {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = filename;
  anchor.rel = 'noopener';
  anchor.style.display = 'none';
  document.body.appendChild(anchor);
  anchor.click();
  document.body.removeChild(anchor);
  // Delay revocation slightly so browsers start streaming the file cleanly.
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/**
 * Decode a base64 PNG string (without data URL prefix) into a PNG Blob.
 */
export function base64ToPngBlob(base64) {
  const binary = atob(base64);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) {
    bytes[i] = binary.charCodeAt(i);
  }
  return new Blob([bytes], { type: 'image/png' });
}

/**
 * Download plain-text ASCII art encoded as UTF-8, preserving exact grid alignment and newlines.
 */
export function downloadAsciiText(asciiArt, filenameStem) {
  const safeStem = sanitizeFilenameStem(filenameStem, 'ascii-portrait');
  const fullFilename = `${safeStem}.txt`;
  const normalized = asciiArt.replace(/\r\n/g, '\n').replace(/\r/g, '\n');
  const blob = new Blob([normalized], { type: 'text/plain;charset=utf-8' });
  triggerBlobDownload(blob, fullFilename);
  return { filename: fullFilename, bytes: blob.size };
}
