import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";

import { METHODS, references } from "../test/fixtures";
import { mockApi, renderApp } from "../test/utils";

beforeEach(() => {
  mockApi({
    "GET /api/v1/references": () => ({ body: references(true) }),
    "GET /api/v1/methods": () => ({ body: METHODS }),
  });
});

const article = () => document.querySelector("article.learn-article") as HTMLElement;

describe("learn page structure", () => {
  it("has a contents entry for every section, with matching labels and targets", () => {
    renderApp("/learn");
    const toc = screen.getByRole("navigation", { name: "On this page" });
    const links = within(toc).getAllByRole("link");
    const sections = [...article().querySelectorAll(":scope > section")];
    expect(links).toHaveLength(sections.length);
    links.forEach((link, i) => {
      const id = link.getAttribute("href")!.slice(1);
      const section = document.getElementById(id)!;
      expect(section).toBe(sections[i]);
      expect(within(section).getByRole("heading", { level: 2 })).toHaveTextContent(link.textContent!);
      expect(section).toHaveAccessibleName(link.textContent!);
    });
  });

  it("has no empty or duplicated sections", () => {
    renderApp("/learn");
    const headings = within(article()).getAllByRole("heading", { level: 2 }).map((h) => h.textContent);
    expect(new Set(headings).size).toBe(headings.length);
    for (const section of article().querySelectorAll(":scope > section")) {
      expect(section.querySelector("p, ul, ol, dl, table, figure")).not.toBeNull();
    }
  });

  it("does not skip heading levels", () => {
    renderApp("/learn");
    const levels = [...document.querySelectorAll("main h1, main h2, main h3, main h4, main h5, main h6")]
      .map((h) => Number(h.tagName[1]));
    expect(levels[0]).toBe(1);
    levels.forEach((level, i) => {
      if (i > 0) expect(level - levels[i - 1]).toBeLessThanOrEqual(1);
    });
  });

  it("labels diagrams as schematic and gives them text alternatives", () => {
    renderApp("/learn");
    const diagrams = within(article()).getAllByRole("img");
    expect(diagrams).toHaveLength(2);
    for (const svg of diagrams) {
      expect(svg.getAttribute("aria-label")).toMatch(/^Schematic diagram/);
      expect(svg.closest("figure")!.querySelector("figcaption")).toHaveTextContent(/^Schematic/);
    }
  });
});

describe("learn page content", () => {
  it("covers the required topics", () => {
    renderApp("/learn");
    const text = article().textContent!;
    for (const phrase of [
      /An RGB photograph alone cannot establish mineral composition/,
      /Multispectral/, /Hyperspectral/,
      /Ferrous iron/, /Molecular water/, /spectral signature/,
      /upper convex hull/, /Spectral Angle Mapper/, /Root mean square error/,
      /Interpolation does not create new spectral resolution/,
      /Atmosphere/, /space weathering/, /Mixing/,
      /not a probability or a confidence level/, /does not separate \(unmix\) a mixture/,
    ]) {
      expect(text, String(phrase)).toMatch(phrase);
    }
  });

  it("lists the eight reference spectra and the library's limits", () => {
    renderApp("/learn");
    const list = screen.getByRole("list", { name: "Reference spectra in the library" });
    expect(within(list).getAllByRole("listitem").map((li) => li.textContent)).toEqual([
      "Hematite (GDS27)", "Olivine (GDS71.b)", "Enstatite (NMNH128288)", "Labradorite (HS17.3B)",
      "Jarosite (JR2501)", "Kaolinite (KGa-1)", "Montmorillonite (SWy-1)", "Gypsum (HS333.3B)",
    ]);
    const text = article().textContent!;
    expect(text).toMatch(/small and experimental: eight spectra, chosen provisionally/);
    expect(text).toMatch(/not covered/);
    expect(text).toMatch(/nontronite/);
  });

  it("does not claim capabilities Spectra lacks", () => {
    renderApp("/learn");
    const text = article().textContent!;
    expect(text).toMatch(/Spectra does not\s+currently calculate band depths or band centres/);
    expect(text).not.toMatch(/\d+\s?%\s*(confidence|probab|certain)/i);
    expect(text).not.toMatch(/Spectra (identifies|confirms|detects|unmixes)\b/i);
  });
});

describe("learn page links", () => {
  it("links to the correct sources", () => {
    renderApp("/learn");
    // Scoped to the article: the site footer repeats the data-release link.
    const body = within(article());
    expect(body.getByRole("link", { name: "doi:10.3133/ds1035" })).toHaveAttribute("href", "https://doi.org/10.3133/ds1035");
    expect(body.getByRole("link", { name: "10.5066/F7RR1WDJ" })).toHaveAttribute("href", "https://doi.org/10.5066/F7RR1WDJ");
    expect(body.getByRole("link", { name: "laboratory versus spacecraft spectra" }))
      .toHaveAttribute("href", "#lab-vs-spacecraft");
  });

  it.each([
    ["reference library", "Reference library"],
    ["reflectance spectrum page", "Reflectance spectrum"],
    ["photograph page", "Planetary photograph"],
  ])("navigates to the %s", async (linkName, heading) => {
    const user = userEvent.setup();
    renderApp("/learn");
    await user.click(within(article()).getByRole("link", { name: linkName }));
    expect(await screen.findByRole("heading", { level: 1, name: heading })).toBeInTheDocument();
  });
});
