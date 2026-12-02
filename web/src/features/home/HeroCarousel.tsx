import { useCallback, useEffect, useState, type KeyboardEvent } from "react";
import { Link } from "react-router";

import { Icon } from "../../components/ui/Icon";
import { usePrefersReducedMotion } from "../../hooks/usePrefersReducedMotion";
import { SLIDE_INTERVAL_MS, type Slide } from "./slides";

/**
 * Hero carousel.
 * - Advances every `interval` ms; pauses while hovered or while focus is inside.
 * - With prefers-reduced-motion it does not advance on its own (and CSS removes fades).
 * - A pause/play button satisfies WCAG 2.2.2 for auto-moving content.
 * - Inactive slides are hidden from assistive technology and the tab order.
 */
export function HeroCarousel({ slides, interval = SLIDE_INTERVAL_MS }: { slides: Slide[]; interval?: number }) {
  const [index, setIndex] = useState(0);
  const [hovered, setHovered] = useState(false);
  const [focused, setFocused] = useState(false);
  const [userPaused, setUserPaused] = useState(false);
  const reducedMotion = usePrefersReducedMotion();
  const count = slides.length;

  const go = useCallback((i: number) => setIndex(((i % count) + count) % count), [count]);
  const autoplay = !reducedMotion && !userPaused && !hovered && !focused && count > 1;

  useEffect(() => {
    if (!autoplay) return;
    const id = window.setTimeout(() => setIndex((i) => (i + 1) % count), interval);
    return () => window.clearTimeout(id);
  }, [autoplay, index, interval, count]);

  const onKeyDown = (e: KeyboardEvent<HTMLElement>) => {
    if (e.key === "ArrowRight") { e.preventDefault(); go(index + 1); }
    if (e.key === "ArrowLeft") { e.preventDefault(); go(index - 1); }
  };

  const paused = !autoplay;
  return (
    <section
      className="hero"
      aria-roledescription="carousel"
      aria-label="Featured"
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
      onFocus={() => setFocused(true)}
      onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setFocused(false); }}
      onKeyDown={onKeyDown}
      data-autoplay={autoplay}
    >
      <div className="hero-track" aria-live={autoplay ? "off" : "polite"}>
        {slides.map((slide, i) => {
          const active = i === index;
          const Heading = i === 0 ? "h1" : "h2";
          return (
            <div
              key={slide.id}
              className="hero-slide"
              data-active={active}
              role="group"
              aria-roledescription="slide"
              aria-label={`${i + 1} of ${count}: ${slide.title}`}
              aria-hidden={!active}
              inert={!active}
            >
              <img src={slide.image} alt={slide.alt} loading={i === 0 ? "eager" : "lazy"}
                   decoding="async" fetchPriority={i === 0 ? "high" : "low"} />
              <div className="hero-copy">
                <p className="eyebrow">{slide.eyebrow}</p>
                <Heading>{slide.title}</Heading>
                <p>{slide.body}</p>
                <div className="row">
                  <Link className="btn btn-primary" to={slide.cta.to} tabIndex={active ? 0 : -1}>
                    {slide.cta.label} <Icon name="arrow" size={18} />
                  </Link>
                </div>
                <p className="hero-credit">Illustration, not a spacecraft image.</p>
              </div>
            </div>
          );
        })}
      </div>

      <div className="hero-controls">
        <button type="button" className="icon-btn" aria-label="Previous slide" onClick={() => go(index - 1)}>
          <Icon name="prev" />
        </button>
        <div className="hero-dots" role="group" aria-label="Choose slide">
          {slides.map((slide, i) => (
            <button key={slide.id} type="button" className="hero-dot"
                    aria-label={`Show slide ${i + 1}: ${slide.title}`}
                    aria-current={i === index ? "true" : undefined}
                    onClick={() => go(i)}>
              <span />
            </button>
          ))}
        </div>
        <button type="button" className="icon-btn" aria-label="Next slide" onClick={() => go(index + 1)}>
          <Icon name="next" />
        </button>
        <button type="button" className="icon-btn"
                aria-label={userPaused ? "Resume automatic slide rotation" : "Pause automatic slide rotation"}
                aria-pressed={userPaused}
                onClick={() => setUserPaused((p) => !p)}
                disabled={reducedMotion}>
          <Icon name={userPaused ? "play" : "pause"} />
        </button>
        <span className="hero-status" aria-hidden="true">{index + 1} / {count}</span>
        <span className="visually-hidden" role="status">
          {reducedMotion ? "Automatic rotation is off because reduced motion is preferred."
            : paused ? "Automatic rotation paused." : ""}
        </span>
      </div>
    </section>
  );
}
