import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { references } from "../test/fixtures";
import { apiError, mockApi, renderApp } from "../test/utils";

describe("reference library", () => {
  it("lists references from the API with search and filter", async () => {
    mockApi({ "GET /api/v1/references": () => ({ body: references(true) }) });
    const user = userEvent.setup();
    renderApp("/explore");
    expect(await screen.findByText("Reference archive installed")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Kaolinite" })).toBeInTheDocument();
    expect(screen.getByText("Showing 3 of 3 reference spectra.")).toBeInTheDocument();

    await user.type(screen.getByLabelText("Search"), "GDS27");
    expect(screen.getByText("Showing 1 of 3 reference spectra.")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Hematite" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Kaolinite" })).not.toBeInTheDocument();

    await user.clear(screen.getByLabelText("Search"));
    await user.selectOptions(screen.getByLabelText("Mineral class"), "Sulfate");
    expect(screen.getByText("Showing 1 of 3 reference spectra.")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Gypsum" })).toBeInTheDocument();

    await user.type(screen.getByLabelText("Search"), "zzz");
    expect(screen.getByText("No reference matches your search")).toBeInTheDocument();
  });

  it("opens an accessible detail dialog", async () => {
    mockApi({ "GET /api/v1/references": () => ({ body: references(true) }) });
    const user = userEvent.setup();
    renderApp("/explore");
    const card = await screen.findByRole("button", { name: "Kaolinite (KGa-1): show details" });
    await user.click(card);
    const dialog = screen.getByRole("dialog", { name: "Kaolinite (KGa-1)" });
    expect(within(dialog).getByText("KGa-1")).toBeInTheDocument();
    expect(within(dialog).getByText("478 valid of 480")).toBeInTheDocument();
    expect(within(dialog).getByText("205.1 – 2976.0 nm (valid channels)")).toBeInTheDocument();
    expect(within(dialog).getByText(/not equivalent to a remote or planetary observation/)).toBeInTheDocument();
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(card).toHaveFocus();
  });

  it("handles a missing archive gracefully", async () => {
    mockApi({ "GET /api/v1/references": () => ({ body: references(false) }) });
    renderApp("/explore");
    expect(await screen.findByText("Reference archive not installed")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Kaolinite" })).toBeInTheDocument();
    expect(screen.getAllByText("Channel data unavailable")).toHaveLength(3);
  });

  it("shows API errors with a retry", async () => {
    let fail = true;
    mockApi({ "GET /api/v1/references": () => (fail ? apiError(500, "internal_error", "An unexpected internal error occurred.") : { body: references(true) }) });
    const user = userEvent.setup();
    renderApp("/explore");
    expect(await screen.findByText("The server encountered an unexpected error")).toBeInTheDocument();
    fail = false;
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("Reference archive installed")).toBeInTheDocument();
  });
});

describe("planetary photograph", () => {
  it("rejects unsupported formats with a clear message", async () => {
    mockApi({});
    const user = userEvent.setup({ applyAccept: false });
    renderApp("/analyse/photograph");
    await user.upload(screen.getByLabelText("Photograph file"), new File(["x"], "scan.tif", { type: "image/tiff" }));
    expect(await screen.findByText(/not a supported image/)).toBeInTheDocument();
    expect(screen.getByText(/TIFF and RAW files cannot be displayed/)).toBeInTheDocument();
  });

  it("previews an image, lists metadata and supports remove", async () => {
    mockApi({});
    const user = userEvent.setup();
    renderApp("/analyse/photograph");
    await user.upload(screen.getByLabelText("Photograph file"), new File(["png-bytes"], "mars.png", { type: "image/png" }));
    expect(screen.getByRole("img", { name: "Uploaded photograph: mars.png" })).toHaveAttribute("src", "blob:test-preview");
    expect(screen.getByText("image/png")).toBeInTheDocument();
    expect(screen.getByText("9 B")).toBeInTheDocument();
    expect(screen.getByText("Not available")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Run advanced analysis" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Remove" }));
    expect(screen.queryByRole("img", { name: /Uploaded photograph/ })).not.toBeInTheDocument();
    expect(screen.getByLabelText("Photograph file")).toBeInTheDocument();
  });

  it("states what a photograph cannot establish", () => {
    mockApi({});
    renderApp("/analyse/photograph");
    expect(screen.getByRole("heading", { name: "What it cannot establish" })).toBeInTheDocument();
    expect(screen.getByText("Mineral composition.")).toBeInTheDocument();
  });
});
