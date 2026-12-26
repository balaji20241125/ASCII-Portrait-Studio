import { memo, useState } from 'react';
import {
  ChevronDown,
  Palette,
  RotateCcw,
  SlidersHorizontal,
  Sparkles,
  SunMedium,
  Type,
} from 'lucide-react';
import { Button } from '../ui/Button';
import {
  DETAIL_OPTIONS,
  RAMP_OPTIONS,
  STUDIO_PRESETS,
  areOptionsEqual,
  findMatchingPresetId,
} from '../../constants/presets';
import { DEFAULT_CONVERSION_OPTIONS } from '../../services/api';
import './ConversionControls.css';

/**
 * Right-hand studio inspector containing visual presets, grouped customization
 * controls (structure, tone, typography/colors), reset defaults, and deliberate
 * Generate / Regenerate CTA. No API calls fire while adjusting controls.
 */
export const ConversionControls = memo(function ConversionControls({
  options,
  onChange,
  onApplyPreset,
  onReset,
  onGenerate,
  disabled = false,
  isConverting = false,
  hasResult = false,
  hasUnappliedChanges = false,
}) {
  const [openSections, setOpenSections] = useState({
    structure: true,
    tone: true,
    typography: true,
  });

  const activePresetId = findMatchingPresetId(options);
  const isDefault = areOptionsEqual(options, DEFAULT_CONVERSION_OPTIONS);

  const toggleSection = (key) => {
    setOpenSections((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  const updateField = (key, value) => {
    onChange({ ...options, [key]: value });
  };

  return (
    <aside className="inspector" aria-label="Portrait customization controls">
      <div className="inspector__header">
        <div className="inspector__title-group">
          <SlidersHorizontal size={16} className="inspector__icon" aria-hidden="true" />
          <h2 className="inspector__title">Studio Inspector</h2>
        </div>

        <button
          type="button"
          className="inspector__reset-link"
          onClick={onReset}
          disabled={disabled || isDefault}
          title="Restore default settings"
        >
          <RotateCcw size={12} aria-hidden="true" />
          <span>Defaults</span>
        </button>
      </div>

      <div className="inspector__scroll">
        {/* Visual Presets */}
        <div className="inspector__block">
          <div className="inspector__block-heading">
            <Palette size={13} aria-hidden="true" />
            <span>Presets</span>
            {activePresetId === null && (
              <span className="inspector__custom-tag">Custom</span>
            )}
          </div>

          <div className="preset-grid" role="group" aria-label="Visual style presets">
            {STUDIO_PRESETS.map((preset) => {
              const isActive = activePresetId === preset.id;
              return (
                <button
                  key={preset.id}
                  type="button"
                  disabled={disabled}
                  onClick={() => onApplyPreset(preset)}
                  aria-pressed={isActive}
                  className={`preset-card ${isActive ? 'preset-card--active' : ''}`}
                >
                  <span
                    className="preset-card__swatch"
                    style={{
                      backgroundColor: preset.options.background_color,
                      color: preset.options.foreground_color,
                      borderColor:
                        preset.options.background_color.toLowerCase() === '#f8fafc'
                          ? 'rgba(15, 23, 42, 0.18)'
                          : 'rgba(255, 255, 255, 0.14)',
                    }}
                    aria-hidden="true"
                  >
                    {preset.options.ramp === 'blocks' ? '█▓▒' : '@#*'}
                  </span>
                  <span className="preset-card__text">
                    <span className="preset-card__name">{preset.name}</span>
                    <span className="preset-card__sub">{preset.subtitle}</span>
                  </span>
                </button>
              );
            })}
          </div>
        </div>

        {/* Structure Controls */}
        <div className="inspector__section">
          <button
            type="button"
            className="inspector__section-toggle"
            onClick={() => toggleSection('structure')}
            aria-expanded={openSections.structure}
          >
            <span className="inspector__section-label">
              <SlidersHorizontal size={13} aria-hidden="true" />
              <span>Structure</span>
            </span>
            <ChevronDown
              size={14}
              className={`inspector__chevron ${openSections.structure ? 'inspector__chevron--open' : ''}`}
              aria-hidden="true"
            />
          </button>

          {openSections.structure && (
            <div className="inspector__section-body">
              <div className="control-field">
                <div className="control-field__label-row">
                  <label htmlFor="ctrl-width" className="control-field__label">
                    Character Width
                  </label>
                  <span className="control-field__value">{options.width} cols</span>
                </div>
                <input
                  id="ctrl-width"
                  type="range"
                  min="20"
                  max="240"
                  step="2"
                  value={options.width}
                  disabled={disabled}
                  onChange={(e) => updateField('width', Number(e.target.value))}
                  className="control-slider"
                />
              </div>

              <div className="inspector__pair">
                <div className="control-field">
                  <label htmlFor="ctrl-detail" className="control-field__label">
                    Detail Level
                  </label>
                  <select
                    id="ctrl-detail"
                    value={options.detail_level}
                    disabled={disabled}
                    onChange={(e) => updateField('detail_level', e.target.value)}
                    className="control-select"
                  >
                    {DETAIL_OPTIONS.map((item) => (
                      <option key={item.value} value={item.value}>
                        {item.label}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="control-field">
                  <label htmlFor="ctrl-ramp" className="control-field__label">
                    Character Ramp
                  </label>
                  <select
                    id="ctrl-ramp"
                    value={options.ramp}
                    disabled={disabled}
                    onChange={(e) => updateField('ramp', e.target.value)}
                    className="control-select"
                  >
                    {RAMP_OPTIONS.map((item) => (
                      <option key={item.value} value={item.value}>
                        {item.label}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
            </div>
          )}
        </div>

        {/* Tone Controls */}
        <div className="inspector__section">
          <button
            type="button"
            className="inspector__section-toggle"
            onClick={() => toggleSection('tone')}
            aria-expanded={openSections.tone}
          >
            <span className="inspector__section-label">
              <SunMedium size={13} aria-hidden="true" />
              <span>Tone &amp; Clarity</span>
            </span>
            <ChevronDown
              size={14}
              className={`inspector__chevron ${openSections.tone ? 'inspector__chevron--open' : ''}`}
              aria-hidden="true"
            />
          </button>

          {openSections.tone && (
            <div className="inspector__section-body">
              <div className="control-field">
                <div className="control-field__label-row">
                  <label htmlFor="ctrl-brightness" className="control-field__label">
                    Brightness
                  </label>
                  <span className="control-field__value">
                    {options.brightness.toFixed(2)}×
                  </span>
                </div>
                <input
                  id="ctrl-brightness"
                  type="range"
                  min="0.4"
                  max="2.0"
                  step="0.05"
                  value={options.brightness}
                  disabled={disabled}
                  onChange={(e) => updateField('brightness', Number(e.target.value))}
                  className="control-slider"
                />
              </div>

              <div className="control-field">
                <div className="control-field__label-row">
                  <label htmlFor="ctrl-contrast" className="control-field__label">
                    Contrast
                  </label>
                  <span className="control-field__value">
                    {options.contrast.toFixed(2)}×
                  </span>
                </div>
                <input
                  id="ctrl-contrast"
                  type="range"
                  min="0.4"
                  max="2.0"
                  step="0.05"
                  value={options.contrast}
                  disabled={disabled}
                  onChange={(e) => updateField('contrast', Number(e.target.value))}
                  className="control-slider"
                />
              </div>

              <div className="control-field">
                <div className="control-field__label-row">
                  <label htmlFor="ctrl-sharpness" className="control-field__label">
                    Sharpness
                  </label>
                  <span className="control-field__value">
                    {options.sharpness.toFixed(2)}×
                  </span>
                </div>
                <input
                  id="ctrl-sharpness"
                  type="range"
                  min="0.0"
                  max="3.0"
                  step="0.1"
                  value={options.sharpness}
                  disabled={disabled}
                  onChange={(e) => updateField('sharpness', Number(e.target.value))}
                  className="control-slider"
                />
              </div>

              <label className="switch-row" htmlFor="ctrl-invert">
                <span className="switch-row__label">Invert polarity</span>
                <span className="switch">
                  <input
                    id="ctrl-invert"
                    type="checkbox"
                    checked={options.invert}
                    disabled={disabled}
                    onChange={(e) => updateField('invert', e.target.checked)}
                  />
                  <span className="switch__track" aria-hidden="true">
                    <span className="switch__thumb" />
                  </span>
                </span>
              </label>
            </div>
          )}
        </div>

        {/* Typography & Canvas Controls */}
        <div className="inspector__section">
          <button
            type="button"
            className="inspector__section-toggle"
            onClick={() => toggleSection('typography')}
            aria-expanded={openSections.typography}
          >
            <span className="inspector__section-label">
              <Type size={13} aria-hidden="true" />
              <span>Typography &amp; Canvas</span>
            </span>
            <ChevronDown
              size={14}
              className={`inspector__chevron ${openSections.typography ? 'inspector__chevron--open' : ''}`}
              aria-hidden="true"
            />
          </button>

          {openSections.typography && (
            <div className="inspector__section-body">
              <div className="control-field">
                <div className="control-field__label-row">
                  <label htmlFor="ctrl-font-size" className="control-field__label">
                    Font Size
                  </label>
                  <span className="control-field__value">{options.font_size} px</span>
                </div>
                <input
                  id="ctrl-font-size"
                  type="range"
                  min="6"
                  max="28"
                  step="1"
                  value={options.font_size}
                  disabled={disabled}
                  onChange={(e) => updateField('font_size', Number(e.target.value))}
                  className="control-slider"
                />
              </div>

              <div className="control-field">
                <div className="control-field__label-row">
                  <label htmlFor="ctrl-line-spacing" className="control-field__label">
                    Line Spacing
                  </label>
                  <span className="control-field__value">
                    {options.line_spacing.toFixed(2)}
                  </span>
                </div>
                <input
                  id="ctrl-line-spacing"
                  type="range"
                  min="0.8"
                  max="2.0"
                  step="0.05"
                  value={options.line_spacing}
                  disabled={disabled}
                  onChange={(e) => updateField('line_spacing', Number(e.target.value))}
                  className="control-slider"
                />
              </div>

              <div className="control-field">
                <div className="control-field__label-row">
                  <label htmlFor="ctrl-padding" className="control-field__label">
                    Canvas Padding
                  </label>
                  <span className="control-field__value">{options.padding} px</span>
                </div>
                <input
                  id="ctrl-padding"
                  type="range"
                  min="0"
                  max="120"
                  step="4"
                  value={options.padding}
                  disabled={disabled}
                  onChange={(e) => updateField('padding', Number(e.target.value))}
                  className="control-slider"
                />
              </div>

              <div className="inspector__pair">
                <label className="color-field" htmlFor="ctrl-bg-color">
                  <span className="control-field__label">Background</span>
                  <span className="color-field__input-wrap">
                    <input
                      id="ctrl-bg-color"
                      type="color"
                      value={options.background_color}
                      disabled={disabled}
                      onChange={(e) => updateField('background_color', e.target.value)}
                      className="color-swatch-input"
                    />
                    <span className="color-field__hex">
                      {options.background_color.toUpperCase()}
                    </span>
                  </span>
                </label>

                <label className="color-field" htmlFor="ctrl-fg-color">
                  <span className="control-field__label">Foreground</span>
                  <span className="color-field__input-wrap">
                    <input
                      id="ctrl-fg-color"
                      type="color"
                      value={options.foreground_color}
                      disabled={disabled}
                      onChange={(e) => updateField('foreground_color', e.target.value)}
                      className="color-swatch-input"
                    />
                    <span className="color-field__hex">
                      {options.foreground_color.toUpperCase()}
                    </span>
                  </span>
                </label>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Sticky Inspector Footer */}
      <div className="inspector__footer">
        {hasResult && hasUnappliedChanges && !isConverting && (
          <p className="inspector__dirty-note" role="status">
            <span className="inspector__dirty-dot" aria-hidden="true" />
            <span>Settings modified — click Regenerate to apply</span>
          </p>
        )}

        <Button
          variant="primary"
          size="md"
          icon={Sparkles}
          loading={isConverting}
          disabled={disabled}
          onClick={onGenerate}
          className="inspector__cta"
        >
          {isConverting
            ? 'Rendering...'
            : hasResult
              ? hasUnappliedChanges
                ? 'Apply & Regenerate'
                : 'Regenerate ASCII'
              : 'Generate ASCII'}
        </Button>
      </div>
    </aside>
  );
});
