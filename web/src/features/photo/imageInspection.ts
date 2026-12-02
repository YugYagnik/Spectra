/**
 * Photograph checks and descriptive pixel statistics.
 *
 * These describe the IMAGE FILE (encoded pixel values), not the planet: an
 * RGB photograph is not calibrated reflectance, and none of these numbers
 * says anything about mineral composition.
 */

export const SUPPORTED_IMAGE_TYPES: Record<string, string[]> = {
  "image/png": [".png"],
  "image/jpeg": [".jpg", ".jpeg"],
  "image/webp": [".webp"],
};
export const MAX_IMAGE_BYTES = 25 * 1024 * 1024;
/** Largest side used for statistics; bigger images are scaled down first. */
export const ANALYSIS_MAX_SIDE = 1024;

export type ImageCheck = { ok: true } | { ok: false; message: string };

export function checkImageFile(file: File): ImageCheck {
  const name = file.name.toLowerCase();
  const ext = name.includes(".") ? name.slice(name.lastIndexOf(".")) : "";
  // Some systems report no MIME type (e.g. .webp on Windows). The extension must
  // still match, and decoding the image is the real check.
  const typeOk = file.type === "" || file.type in SUPPORTED_IMAGE_TYPES;
  const extOk = Object.values(SUPPORTED_IMAGE_TYPES).some((exts) => exts.includes(ext));
  if (!typeOk || !extOk) {
    return {
      ok: false,
      message: `“${file.name}” is not a supported image. Use PNG, JPEG or WebP. `
        + "TIFF and RAW files cannot be displayed by web browsers.",
    };
  }
  if (file.size === 0) return { ok: false, message: `“${file.name}” is empty.` };
  if (file.size > MAX_IMAGE_BYTES) {
    return { ok: false, message: `“${file.name}” is larger than the ${MAX_IMAGE_BYTES / (1024 * 1024)} MB limit.` };
  }
  return { ok: true };
}

export interface ChannelStats {
  mean: number;
  std: number;
  min: number;
  max: number;
}

export interface ImageStats {
  width: number;
  height: number;
  pixelsAnalysed: number;
  channels: { red: ChannelStats; green: ChannelStats; blue: ChannelStats };
  /** Rec. 709 weighting of the ENCODED values (0–255); a display brightness, not radiance. */
  brightness: ChannelStats;
  /** Fraction of pixels with any channel at 255 (possible over-exposure). */
  clippedHigh: number;
  /** Fraction of pixels with every channel at 0 (possible under-exposure or background sky). */
  clippedLow: number;
  /** True if red, green and blue are nearly identical everywhere (a greyscale image). */
  greyscale: boolean;
  /** Fraction of ALL pixels that are partly or fully transparent. */
  transparent: number;
  /** Fraction of ALL pixels that are fully transparent; these are excluded from every other statistic. */
  fullyTransparent: number;
  /** 32-bin brightness histogram (pixel counts). */
  histogram: number[];
}

/** Every pixel is fully transparent, so there are no colour values to measure. */
export class NoVisiblePixelsError extends Error {
  constructor() {
    super("Every pixel is fully transparent.");
    this.name = "NoVisiblePixelsError";
  }
}

function summarise(sum: number, sumSq: number, min: number, max: number, n: number): ChannelStats {
  const mean = sum / n;
  const variance = Math.max(0, sumSq / n - mean * mean);
  return { mean, std: Math.sqrt(variance), min, max };
}

/**
 * Statistics over RGBA pixel data (as returned by CanvasRenderingContext2D.getImageData).
 *
 * Fully transparent pixels (alpha 0) carry no colour (browsers return them as
 * 0, 0, 0), so they are counted but excluded from every colour, brightness,
 * clipping and histogram statistic. Partly transparent pixels are included.
 */
export function computeImageStats(data: Uint8ClampedArray | number[], width: number, height: number): ImageStats {
  const total = Math.floor(data.length / 4);
  if (total === 0) throw new Error("No pixels to analyse.");
  const sum = [0, 0, 0, 0];
  const sumSq = [0, 0, 0, 0];
  const min = [255, 255, 255, 255];
  const max = [0, 0, 0, 0];
  const histogram = new Array<number>(32).fill(0);
  let n = 0;
  let high = 0;
  let low = 0;
  let transparent = 0;
  let fullyTransparent = 0;
  let maxChannelSpread = 0;

  for (let i = 0; i < total; i++) {
    const a = data[i * 4 + 3];
    if (a < 255) transparent++;
    if (a === 0) {
      fullyTransparent++;
      continue;
    }
    n++;
    const r = data[i * 4];
    const g = data[i * 4 + 1];
    const b = data[i * 4 + 2];
    const y = 0.2126 * r + 0.7152 * g + 0.0722 * b;
    const values = [r, g, b, y];
    for (let c = 0; c < 4; c++) {
      const v = values[c];
      sum[c] += v;
      sumSq[c] += v * v;
      if (v < min[c]) min[c] = v;
      if (v > max[c]) max[c] = v;
    }
    histogram[Math.min(31, Math.floor(y / 8))] += 1;
    if (r === 255 || g === 255 || b === 255) high++;
    if (r === 0 && g === 0 && b === 0) low++;
    const spread = Math.max(r, g, b) - Math.min(r, g, b);
    if (spread > maxChannelSpread) maxChannelSpread = spread;
  }
  if (n === 0) throw new NoVisiblePixelsError();

  return {
    width,
    height,
    pixelsAnalysed: n,
    channels: {
      red: summarise(sum[0], sumSq[0], min[0], max[0], n),
      green: summarise(sum[1], sumSq[1], min[1], max[1], n),
      blue: summarise(sum[2], sumSq[2], min[2], max[2], n),
    },
    brightness: summarise(sum[3], sumSq[3], min[3], max[3], n),
    clippedHigh: high / n,
    clippedLow: low / n,
    greyscale: maxChannelSpread <= 2,
    transparent: transparent / total,
    fullyTransparent: fullyTransparent / total,
    histogram,
  };
}

