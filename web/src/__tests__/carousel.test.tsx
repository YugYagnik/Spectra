import { act, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { HeroCarousel } from "../features/home/HeroCarousel";
import { SLIDE_INTERVAL_MS, SLIDES } from "../features/home/slides";
import { motion } from "../test/motion";

function renderCarousel() {
  return render(<MemoryRouter><HeroCarousel slides={SLIDES} /></MemoryRouter>);
}

function activeTitle() {
  const active = document.querySelector('.hero-slide[data-active="true"]');
  return active?.querySelector("h1, h2")?.textContent;
}

describe("hero carousel", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  it("advances automatically every 30 seconds", () => {
    expect(SLIDE_INTERVAL_MS).toBe(30_000);
    renderCarousel();
    expect(activeTitle()).toBe(SLIDES[0].title);
    act(() => { vi.advanceTimersByTime(29_000); });
    expect(activeTitle()).toBe(SLIDES[0].title);
    act(() => { vi.advanceTimersByTime(1_000); });
    expect(activeTitle()).toBe(SLIDES[1].title);
    // Each 30 s step is scheduled when the previous slide has rendered, so time
    // is advanced one interval at a time, letting React commit in between.
    for (let i = 2; i <= SLIDES.length; i++) {
      act(() => { vi.advanceTimersByTime(30_000); });
      expect(activeTitle()).toBe(SLIDES[i % SLIDES.length].title);
    }
    expect(activeTitle()).toBe(SLIDES[0].title);            // wrapped around
  });

  it("has previous, next and indicator controls", () => {
    renderCarousel();
    fireEvent.click(screen.getByRole("button", { name: "Next slide" }));
    expect(activeTitle()).toBe(SLIDES[1].title);
    fireEvent.click(screen.getByRole("button", { name: "Previous slide" }));
    fireEvent.click(screen.getByRole("button", { name: "Previous slide" }));
    expect(activeTitle()).toBe(SLIDES[SLIDES.length - 1].title);
    const dot = screen.getByRole("button", { name: `Show slide 3: ${SLIDES[2].title}` });
    fireEvent.click(dot);
    expect(activeTitle()).toBe(SLIDES[2].title);
    expect(dot).toHaveAttribute("aria-current", "true");
  });

  it("supports arrow keys", () => {
    renderCarousel();
    const region = screen.getByRole("region", { name: "Featured" });
    fireEvent.keyDown(region, { key: "ArrowRight" });
    expect(activeTitle()).toBe(SLIDES[1].title);
    fireEvent.keyDown(region, { key: "ArrowLeft" });
    expect(activeTitle()).toBe(SLIDES[0].title);
  });

  it("pauses while hovered and resumes afterwards", () => {
    renderCarousel();
    const region = screen.getByRole("region", { name: "Featured" });
    fireEvent.mouseEnter(region);
    act(() => { vi.advanceTimersByTime(90_000); });
    expect(activeTitle()).toBe(SLIDES[0].title);
    fireEvent.mouseLeave(region);
    act(() => { vi.advanceTimersByTime(30_000); });
    expect(activeTitle()).toBe(SLIDES[1].title);
  });

  it("pauses while keyboard focus is inside", () => {
    renderCarousel();
    act(() => { screen.getByRole("button", { name: "Next slide" }).focus(); });
    act(() => { vi.advanceTimersByTime(90_000); });
    expect(activeTitle()).toBe(SLIDES[0].title);
  });

  it("can be paused with the pause button", () => {
    renderCarousel();
    fireEvent.click(screen.getByRole("button", { name: "Pause automatic slide rotation" }));
    act(() => { (document.activeElement as HTMLElement | null)?.blur(); });
    fireEvent.blur(screen.getByRole("region", { name: "Featured" }));
    act(() => { vi.advanceTimersByTime(90_000); });
    expect(activeTitle()).toBe(SLIDES[0].title);
    expect(screen.getByRole("button", { name: "Resume automatic slide rotation" })).toHaveAttribute("aria-pressed", "true");
  });

  it("does not rotate when reduced motion is preferred", () => {
    motion.reduce = true;
    renderCarousel();
    act(() => { vi.advanceTimersByTime(120_000); });
    expect(activeTitle()).toBe(SLIDES[0].title);
    expect(screen.getByRole("region", { name: "Featured" })).toHaveAttribute("data-autoplay", "false");
    expect(screen.getByText(/reduced motion is preferred/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Next slide" }));   // manual control still works
    expect(activeTitle()).toBe(SLIDES[1].title);
  });

  it("gives each slide a CTA, alt text and lazy loading after the first", () => {
    renderCarousel();
    const slides = document.querySelectorAll(".hero-slide");
    expect(slides).toHaveLength(SLIDES.length);
    slides.forEach((slide, i) => {
      const img = slide.querySelector("img")!;
      expect(img.getAttribute("alt")).toMatch(/^Illustration of/);
      expect(img).toHaveAttribute("loading", i === 0 ? "eager" : "lazy");
      const cta = slide.querySelector("a")!;
      expect(cta).toHaveAttribute("href", SLIDES[i].cta.to);
      expect(cta).toHaveAttribute("tabindex", i === 0 ? "0" : "-1");
      expect(slide).toHaveAttribute("aria-hidden", i === 0 ? "false" : "true");
    });
  });
});
