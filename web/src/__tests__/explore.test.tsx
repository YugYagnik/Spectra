/**
 * Explore Library page.
 *
 * Entries mirror src/data/catalogue.py (names, classes, sample IDs, instrument
 * codes, archive records, labels) as serialised by GET /api/v1/references.
 * Valid-channel counts are those measured from the real archive; wavelength
 * ranges are shape-accurate test values.
 */
import { act, fireEvent, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import type { ReferenceEntry, ReferencesResponse } from "../api/types";
import { references } from "../test/fixtures";
import { mockApi, renderApp } from "../test/utils";

const LAB = "Laboratory reflectance of a prepared sample (USGS splib07). It is not equivalent to a remote or planetary observation.";
const ORIGIN = "unknown (not stated in the ASCII archive)";

function entry(over: Partial<ReferenceEntry> & Pick<ReferenceEntry, "key" | "display_name" | "mineral_class" | "sample_id">,
               loaded: boolean, nValid: number): ReferenceEntry {
  return {
    spectrometer_code: "BECKb", archive_record: 0, archive_title: "", composition_label: null, other_labels: [],
    origin: ORIGIN, uncertainty_notes: [], limitations: [LAB], loaded,
    n_channels: loaded ? 480 : null, n_valid_channels: loaded ? nValid : null,
    valid_wavelength_range_nm: loaded ? [221.1, 2976] : null, fwhm_range_nm: loaded ? [0.8, 32] : null,
    ...over,
  };
}

function library(available: boolean): ReferencesResponse {
  const base = references(available);
  return {
    ...base,
    references: [
      entry({ key: "hematite_gds27", display_name: "Hematite (GDS27)", mineral_class: "Oxide", sample_id: "GDS27",
              spectrometer_code: "BECKa", archive_record: 4865, archive_title: "Hematite GDS27 BECKa AREF" }, available, 474),
      entry({ key: "kaolinite_kga1", display_name: "Kaolinite (KGa-1)", mineral_class: "Silicate (phyllosilicate)",
              sample_id: "KGa-1", archive_record: 6043, archive_title: "Kaolinite KGa-1 (wxl) BECKb AREF",
              other_labels: ["(wxl)"] }, available, 478),
      entry({ key: "montmorillonite_swy1", display_name: "Montmorillonite (SWy-1)",
              mineral_class: "Silicate (phyllosilicate, smectite)", sample_id: "SWy-1", archive_record: 7333,
              archive_title: "Montmorillonite SWy-1 BECKb AREF" }, available, 478),
      entry({ key: "gypsum_hs333_3b", display_name: "Gypsum (HS333.3B)", mineral_class: "Sulfate", sample_id: "HS333.3B",
              spectrometer_code: "BECKa", archive_record: 4570, archive_title: "Gypsum HS333.3B (Selenite) BECKa AREF",
              other_labels: ["(Selenite)"] }, available, 477),
    ],
  };
}

/** Mineral names on the visible cards (the empty-state heading is not a card). */
const cardNames = () => [...document.querySelectorAll(".ref-grid h3")].map((h) => h.textContent);

describe("explore library", () => {
  it("shows a loading state, then the reference count from the API", async () => {
    let release!: () => void;
    const gate = new Promise<void>((r) => { release = r; });
    mockApi({ "GET /api/v1/references": async () => { await gate; return { body: library(true) }; } });
    renderApp("/explore");
    expect(screen.getByText("Loading the reference library…")).toBeInTheDocument();
    await act(async () => { release(); });
    expect(await screen.findByText(/4 of 4 reference spectra are loaded/)).toBeInTheDocument();
    expect(screen.getByText("Showing 4 of 4 reference spectra.")).toBeInTheDocument();
    expect(cardNames()).toEqual(["Hematite", "Kaolinite", "Montmorillonite", "Gypsum"]);
    expect(screen.queryByText("Loading the reference library…")).not.toBeInTheDocument();
  });

  it("explains an unreachable backend instead of showing an empty library", async () => {
    mockApi({ "GET /api/v1/references": () => { throw new TypeError("Failed to fetch"); } });
    renderApp("/explore");
    expect(await screen.findByText("The Spectra API could not be reached")).toBeInTheDocument();
    expect(screen.getByText(/Check that the backend is running/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
    expect(screen.queryByText(/Showing \d+ of/)).not.toBeInTheDocument();
    expect(screen.queryByText(/TypeError/)).not.toBeInTheDocument();
  });

  it("reports an empty catalogue as empty, not as a failed search", async () => {
    mockApi({ "GET /api/v1/references": () => ({ body: { ...library(true), references: [] } }) });
    renderApp("/explore");
    expect(await screen.findByText("The reference catalogue is empty")).toBeInTheDocument();
    expect(screen.queryByLabelText("Search")).not.toBeInTheDocument();
    expect(screen.queryByText("No reference matches your search")).not.toBeInTheDocument();
  });

  it("filters by broad class, combines it with search, and clears both", async () => {
    mockApi({ "GET /api/v1/references": () => ({ body: library(true) }) });
    const user = userEvent.setup();
    renderApp("/explore");
    await screen.findByText("Showing 4 of 4 reference spectra.");

    const select = screen.getByLabelText("Mineral class");
    const options = within(select).getAllByRole("option").map((o) => o.textContent);
    expect(options).toEqual(["All classes", "Oxide", "Silicate", "Sulfate"]);
    expect(screen.queryByRole("button", { name: "Clear search and filter" })).not.toBeInTheDocument();

    await user.selectOptions(select, "Silicate");
    expect(cardNames()).toEqual(["Kaolinite", "Montmorillonite"]);
    expect(screen.getByText("Showing 2 of 4 reference spectra.")).toBeInTheDocument();

    await user.type(screen.getByLabelText("Search"), "smectite");
    expect(cardNames()).toEqual(["Montmorillonite"]);

    await user.type(screen.getByLabelText("Search"), " zzz");
    expect(screen.getByText("No reference matches your search")).toBeInTheDocument();
    expect(cardNames()).toEqual([]);

    await user.click(screen.getByRole("button", { name: "Clear search and filter" }));
    expect(screen.getByText("Showing 4 of 4 reference spectra.")).toBeInTheDocument();
    expect(cardNames()).toHaveLength(4);
    expect(screen.getByLabelText("Search")).toHaveValue("");
    expect(select).toHaveValue("all");
    expect(screen.getByLabelText("Search")).toHaveFocus();
    expect(screen.queryByRole("button", { name: "Clear search and filter" })).not.toBeInTheDocument();
  });

  it("searches names, sample IDs, sub-classes and filename labels case-insensitively", async () => {
    mockApi({ "GET /api/v1/references": () => ({ body: library(true) }) });
    const user = userEvent.setup();
    renderApp("/explore");
    const search = await screen.findByLabelText("Search");
    for (const [q, expected] of [
      ["gypsum", ["Gypsum"]], ["kga-1", ["Kaolinite"]], ["PHYLLOSILICATE", ["Kaolinite", "Montmorillonite"]],
      ["(selenite)", ["Gypsum"]], ["beckb silicate", ["Kaolinite", "Montmorillonite"]],
    ] as const) {
      await user.clear(search);
      await user.type(search, q);
      expect(cardNames(), q).toEqual(expected);
    }
  });

  it("keeps card headings as real headings with a full-card button", async () => {
    mockApi({ "GET /api/v1/references": () => ({ body: library(true) }) });
    renderApp("/explore");
    await screen.findByText("Showing 4 of 4 reference spectra.");
    for (const heading of screen.getAllByRole("heading", { level: 3 })) {
      expect(heading.closest("button")).toBeNull();              // not hidden inside a button
      const card = heading.closest("article")!;
      expect(within(card).getByRole("button", { name: /: show details$/ })).toBeInTheDocument();
    }
  });

  it("shows only catalogue metadata, marking unknown and unavailable values", async () => {
    mockApi({ "GET /api/v1/references": () => ({ body: library(false) }) });
    const user = userEvent.setup();
    renderApp("/explore");
    await user.click(await screen.findByRole("button", { name: "Hematite (GDS27): show details" }));
    const dialog = screen.getByRole("dialog", { name: "Hematite (GDS27)" });
    const value = (label: string) => within(dialog).getByText(label).nextElementSibling?.textContent;
    expect(value("Sample ID")).toBe("GDS27");
    expect(value("Instrument")).toBe("Beckman spectrometer, code BECKa");
    expect(value("Archive record")).toBe("4865");
    expect(value("Composition label")).toBe("None in the filename");
    expect(value("Other labels")).toBe("None in the filename");
    expect(value("Origin")).toBe(ORIGIN);
    for (const label of ["Channels", "Wavelength coverage", "Bandpass (FWHM)"]) {
      expect(value(label)).toBe("Unavailable until the reference archive is installed");
    }
    expect(within(dialog).queryByText("Wavelength grid")).not.toBeInTheDocument();
    expect(within(dialog).getByText(/not equivalent to a remote or planetary observation/)).toBeInTheDocument();
  });

  it("shows channel, grid and label details when the archive is installed", async () => {
    mockApi({ "GET /api/v1/references": () => ({ body: library(true) }) });
    const user = userEvent.setup();
    renderApp("/explore");
    await user.click(await screen.findByRole("button", { name: "Gypsum (HS333.3B): show details" }));
    const dialog = screen.getByRole("dialog", { name: "Gypsum (HS333.3B)" });
    const value = (label: string) => within(dialog).getByText(label).nextElementSibling?.textContent;
    expect(value("Other labels")).toBe("(Selenite)");
    expect(value("Wavelength grid")).toBe("USGS Beckman grid (480 channels)");
    expect(value("Channels")).toBe("477 valid of 480");
  });

  it("locks page scrolling while the dialog is open and closes by button, backdrop or Escape", async () => {
    mockApi({ "GET /api/v1/references": () => ({ body: library(true) }) });
    const user = userEvent.setup();
    renderApp("/explore");
    const open = await screen.findByRole("button", { name: "Kaolinite (KGa-1): show details" });

    await user.click(open);
    expect(document.body.style.overflow).toBe("hidden");
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Close" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(document.body.style.overflow).toBe("");
    expect(open).toHaveFocus();

    await user.click(open);
    fireEvent.mouseDown(document.querySelector(".modal-backdrop")!);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

    await user.click(open);
    fireEvent.mouseDown(screen.getByRole("dialog"));             // inside the dialog: stays open
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(document.body.style.overflow).toBe("");
  });

  it("keeps Tab focus inside the dialog", async () => {
    mockApi({ "GET /api/v1/references": () => ({ body: library(true) }) });
    const user = userEvent.setup();
    renderApp("/explore");
    await user.click(await screen.findByRole("button", { name: "Kaolinite (KGa-1): show details" }));
    const dialog = screen.getByRole("dialog");
    const close = within(dialog).getByRole("button", { name: "Close" });
    await user.tab();
    expect(close).toHaveFocus();
    await user.tab();
    expect(close).toHaveFocus();                                  // only focusable control: focus wraps
  });

  it("states the scientific limits of the collection", async () => {
    mockApi({ "GET /api/v1/references": () => ({ body: library(true) }) });
    renderApp("/explore");
    expect(await screen.findByText(/small, provisional collection of 4 laboratory spectra/)).toBeInTheDocument();
    expect(screen.getByText(/does not represent every occurrence of that mineral/)).toBeInTheDocument();
    expect(screen.getByText(/They are not probabilities, and a close match is not a mineral identification/))
      .toBeInTheDocument();
  });
});
