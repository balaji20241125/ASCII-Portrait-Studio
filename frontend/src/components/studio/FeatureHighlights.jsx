import { Cpu, SlidersHorizontal, Sparkles } from 'lucide-react';
import './FeatureHighlights.css';

const FEATURES = [
  {
    icon: Sparkles,
    title: 'Precision Character Ramps',
    description:
      'Designed for tonal portrait fidelity using balanced monospace luminance mapping.',
  },
  {
    icon: SlidersHorizontal,
    title: 'Modular Studio UI',
    description:
      'Clean React + Vite component architecture ready for width, contrast, and charset controls.',
  },
  {
    icon: Cpu,
    title: 'FastAPI Processing Layer',
    description:
      'Decoupled Python API routes and image-processing services prepared for Phase 2 integration.',
  },
];

/**
 * Compact 3-column summary of the application architecture and roadmap capabilities.
 */
export function FeatureHighlights() {
  return (
    <section className="features" aria-label="Architecture highlights">
      <div className="features__grid">
        {FEATURES.map(({ icon: Icon, title, description }) => (
          <article key={title} className="feature-card">
            <div className="feature-card__icon" aria-hidden="true">
              <Icon size={18} />
            </div>
            <h3 className="feature-card__title">{title}</h3>
            <p className="feature-card__desc">{description}</p>
          </article>
        ))}
      </div>
    </section>
  );
}
