import axios from 'axios';

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL?.trim() || 'http://127.0.0.1:8000';

/**
 * Default parameters sent to POST /api/convert.
 */
export const DEFAULT_CONVERSION_OPTIONS = {
  width: 120,
  brightness: 1.0,
  contrast: 1.1,
  sharpness: 1.3,
  detail_level: 'high',
  ramp: 'detailed',
  invert: false,
  font_size: 14,
  line_spacing: 1.0,
  letter_spacing: 0,
  padding: 24,
  background_color: '#0b1120',
  foreground_color: '#e2e8f0',
};

/**
 * Shared Axios instance configured for the FastAPI backend.
 */
export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 15000,
  headers: {
    Accept: 'application/json',
  },
});

/**
 * Check backend health status via GET /health.
 */
export async function checkBackendHealth() {
  const response = await apiClient.get('/health');
  return response.data;
}

/**
 * Convert an uploaded portrait image into ASCII text and PNG via POST /api/convert.
 */
export async function requestAsciiConversion(file, options = {}, { signal } = {}) {
  const formData = new FormData();
  formData.append('file', file);

  const merged = { ...DEFAULT_CONVERSION_OPTIONS, ...options };
  Object.entries(merged).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') {
      formData.append(key, String(value));
    }
  });

  const response = await apiClient.post('/api/convert', formData, {
    headers: {
      'Content-Type': 'multipart/form-data',
    },
    timeout: 45000,
    signal,
  });
  return response.data;
}

/**
 * Export already-generated ASCII text as a scaled high-resolution PNG via POST /api/export/png.
 * Returns { blob, width, height, fontName } without re-running image-to-ASCII conversion.
 */
export async function requestExportPng(payload, { signal } = {}) {
  try {
    const response = await apiClient.post('/api/export/png', payload, {
      responseType: 'blob',
      timeout: 60000,
      signal,
    });
    return {
      blob: response.data,
      width: Number(response.headers['x-export-width']) || null,
      height: Number(response.headers['x-export-height']) || null,
      fontName: response.headers['x-export-font'] || null,
    };
  } catch (error) {
    // Parse JSON error detail when Axios receives an error response as a Blob.
    if (error?.response?.data instanceof Blob && error.response.data.type.includes('json')) {
      try {
        const text = await error.response.data.text();
        error.response.data = JSON.parse(text);
      } catch {
        // Leave original error intact for extractApiErrorMessage fallback.
      }
    }
    throw error;
  }
}

/**
 * Check whether public sharing (Supabase) is configured on the backend.
 */
export async function getShareStatus() {
  const response = await apiClient.get('/api/shares/status');
  return response.data;
}

/**
 * Upload ONLY the generated ASCII PNG artwork to create a public share link.
 */
export async function createPublicShare(payload, { signal } = {}) {
  const response = await apiClient.post('/api/shares', payload, {
    timeout: 30000,
    signal,
  });
  return response.data;
}

/**
 * Fetch a publicly shared ASCII portrait by its share ID.
 */
export async function fetchPublicShare(shareId, { signal } = {}) {
  const response = await apiClient.get(`/api/shares/${encodeURIComponent(shareId)}`, {
    signal,
  });
  return response.data;
}

/**
 * Delete a shared portrait using its creator deletion token (sent via X-Delete-Token header).
 */
export async function deletePublicShare(shareId, deleteToken) {
  const response = await apiClient.delete(`/api/shares/${encodeURIComponent(shareId)}`, {
    headers: {
      'X-Delete-Token': deleteToken,
    },
  });
  return response.data;
}

/**
 * Return true when an Axios request was intentionally cancelled.
 */
export function isRequestCancelled(error) {
  return axios.isCancel(error) || error?.code === 'ERR_CANCELED';
}

/**
 * Convert Axios/FastAPI errors into clear, user-friendly messages.
 */
export function extractApiErrorMessage(error) {
  if (isRequestCancelled(error)) {
    return null;
  }

  if (error?.code === 'ECONNABORTED') {
    return 'The conversion request timed out. Try a smaller image or lower character width.';
  }

  if (!error?.response) {
    return `Could not reach the backend API at ${API_BASE_URL}. Make sure FastAPI is running and try again.`;
  }

  const { status, data } = error.response;
  const detail = data?.detail;

  if (detail && typeof detail === 'object' && !Array.isArray(detail) && detail.message) {
    return detail.message;
  }

  if (typeof detail === 'string' && detail.trim()) {
    return detail;
  }

  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0];
    if (first?.msg) {
      return first.msg;
    }
  }

  if (status === 413) {
    return 'This image exceeds the server upload size limit (10 MB).';
  }
  if (status === 415) {
    return 'Unsupported image format. Please upload a JPG, PNG, or WEBP file.';
  }
  if (status === 400 || status === 422) {
    return 'The image or conversion settings were invalid. Please check your input and try again.';
  }
  if (status >= 500) {
    return 'The server encountered an error while processing your portrait. Please try again.';
  }

  return 'Conversion failed unexpectedly. Please try again.';
}

export { API_BASE_URL };
