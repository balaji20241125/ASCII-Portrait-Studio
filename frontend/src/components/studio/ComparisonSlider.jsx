import { useCallback, useRef, useState } from 'react';
import { MoveHorizontal } from 'lucide-react';
import './ComparisonSlider.css';

/**
 * Interactive drag-and-keyboard before/after comparison slider between the
 * original portrait photo and the rendered ASCII PNG output.
 */
export function ComparisonSlider({
  originalUrl,
  generatedUrl,
  originalAlt = 'Original portrait',
  generatedAlt = 'Generated ASCII portrait',
  zoom = 1,
}) {
  const [position, setPosition] = useState(50);
  const [dragging, setDragging] = useState(false);
  const containerRef = useRef(null);

  const updateFromClientX = useCallback((clientX) => {
    const el = containerRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    if (rect.width <= 0) return;
    const ratio = ((clientX - rect.left) / rect.width) * 100;
    setPosition(Math.max(0, Math.min(100, ratio)));
  }, []);

  const handlePointerDown = useCallback(
    (event) => {
      event.currentTarget.setPointerCapture?.(event.pointerId);
      setDragging(true);
      updateFromClientX(event.clientX);
    },
    [updateFromClientX],
  );

  const handlePointerMove = useCallback(
    (event) => {
      if (!dragging) return;
      updateFromClientX(event.clientX);
    },
    [dragging, updateFromClientX],
  );

  const handlePointerUp = useCallback((event) => {
    event.currentTarget.releasePointerCapture?.(event.pointerId);
    setDragging(false);
  }, []);

  const handleKeyDown = useCallback((event) => {
    if (event.key === 'ArrowLeft') {
      event.preventDefault();
      setPosition((prev) => Math.max(0, prev - 4));
    } else if (event.key === 'ArrowRight') {
      event.preventDefault();
      setPosition((prev) => Math.min(100, prev + 4));
    } else if (event.key === 'Home') {
      event.preventDefault();
      setPosition(0);
    } else if (event.key === 'End') {
      event.preventDefault();
      setPosition(100);
    }
  }, []);

  return (
    <div className="compare-wrapper">
      <div
        ref={containerRef}
        className={`compare-stage ${dragging ? 'compare-stage--dragging' : ''}`}
        style={{ transform: `scale(${zoom})`, transformOrigin: 'center center' }}
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onPointerCancel={handlePointerUp}
      >
        <img
          src={generatedUrl}
          alt={generatedAlt}
          className="compare-stage__img compare-stage__img--base"
          draggable={false}
        />

        <div
          className="compare-stage__overlay"
          style={{ clipPath: `inset(0 ${100 - position}% 0 0)` }}
        >
          <img
            src={originalUrl}
            alt={originalAlt}
            className="compare-stage__img compare-stage__img--top"
            draggable={false}
          />
        </div>

        <span className="compare-badge compare-badge--left">Original</span>
        <span className="compare-badge compare-badge--right">ASCII</span>

        <div
          className="compare-handle"
          style={{ left: `${position}%` }}
          role="slider"
          tabIndex={0}
          aria-label="Compare original portrait and generated ASCII output"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={Math.round(position)}
          onKeyDown={handleKeyDown}
        >
          <div className="compare-handle__line" />
          <div className="compare-handle__knob" aria-hidden="true">
            <MoveHorizontal size={15} />
          </div>
        </div>
      </div>
    </div>
  );
}
