/**
 * Planetary Photograph workflow.
 *
 * jsdom cannot decode images or read canvas pixels, so `Image` and
 * `HTMLCanvasElement.prototype.getContext` are replaced with controlled fakes.
 * The page and the statistics code run unchanged.
 */
import { act, fireEvent, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  checkImageFile,
  computeImageStats,
  describeImage,
  measureImage,
  NoVisiblePixelsError,
  type ContextFactory,
} from "../features/photo/imageInspection";
import { mockApi, renderApp } from "../test/utils";

type Decode = { kind: "load"; width: number; height: number } | { kind: "error" };

let decode: Decode;
let pixels: Uint8ClampedArray;
let readFails: boolean;
let canvasSizes: [number, number][];

class FakeImage {
  onload: (() => void) | null = null;
  onerror: (() => void) | null = null;
  naturalWidth = 0;
  naturalHeight = 0;
  set src(_url: string) {
    setTimeout(() => {
      if (decode.kind === "error") {
        this.onerror?.();
        return;
      }
      this.naturalWidth = decode.width;
      this.naturalHeight = decode.height;
      this.onload?.();
    }, 0);
  }
}

function png(name = "mars.png", type = "image/png") {
  return new File(["png-bytes"], name, { type });
}

beforeEach(() => {
  decode = { kind: "load", width: 2, height: 1 };
  pixels = new Uint8ClampedArray([200, 100, 50, 255, 100, 50, 25, 255]);
  readFails = false;
  canvasSizes = [];
  vi.stubGlobal("Image", FakeImage);
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockImplementation(function (this: HTMLCanvasElement) {
    canvasSizes.push([this.width, this.height]);
    return {
      drawImage: () => {},
      getImageData: () => {
        if (readFails) throw new DOMException("The canvas is too large.", "IndexSizeError");
        return { data: pixels };
      },
    };
  } as unknown as HTMLCanvasElement["getContext"]);
  mockApi({});
});