/** What the page shows after decoding: dimensions always, statistics when they could be measured. */
export interface Measurement {
  width: number;
  height: number;
  stats: ImageStats | null;
  note: string | null;
}

type PixelContext = Pick<CanvasRenderingContext2D, "drawImage" | "getImageData">;
export type ContextFactory = (width: number, height: number) => PixelContext | null;

const browserContext: ContextFactory = (width, height) => {
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  return canvas.getContext("2d", { willReadFrequently: true });
};

/**
 * Measure a decoded image on a copy no larger than ANALYSIS_MAX_SIDE.
 *
 * Throws only if the image has no pixel dimensions (treated as undecodable).
 * If pixel values cannot be read (no canvas support, or the browser refuses a
 * very large image) or every pixel is transparent, `stats` is null and `note`
 * explains why.
 */
export function measureImage(
  img: CanvasImageSource & { naturalWidth: number; naturalHeight: number },
  makeContext: ContextFactory = browserContext,
): Measurement {
  const { naturalWidth: width, naturalHeight: height } = img;
  if (!(width > 0 && height > 0)) throw new Error("The image has no pixel dimensions.");
  const scale = Math.min(1, ANALYSIS_MAX_SIDE / Math.max(width, height));
  const cw = Math.max(1, Math.round(width * scale));
  const ch = Math.max(1, Math.round(height * scale));

  let data: Uint8ClampedArray;
  try {
    const ctx = makeContext(cw, ch);
    if (!ctx) {
      return { width, height, stats: null, note: "This browser cannot read pixel values, so statistics are unavailable." };
    }
    ctx.drawImage(img, 0, 0, cw, ch);
    data = ctx.getImageData(0, 0, cw, ch).data;
  } catch {
    return {
      width, height, stats: null,
      note: "Pixel values could not be read. The image may be too large for this browser to process.",
    };
  }

  let stats: ImageStats;
  try {
    stats = computeImageStats(data, cw, ch);
  } catch (err) {
    if (err instanceof NoVisiblePixelsError) {
      return { width, height, stats: null, note: "Every pixel is fully transparent, so there are no colour values to measure." };
    }
    throw err;
  }
  const note = scale < 1
    ? `Statistics were measured on a copy scaled to ${cw} × ${ch} pixels, so they are approximate: scaling `
      + "averages neighbouring pixels, which can hide small clipped or black areas. The preview and dimensions refer to the original."
    : null;
  return { width, height, stats, note };
}

/** Plain-language observations, each tied to a measurement above. */
export function describeImage(stats: ImageStats): string[] {
  const notes: string[] = [];
  const pct = (f: number) => `${(f * 100).toFixed(1)}%`;
  if (stats.greyscale) {
    notes.push("Red, green and blue values are almost identical in every pixel: this is effectively a greyscale image, so it carries no colour information.");
  } else {
    const { red, green, blue } = stats.channels;
    const means = [["red", red.mean], ["green", green.mean], ["blue", blue.mean]] as const;
    const [hiName, hiVal] = [...means].sort((a, b) => b[1] - a[1])[0];
    const [loName, loVal] = [...means].sort((a, b) => a[1] - b[1])[0];
    if (hiVal - loVal > 10) {
      notes.push(`The ${hiName} channel is on average brighter than the ${loName} channel (${hiVal.toFixed(0)} vs ${loVal.toFixed(0)} out of 255). This is a property of the image, which depends on the camera, its white balance and processing as well as the surface.`);
    } else {
      notes.push("The three colour channels have similar average brightness, so the image looks fairly neutral overall.");
    }
  }
  if (stats.clippedHigh > 0.01) {
    notes.push(`${pct(stats.clippedHigh)} of pixels have at least one channel at the maximum value (255). Detail in those areas may be lost to over-exposure.`);
  }
  if (stats.clippedLow > 0.2) {
    notes.push(`${pct(stats.clippedLow)} of pixels are pure black. This is often background sky; it may also indicate under-exposure.`);
  }
  if (stats.brightness.std < 12) {
    notes.push("Brightness varies little across the image (low contrast). Contrast enhancement could make differences easier to see, but would not add information.");
  }
  if (stats.fullyTransparent > 0) {
    notes.push(`${pct(stats.fullyTransparent)} of pixels are fully transparent and were left out of these measurements.`);
  }
  const partlyTransparent = stats.transparent - stats.fullyTransparent;
  if (partlyTransparent > 0) {
    notes.push(`${pct(partlyTransparent)} of pixels are partly transparent; their colour values are included.`);
  }
  return notes;
}
