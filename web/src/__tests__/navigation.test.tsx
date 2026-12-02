import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { METHODS, references } from "../test/fixtures";
import { mockApi, renderApp } from "../test/utils";

function stubPages() {
  mockApi({
    "GET /api/v1/references": () => ({ body: references(true) }),
    "GET /api/v1/methods": () => ({ body: METHODS }),
  });
}

describe("navigation and routing", () => {
  it.each([
    ["/", /Read what reflected light says about a surface/],
    ["/analyse/photograph", /^Planetary photograph$/],
    ["/analyse/spectrum", /^Reflectance spectrum$/],
    ["/explore", /^Reference library$/],
    ["/learn", /^Methods and sources$/],
  ])("renders %s", async (route, heading) => {
    stubPages();
    renderApp(route);
    expect(await screen.findByRole("heading", { level: 1, name: heading })).toBeInTheDocument();
  });

  it("shows sections in order and marks the active page", () => {
    stubPages();
    renderApp("/analyse/spectrum");
    const nav = screen.getByRole("navigation", { name: "Main navigation" });
    const links = within(nav).getAllByRole("link").map((l) => l.textContent?.trim());
    expect(links).toEqual(["Home", "Planetary Photograph", "Reflectance Spectrum", "Reference Library", "Methods and Sources"]);
    expect(within(nav).getByRole("link", { name: "Reflectance Spectrum" })).toHaveAttribute("aria-current", "page");
    expect(within(nav).getByRole("link", { name: "Home" })).not.toHaveAttribute("aria-current");
    for (const t of ["Analyse", "Explore", "Learn"]) expect(within(nav).getByText(t)).toBeInTheDocument();
  });

  it("navigates when a sidebar link is clicked", async () => {
    stubPages();
    const user = userEvent.setup();
    renderApp("/");
    const nav = screen.getByRole("navigation", { name: "Main navigation" });
    await user.click(within(nav).getByRole("link", { name: "Methods and Sources" }));
    expect(await screen.findByRole("heading", { level: 1, name: "Methods and sources" })).toBeInTheDocument();
    expect(within(nav).getByRole("link", { name: "Methods and Sources" })).toHaveAttribute("aria-current", "page");
  });

  it("shows a not-found page for unknown routes", () => {
    stubPages();
    renderApp("/nowhere");
    expect(screen.getByRole("heading", { name: "Page not found" })).toBeInTheDocument();
  });

  it("reports the API connection status", async () => {
    stubPages();
    renderApp("/learn");
    expect(await screen.findByText(/API connected/)).toBeInTheDocument();
    expect(screen.getByText(/Reference archive installed/)).toBeInTheDocument();
  });

  it("reports an unreachable API without technical details", async () => {
    mockApi({ "GET /api/health": () => { throw new TypeError("Failed to fetch"); } });
    renderApp("/learn");
    expect(await screen.findByText(/API unavailable/)).toBeInTheDocument();
    expect(screen.queryByText(/TypeError/)).not.toBeInTheDocument();
  });

  it("makes every home feature block a single link", () => {
    stubPages();
    renderApp("/");
    for (const [name, href] of [
      [/Planetary Photograph Upload a colour image/, "/analyse/photograph"],
      [/Reflectance Spectrum Upload a reflectance spectrum/, "/analyse/spectrum"],
      [/Explore Library/, "/explore"],
      [/^Learn How spectra/, "/learn"],
    ] as const) {
      expect(screen.getByRole("link", { name })).toHaveAttribute("href", href);
    }
  });
});

describe("responsive navigation", () => {
  it("opens and closes the mobile menu", async () => {
    stubPages();
    const user = userEvent.setup();
    renderApp("/");
    const button = screen.getByRole("button", { name: "Open navigation menu" });
    expect(button).toHaveAttribute("aria-expanded", "false");
    expect(button).toHaveAttribute("aria-controls", "site-nav");
    const sidebar = document.getElementById("site-nav")!;
    expect(sidebar).toHaveAttribute("data-open", "false");

    await user.click(button);
    expect(screen.getByRole("button", { name: "Close navigation menu" })).toHaveAttribute("aria-expanded", "true");
    expect(sidebar).toHaveAttribute("data-open", "true");
    expect(within(sidebar).getByRole("link", { name: "Home" })).toHaveFocus();

    await user.keyboard("{Escape}");
    expect(sidebar).toHaveAttribute("data-open", "false");
    expect(screen.getByRole("button", { name: "Open navigation menu" })).toHaveFocus();
  });

  it("closes the mobile menu after navigating", async () => {
    stubPages();
    const user = userEvent.setup();
    renderApp("/");
    await user.click(screen.getByRole("button", { name: "Open navigation menu" }));
    const sidebar = document.getElementById("site-nav")!;
    await user.click(within(sidebar).getByRole("link", { name: "Reference Library" }));
    expect(await screen.findByRole("heading", { level: 1, name: "Reference library" })).toBeInTheDocument();
    expect(sidebar).toHaveAttribute("data-open", "false");
  });
});
