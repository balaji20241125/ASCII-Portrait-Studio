/**
 * Single source of truth for ASCII portrait studio options and visual presets.
 */

export const DETAIL_OPTIONS = [
  { value: 'low', label: 'Low' },
  { value: 'medium', label: 'Medium' },
  { value: 'high', label: 'High' },
  { value: 'ultra', label: 'Ultra' },
];

export const RAMP_OPTIONS = [
  { value: 'detailed', label: 'Detailed (70 chars)' },
  { value: 'standard', label: 'Standard (10 chars)' },
  { value: 'blocks', label: 'Blocks (Unicode)' },
  { value: 'minimal', label: 'Minimal (6 chars)' },
];

export const STUDIO_PRESETS = [
  {
    id: 'detailed-portrait',
    name: 'Detailed Portrait',
    subtitle: 'Fine tonal shading',
    options: {
      width: 120,
      detail_level: 'high',
      ramp: 'detailed',
      brightness: 1.0,
      contrast: 1.1,
      sharpness: 1.3,
      font_size: 14,
      line_spacing: 1.0,
      padding: 24,
      background_color: '#0b1120',
      foreground_color: '#e2e8f0',
      invert: false,
    },
  },
  {
    id: 'classic-ascii',
    name: 'Classic ASCII',
    subtitle: 'Balanced 10-step ramp',
    options: {
      width: 100,
      detail_level: 'medium',
      ramp: 'standard',
      brightness: 1.0,
      contrast: 1.15,
      sharpness: 1.2,
      font_size: 14,
      line_spacing: 1.0,
      padding: 24,
      background_color: '#0d1117',
      foreground_color: '#e6edf3',
      invert: false,
    },
  },
  {
    id: 'minimal',
    name: 'Minimal',
    subtitle: 'Clean graphic look',
    options: {
      width: 84,
      detail_level: 'low',
      ramp: 'minimal',
      brightness: 1.05,
      contrast: 1.25,
      sharpness: 1.0,
      font_size: 15,
      line_spacing: 1.05,
      padding: 28,
      background_color: '#111318',
      foreground_color: '#f3f4f6',
      invert: false,
    },
  },
  {
    id: 'dark',
    name: 'Dark',
    subtitle: 'Phosphor terminal',
    options: {
      width: 128,
      detail_level: 'ultra',
      ramp: 'detailed',
      brightness: 1.05,
      contrast: 1.2,
      sharpness: 1.5,
      font_size: 13,
      line_spacing: 1.0,
      padding: 24,
      background_color: '#000000',
      foreground_color: '#4ade80',
      invert: false,
    },
  },
  {
    id: 'light',
    name: 'Light',
    subtitle: 'Editorial print ink',
    options: {
      width: 110,
      detail_level: 'high',
      ramp: 'standard',
      brightness: 1.0,
      contrast: 1.15,
      sharpness: 1.3,
      font_size: 14,
      line_spacing: 1.0,
      padding: 28,
      background_color: '#f8fafc',
      foreground_color: '#0f172a',
      invert: false,
    },
  },
  {
    id: 'block-art',
    name: 'Block Art',
    subtitle: 'Unicode density blocks',
    options: {
      width: 96,
      detail_level: 'medium',
      ramp: 'blocks',
      brightness: 1.0,
      contrast: 1.2,
      sharpness: 1.2,
      font_size: 14,
      line_spacing: 1.0,
      padding: 24,
      background_color: '#0a0f1c',
      foreground_color: '#38bdf8',
      invert: false,
    },
  },
];

const OPTION_KEYS = [
  'width',
  'detail_level',
  'ramp',
  'brightness',
  'contrast',
  'sharpness',
  'font_size',
  'line_spacing',
  'letter_spacing',
  'padding',
  'background_color',
  'foreground_color',
  'invert',
];

/**
 * Compare two conversion options objects ignoring key order.
 */
export function areOptionsEqual(a, b) {
  if (!a || !b) return false;
  return OPTION_KEYS.every((key) => {
    const valA = a[key];
    const valB = b[key];
    if (typeof valA === 'string' && typeof valB === 'string') {
      return valA.toLowerCase() === valB.toLowerCase();
    }
    if (typeof valA === 'number' && typeof valB === 'number') {
      return Math.abs(valA - valB) < 1e-6;
    }
    return valA === valB;
  });
}

/**
 * Return the preset id matching current options, or null if customized.
 */
export function findMatchingPresetId(options) {
  const found = STUDIO_PRESETS.find((preset) =>
    OPTION_KEYS.filter((k) => k in preset.options).every((key) => {
      const a = options[key];
      const b = preset.options[key];
      if (typeof a === 'string' && typeof b === 'string') {
        return a.toLowerCase() === b.toLowerCase();
      }
      if (typeof a === 'number' && typeof b === 'number') {
        return Math.abs(a - b) < 1e-6;
      }
      return a === b;
    }),
  );
  return found ? found.id : null;
}
