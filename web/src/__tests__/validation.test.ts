import { describe, expect, it } from "vitest";

import { ApiError, apiUrl, matchForm, request } from "../api/client";
import { niceTicks } from "../components/charts/LineChart";
import { checkImageFile, computeImageStats, describeImage, MAX_IMAGE_BYTES } from "../features/photo/imageInspection";
import { checkCsvFile, fmtSig } from "../features/spectrum/format";
import { DEFAULT_SETTINGS } from "../features/spectrum/SettingsForm";
import { apiError, mockApi } from "../test/utils";

function fileOfSize(name: string, type: string, size: number) {
  const f = new File(["x"], name, { type });
  Object.defineProperty(f, "size", { value: size });
  return f;
}

describe("CSV upload checks", () => {
  it("accepts a CSV", () => {
    expect(checkCsvFile(fileOfSize("a.csv", "text/csv", 100))).toEqual({ ok: true });
    expect(checkCsvFile(fileOfSize("A.CSV", "", 100)).ok).toBe(true);
  });
  it.each([
    ["a.txt", 100, /not a CSV file/],
    ["a.csv", 0, /empty/],
    ["a.csv", 3 * 1024 * 1024, /larger than the 2 MB upload limit/],
  ])("rejects %s (%i bytes)", (name, size, message) => {
    const r = checkCsvFile(fileOfSize(name, "text/csv", size));
    expect(r.ok).toBe(false);
    if (!r.ok) expect(r.message).toMatch(message);
  });
});

describe("photograph upload checks", () => {
  it.each([["m.png", "image/png"], ["m.JPG", "image/jpeg"], ["m.jpeg", "image/jpeg"], ["m.webp", "image/webp"]])(
    "accepts %s", (name, type) => {
      expect(checkImageFile(fileOfSize(name, type, 1000)).ok).toBe(true);
    });
  it.each([
    ["m.tif", "image/tiff", /not a supported image/],
    ["m.gif", "image/gif", /not a supported image/],
    ["m.png", "text/plain", /not a supported image/],
    ["m.txt", "image/png", /not a supported image/],
  ])("rejects %s as %s", (name, type, msg) => {
    const r = checkImageFile(fileOfSize(name, type, 1000));
    expect(r.ok).toBe(false);
    if (!r.ok) expect(r.message).toMatch(msg);
  });
  it("rejects empty and oversized images", () => {
    expect(checkImageFile(fileOfSize("m.png", "image/png", 0)).ok).toBe(false);
    const big = checkImageFile(fileOfSize("m.png", "image/png", MAX_IMAGE_BYTES + 1));
    expect(big.ok).toBe(false);
    if (!big.ok) expect(big.message).toMatch(/25 MB limit/);
  });
});

describe("image statistics", () => {
  const px = (...rgba: number[][]) => new Uint8ClampedArray(rgba.flat());

  it("measures channels, clipping and histogram", () => {
    const s = computeImageStats(px([255, 0, 0, 255], [0, 0, 0, 255], [100, 100, 100, 255], [200, 50, 50, 128]), 2, 2);
    expect(s.pixelsAnalysed).toBe(4);
    expect(s.channels.red.mean).toBeCloseTo((255 + 0 + 100 + 200) / 4);
    expect(s.channels.red.max).toBe(255);
    expect(s.clippedHigh).toBe(0.25);
    expect(s.clippedLow).toBe(0.25);
    expect(s.transparent).toBe(0.25);
    expect(s.greyscale).toBe(false);
    expect(s.histogram.reduce((a, b) => a + b, 0)).toBe(4);
  });

  it("recognises greyscale images and never mentions minerals", () => {
    const s = computeImageStats(px([10, 10, 10, 255], [200, 201, 200, 255]), 2, 1);
    expect(s.greyscale).toBe(true);
    const notes = describeImage(s).join(" ");
    expect(notes).toMatch(/greyscale/);
    expect(notes.toLowerCase()).not.toMatch(/mineral|composition is|identif/);
  });
});

describe("display formatting", () => {
  it("formats scores to four significant figures", () => {
    expect(fmtSig(0.0028062157)).toBe("0.002806");
    expect(fmtSig(0.14707)).toBe("0.1471");
    expect(fmtSig(null)).toBe("–");
  });
  it("produces chart ticks inside the range", () => {
    const t = niceTicks(205, 2976, 6);
    expect(t[0]).toBeGreaterThanOrEqual(205);
    expect(t[t.length - 1]).toBeLessThanOrEqual(2976);
  });
});

describe("API base URL", () => {
  it("uses same-origin paths by default", () => {
    expect(apiUrl("/api/health")).toBe("/api/health");
    expect(apiUrl("/api/health", "")).toBe("/api/health");
    expect(apiUrl("/api/health", "   ")).toBe("/api/health");
  });
  it("joins a separately hosted API without doubled slashes", () => {
    expect(apiUrl("/api/v1/references", "https://api.example.org")).toBe("https://api.example.org/api/v1/references");
    expect(apiUrl("/api/v1/references", "https://api.example.org///")).toBe("https://api.example.org/api/v1/references");
    expect(apiUrl("api/health", "https://api.example.org")).toBe("https://api.example.org/api/health");
  });
});

describe("API client", () => {
  it("turns the backend error format into ApiError", async () => {
    mockApi({ "GET /api/v1/references": () => apiError(503, "reference_library_unavailable", "Archive missing.", ["x"]) });
    const err = await request("/api/v1/references").catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err).toMatchObject({ status: 503, code: "reference_library_unavailable", message: "Archive missing.", details: ["x"] });
  });

  it("hides non-JSON server errors behind a generic message", async () => {
    mockApi({});
    (globalThis.fetch as unknown as { mockImplementationOnce: (f: () => Promise<Response>) => void })
      .mockImplementationOnce(async () => new Response("Traceback (most recent call last): ...", { status: 500 }));
    const err = (await request("/api/x").catch((e: unknown) => e)) as ApiError;
    expect(err.code).toBe("http_error");
    expect(err.message).not.toMatch(/Traceback/);
  });

  it("reports network failures", async () => {
    mockApi({ "GET /api/x": () => { throw new TypeError("Failed to fetch"); } });
    const err = (await request("/api/x").catch((e: unknown) => e)) as ApiError;
    expect(err.code).toBe("network_error");
  });

  it("sends explicit matching settings and consent", () => {
    const form = matchForm(new File(["a"], "s.csv"), { wavelengthUnit: "um", reflectanceScale: null }, true,
      { ...DEFAULT_SETTINGS, restrictRange: true, wavelengthMin: 500, wavelengthMax: 2400, normalisation: "max" });
    expect(form.get("resampling_consent")).toBe("true");
    expect(form.get("wavelength_unit")).toBe("um");
    expect(form.get("reflectance_scale")).toBeNull();          // omitted: backend uses unambiguous detection
    expect(form.get("wavelength_min_nm")).toBe("500");
    expect(form.get("wavelength_max_nm")).toBe("2400");
    expect(form.get("normalisation")).toBe("max");
    expect(form.get("min_channels")).toBe("30");
    expect(form.get("min_span_nm")).toBe("100");
    const noRange = matchForm(new File(["a"], "s.csv"), { wavelengthUnit: null, reflectanceScale: null }, false, DEFAULT_SETTINGS);
    expect(noRange.get("wavelength_min_nm")).toBeNull();
    expect(noRange.get("resampling_consent")).toBe("false");
  });
});