describe("photograph page", () => {
  it("measures an uploaded photograph from its pixel values", async () => {
    const user = userEvent.setup();
    renderApp("/analyse/photograph");
    await user.upload(screen.getByLabelText("Photograph file"), png());

    const region = await screen.findByRole("region", { name: "Image inspection" });
    expect(screen.getByText("2 × 1 pixels (0.00 MP)")).toBeInTheDocument();
    const means = within(region).getAllByRole("definition").map((d) => d.firstChild?.textContent);
    expect(means.slice(0, 3)).toEqual(["150.0", "75.0", "37.5"]);        // (200+100)/2, (100+50)/2, (50+25)/2
    expect(within(region).getByText(/The red channel is on average brighter than the blue channel \(150 vs 38/))
      .toBeInTheDocument();
    expect(within(region).getByText(/Measured on 2 visible pixels\./)).toBeInTheDocument();
    expect(within(region).getByRole("img", { name: /Brightness histogram/ })).toBeInTheDocument();
    expect(within(region).queryByText(/mineral/i)).not.toBeInTheDocument();
    expect(canvasSizes).toEqual([[2, 1]]);
  });

  it("scales very large images for statistics and says the results are approximate", async () => {
    decode = { kind: "load", width: 4096, height: 2048 };
    const user = userEvent.setup();
    renderApp("/analyse/photograph");
    await user.upload(screen.getByLabelText("Photograph file"), png());
    expect(await screen.findByText(/scaled to 1024 × 512 pixels, so they are approximate/)).toBeInTheDocument();
    expect(screen.getByText("4096 × 2048 pixels (8.39 MP)")).toBeInTheDocument();
    expect(canvasSizes).toEqual([[1024, 512]]);
  });

  it("handles a file that cannot be decoded, without a broken preview", async () => {
    decode = { kind: "error" };
    const user = userEvent.setup();
    renderApp("/analyse/photograph");
    await user.upload(screen.getByLabelText("Photograph file"), png("broken.png"));
    expect(await screen.findByText("Inspection failed")).toBeInTheDocument();
    expect(screen.getByText("No preview: this file could not be decoded.")).toBeInTheDocument();
    expect(screen.queryByRole("img", { name: /Uploaded photograph/ })).not.toBeInTheDocument();
    expect(screen.getByText("broken.png")).toBeInTheDocument();             // file details still shown
    await user.click(screen.getByRole("button", { name: "Remove" }));
    expect(screen.getByLabelText("Photograph file")).toBeInTheDocument();
    expect(screen.queryByText("Inspection failed")).not.toBeInTheDocument();
  });

  it("explains when pixel values cannot be read instead of spinning forever", async () => {
    readFails = true;
    const user = userEvent.setup();
    renderApp("/analyse/photograph");
    await user.upload(screen.getByLabelText("Photograph file"), png());
    expect(await screen.findByText("Pixel statistics unavailable")).toBeInTheDocument();
    expect(screen.getByText(/could not be read. The image may be too large/)).toBeInTheDocument();
    expect(screen.queryByText("Reading the image…")).not.toBeInTheDocument();
    expect(screen.getByText("2 × 1 pixels (0.00 MP)")).toBeInTheDocument();
  });

  it("reports a fully transparent image honestly", async () => {
    pixels = new Uint8ClampedArray(8);                                       // two pixels, alpha 0
    const user = userEvent.setup();
    renderApp("/analyse/photograph");
    await user.upload(screen.getByLabelText("Photograph file"), png());
    expect(await screen.findByText("Pixel statistics unavailable")).toBeInTheDocument();
    expect(screen.getByText(/Every pixel is fully transparent/)).toBeInTheDocument();
  });

  it("accepts a dropped file", async () => {
    renderApp("/analyse/photograph");
    fireEvent.drop(screen.getByTestId("dropzone"), { dataTransfer: { files: [png("dropped.png")] } });
    expect(screen.getByRole("img", { name: "Uploaded photograph: dropped.png" })).toBeInTheDocument();
    expect(await screen.findByRole("region", { name: "Image inspection" })).toBeInTheDocument();
  });

  it("keeps the drop highlight while the pointer moves over the zone's children", () => {
    renderApp("/analyse/photograph");
    const zone = screen.getByTestId("dropzone");
    fireEvent.dragOver(zone);
    expect(zone).toHaveAttribute("data-drag", "true");
    const child = within(zone).getByRole("button", { name: "Choose a file" });
    act(() => { zone.dispatchEvent(new MouseEvent("dragleave", { bubbles: true, relatedTarget: child })); });
    expect(zone).toHaveAttribute("data-drag", "true");
    act(() => { zone.dispatchEvent(new MouseEvent("dragleave", { bubbles: true, relatedTarget: document.body })); });
    expect(zone).toHaveAttribute("data-drag", "false");
  });

  it("rejects an oversized photograph", async () => {
    const big = png("huge.png");
    Object.defineProperty(big, "size", { value: 25 * 1024 * 1024 + 1 });
    const user = userEvent.setup();
    renderApp("/analyse/photograph");
    await user.upload(screen.getByLabelText("Photograph file"), big);
    expect(screen.getByRole("alert")).toHaveTextContent(/larger than the 25 MB limit/);
    expect(screen.queryByRole("img", { name: /Uploaded photograph/ })).not.toBeInTheDocument();
  });

  it("replaces the image with a keyboard-reachable button and keeps it when a replacement is rejected", async () => {
    const user = userEvent.setup({ applyAccept: false });
    renderApp("/analyse/photograph");
    await user.upload(screen.getByLabelText("Photograph file"), png("first.png"));
    await screen.findByRole("region", { name: "Image inspection" });

    const replace = screen.getByRole("button", { name: "Replace" });
    expect(replace.tagName).toBe("BUTTON");
    expect(screen.getByLabelText("Replace photograph")).toHaveAttribute("tabindex", "-1");

    await user.upload(screen.getByLabelText("Replace photograph"), new File(["x"], "scan.tif", { type: "image/tiff" }));
    expect(screen.getByRole("alert")).toHaveTextContent(/not a supported image.*The current photograph is unchanged/);
    expect(screen.getByRole("img", { name: "Uploaded photograph: first.png" })).toBeInTheDocument();

    decode = { kind: "load", width: 3, height: 3 };
    await user.upload(screen.getByLabelText("Replace photograph"), png("second.jpg", "image/jpeg"));
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Uploaded photograph: second.jpg" })).toBeInTheDocument();
    expect(screen.queryByText("2 × 1 pixels (0.00 MP)")).not.toBeInTheDocument();   // no stale result
    expect(await screen.findByText("3 × 3 pixels (0.00 MP)")).toBeInTheDocument();
  });

  it("accepts a supported extension when the browser reports no file type", async () => {
    const user = userEvent.setup({ applyAccept: false });
    renderApp("/analyse/photograph");
    await user.upload(screen.getByLabelText("Photograph file"), new File(["x"], "europa.webp", { type: "" }));
    expect(screen.getByRole("img", { name: "Uploaded photograph: europa.webp" })).toBeInTheDocument();
    expect(screen.getByText("not reported by the browser")).toBeInTheDocument();
  });

  it("states that advanced analysis is unavailable and that photographs cannot establish composition", () => {
    renderApp("/analyse/photograph");
    expect(screen.getByRole("button", { name: "Run advanced analysis" })).toBeDisabled();
    expect(screen.getByText(/no result is invented in their place/)).toBeInTheDocument();
    expect(screen.getByText("Mineral composition.")).toBeInTheDocument();
  });
});

describe("image statistics edge cases", () => {
  const px = (...rgba: number[][]) => new Uint8ClampedArray(rgba.flat());

  it("excludes fully transparent pixels from colour and clipping statistics", () => {
    const s = computeImageStats(px([100, 100, 100, 255], [0, 0, 0, 0], [0, 0, 0, 0], [50, 50, 50, 128]), 2, 2);
    expect(s.pixelsAnalysed).toBe(2);
    expect(s.channels.red.mean).toBe(75);
    expect(s.clippedLow).toBe(0);                    // transparent pixels are not "pure black"
    expect(s.histogram.reduce((a, b) => a + b, 0)).toBe(2);
    expect(s.fullyTransparent).toBe(0.5);
    expect(s.transparent).toBe(0.75);
    const notes = describeImage(s).join(" ");
    expect(notes).toMatch(/50\.0% of pixels are fully transparent and were left out/);
    expect(notes).toMatch(/25\.0% of pixels are partly transparent/);
  });

  it("refuses to invent statistics for an image with no visible pixels", () => {
    expect(() => computeImageStats(px([0, 0, 0, 0]), 1, 1)).toThrow(NoVisiblePixelsError);
  });

  it("measures a 1 × 1 image and rejects zero dimensions", () => {
    const factory: ContextFactory = () => ({
      drawImage: () => {},
      getImageData: () => ({ data: px([10, 20, 30, 255]) }) as ImageData,
    });
    const one = measureImage({ naturalWidth: 1, naturalHeight: 1 } as never, factory);
    expect(one.stats?.channels.blue.mean).toBe(30);
    expect(one.note).toBeNull();
    expect(() => measureImage({ naturalWidth: 0, naturalHeight: 0 } as never, factory)).toThrow(/no pixel dimensions/);
  });

  it("scales an extremely elongated image without producing an empty canvas", () => {
    const sizes: [number, number][] = [];
    const factory: ContextFactory = (w, h) => {
      sizes.push([w, h]);
      return { drawImage: () => {}, getImageData: () => ({ data: new Uint8ClampedArray(w * h * 4).fill(255) }) as ImageData };
    };
    const m = measureImage({ naturalWidth: 20000, naturalHeight: 3 } as never, factory);
    expect(sizes).toEqual([[1024, 1]]);
    expect(m.width).toBe(20000);
    expect(m.stats?.pixelsAnalysed).toBe(1024);
  });

  it("reports missing canvas support", () => {
    const m = measureImage({ naturalWidth: 4, naturalHeight: 4 } as never, () => null);
    expect(m.stats).toBeNull();
    expect(m.note).toMatch(/cannot read pixel values/);
  });

  it("accepts files without a MIME type only when the extension is supported", () => {
    expect(checkImageFile(new File(["x"], "a.png", { type: "" })).ok).toBe(true);
    expect(checkImageFile(new File(["x"], "a.gif", { type: "" })).ok).toBe(false);
    expect(checkImageFile(new File(["x"], "a", { type: "" })).ok).toBe(false);
  });
});
