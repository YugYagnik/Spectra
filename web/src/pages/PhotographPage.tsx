import { useEffect, useRef, useState } from "react";

import { Alert, EmptyState, Spinner } from "../components/ui/Feedback";
import { FileDropzone, formatBytes } from "../components/ui/FileDropzone";
import { PageHeader } from "../components/ui/PageHeader";
import {
  checkImageFile,
  describeImage,
  MAX_IMAGE_BYTES,
  measureImage,
  type Measurement,
} from "../features/photo/imageInspection";

type Inspection =
  | { kind: "idle" }
  | { kind: "loading" }
  | { kind: "ready"; width: number; height: number; stats: Measurement["stats"]; statsNote: string | null }
  | { kind: "failed"; message: string };

const ACCEPT = ".png,.jpg,.jpeg,.webp,image/png,image/jpeg,image/webp";
const DECODE_FAILED = "The file could not be decoded as an image. It may be damaged or not really in the format its name suggests.";

/** Decode the image, then measure pixel statistics on a (possibly downscaled) copy. Always settles. */
function inspectImage(url: string): Promise<Measurement> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => {
      try {
        resolve(measureImage(img));
      } catch (err) {
        reject(err);
      }
    };
    img.onerror = () => reject(new Error("decode"));
    img.src = url;
  });
}

function Histogram({ bins }: { bins: number[] }) {
  const max = Math.max(...bins, 1);
  const w = 640;
  const h = 140;
  const bw = w / bins.length;
  return (
    <svg className="histogram" viewBox={`0 0 ${w} ${h + 22}`} role="img"
         aria-label="Brightness histogram: number of pixels at each brightness level, dark on the left, bright on the right.">
      {bins.map((count, i) => {
        const bh = (count / max) * h;
        return <rect key={i} x={i * bw + 1} y={h - bh} width={bw - 2} height={bh} rx={2}
                     fill={`rgb(${i * 8 + 40}, ${i * 8 + 45}, ${i * 8 + 55})`} />;
      })}
      <text x={0} y={h + 16} fill="#AAB6C5" fontSize={12}>dark</text>
      <text x={w} y={h + 16} fill="#AAB6C5" fontSize={12} textAnchor="end">bright</text>
    </svg>
  );
}

const fmt = (v: number) => v.toFixed(1);

export function PhotographPage() {
  const [file, setFile] = useState<File | null>(null);
  const [url, setUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [inspection, setInspection] = useState<Inspection>({ kind: "idle" });
  const replaceInput = useRef<HTMLInputElement>(null);

  // Object URLs are released when the image is replaced or removed, and on unmount.
  const urlRef = useRef<string | null>(null);
  const setPreviewUrl = (next: string | null) => {
    if (urlRef.current) URL.revokeObjectURL(urlRef.current);
    urlRef.current = next;
    setUrl(next);
  };
  useEffect(() => () => { if (urlRef.current) URL.revokeObjectURL(urlRef.current); }, []);

  useEffect(() => {
    if (!url) return;
    let cancelled = false;
    setInspection({ kind: "loading" });
    inspectImage(url)
      .then((r) => { if (!cancelled) setInspection({ kind: "ready", width: r.width, height: r.height, stats: r.stats, statsNote: r.note }); })
      .catch((err: unknown) => {
        const expected = err instanceof Error && (err.message === "decode" || err.message === "The image has no pixel dimensions.");
        if (!expected) console.error("Unexpected error while inspecting an image:", err);
        if (!cancelled) setInspection({ kind: "failed", message: DECODE_FAILED });
      });
    return () => { cancelled = true; };
  }, [url, file]);                                // each chosen file is inspected, even if a URL repeats

  const choose = (f: File) => {
    const check = checkImageFile(f);
    if (!check.ok) {
      setError(file ? `${check.message} The current photograph is unchanged.` : check.message);
      return;
    }
    setError(null);
    setFile(f);
    setInspection({ kind: "loading" });          // never show the previous image's results for the new one
    setPreviewUrl(URL.createObjectURL(f));
  };

  const remove = () => {
    setFile(null);
    setPreviewUrl(null);
    setError(null);
    setInspection({ kind: "idle" });
  };

  const ready = inspection.kind === "ready" ? inspection : null;
  return (
    <>
      <PageHeader eyebrow="Analyse" title="Planetary photograph">
        Inspect an ordinary colour photograph of a planet or moon: format, size, brightness, colour balance
        and exposure. These describe the image, not the composition of the surface.
      </PageHeader>

      <div className="stack-l">
        {error && <Alert tone="error" title="This file cannot be used">{<p>{error}</p>}</Alert>}

        {!file ? (
          <FileDropzone
            accept={ACCEPT}
            title="Upload a planetary photograph"
            hint={`PNG, JPEG or WebP, up to ${MAX_IMAGE_BYTES / (1024 * 1024)} MB. The image stays in your browser; it is not uploaded to a server.`}
            inputLabel="Photograph file"
            onFile={choose}
          />
        ) : (
          <div className="split">
            <section className="panel" aria-labelledby="preview-heading">
              <div className="panel-head">
                <h2 id="preview-heading" style={{ fontSize: "1.25rem" }}>Preview</h2>
                <div className="row">
                  <button type="button" className="btn btn-secondary btn-small"
                          onClick={() => replaceInput.current?.click()}>
                    Replace
                  </button>
                  <input ref={replaceInput} type="file" className="visually-hidden" tabIndex={-1}
                         aria-label="Replace photograph" accept={ACCEPT}
                         onChange={(e) => { const f = e.target.files?.[0]; if (f) choose(f); e.target.value = ""; }} />
                  <button type="button" className="btn btn-ghost btn-small" onClick={remove}>Remove</button>
                </div>
              </div>
              <div className="photo-preview">
                {url && inspection.kind !== "failed" && <img src={url} alt={`Uploaded photograph: ${file.name}`} />}
                {inspection.kind === "failed" && (
                  <p className="muted" style={{ margin: 0, padding: 24 }}>No preview: this file could not be decoded.</p>
                )}
              </div>
              {inspection.kind !== "failed" && (
                <p className="hint" style={{ marginTop: 12 }}>Shown unchanged. Spectra does not alter or enhance the image.</p>
              )}
            </section>

            <section className="panel" aria-labelledby="meta-heading">
              <h2 id="meta-heading" style={{ fontSize: "1.25rem" }}>File details</h2>
              <dl className="meta">
                <dt>Name</dt><dd>{file.name}</dd>
                <dt>Format</dt><dd>{file.type || "not reported by the browser"}</dd>
                <dt>Size</dt><dd>{formatBytes(file.size)}</dd>
                <dt>Last modified</dt><dd>{new Date(file.lastModified).toLocaleString()}</dd>
                {ready && (
                  <>
                    <dt>Dimensions</dt><dd>{ready.width} × {ready.height} pixels ({((ready.width * ready.height) / 1e6).toFixed(2)} MP)</dd>
                  </>
                )}
              </dl>
              <p className="hint" style={{ marginTop: 12 }}>
                Camera, exposure and location metadata (EXIF) are not read in this version.
              </p>
            </section>
          </div>
        )}

        {inspection.kind === "loading" && <Spinner label="Reading the image…" />}
        {inspection.kind === "failed" && <Alert tone="error" title="Inspection failed"><p>{inspection.message}</p></Alert>}
        {ready && !ready.stats && <Alert tone="warning" title="Pixel statistics unavailable"><p>{ready.statsNote}</p></Alert>}

        {ready?.stats && (
          <section className="panel" aria-labelledby="inspection-heading">
            <div className="panel-head">
              <h2 id="inspection-heading" style={{ fontSize: "1.25rem" }}>Image inspection</h2>
              <span className="badge">Measured from pixel values</span>
            </div>
            <dl className="stats">
              {(["red", "green", "blue"] as const).map((c) => (
                <div className="stat" key={c}>
                  <dt>{c} channel</dt>
                  <dd>{fmt(ready.stats!.channels[c].mean)}<small>mean of 0–255 · spread {fmt(ready.stats!.channels[c].std)}</small></dd>
                </div>
              ))}
              <div className="stat">
                <dt>Brightness</dt>
                <dd>{fmt(ready.stats.brightness.mean)}<small>Rec. 709 weighting · range {fmt(ready.stats.brightness.min)}–{fmt(ready.stats.brightness.max)}</small></dd>
              </div>
              <div className="stat">
                <dt>At maximum</dt>
                <dd>{(ready.stats.clippedHigh * 100).toFixed(1)}%<small>pixels with a channel at 255</small></dd>
              </div>
              <div className="stat">
                <dt>Pure black</dt>
                <dd>{(ready.stats.clippedLow * 100).toFixed(1)}%<small>pixels at 0, 0, 0</small></dd>
              </div>
            </dl>
            <h3 style={{ marginTop: 24 }}>Brightness distribution</h3>
            <Histogram bins={ready.stats.histogram} />
            <h3 style={{ marginTop: 24 }}>Observations</h3>
            <ul className="bullets">
              {describeImage(ready.stats).map((n) => <li key={n}>{n}</li>)}
            </ul>
            <p className="hint" style={{ marginTop: 12 }}>
              Measured on {ready.stats.pixelsAnalysed.toLocaleString()} visible pixels.
              {ready.statsNote && ` ${ready.statsNote}`}
            </p>
          </section>
        )}

        <section className="panel" aria-labelledby="advanced-heading">
          <div className="panel-head">
            <h2 id="advanced-heading" style={{ fontSize: "1.25rem" }}>Advanced image analysis</h2>
            <span className="badge badge-warm">Not available</span>
          </div>
          <p className="muted">
            Spectra does not yet have an image-analysis service. Feature detection, terrain classification and
            calibrated colour analysis are not performed, and no result is invented in their place.
          </p>
          <button type="button" className="btn btn-secondary" disabled>Run advanced analysis</button>
        </section>

        {!file && (
          <EmptyState title="No photograph yet">
            <p>Upload an image above to see its details and measurements.</p>
          </EmptyState>
        )}

        <div className="grid-2">
          <section className="panel" aria-labelledby="can-heading">
            <h2 id="can-heading" style={{ fontSize: "1.2rem" }}>What a photograph can show</h2>
            <ul className="bullets">
              <li>Surface features: craters, layering, dunes, polar caps, the day–night terminator.</li>
              <li>Brightness differences across the surface.</li>
              <li>Colour contrasts that suggest where surface materials differ.</li>
              <li>Image quality: exposure, saturation and noise.</li>
            </ul>
          </section>
          <section className="panel" aria-labelledby="cannot-heading">
            <h2 id="cannot-heading" style={{ fontSize: "1.2rem" }}>What it cannot establish</h2>
            <ul className="bullets">
              <li><strong>Mineral composition.</strong> A colour camera records three broad bands, and many different materials produce the same colour.</li>
              <li>Calibrated colour: recorded colour depends on the camera, white balance, processing, lighting and atmosphere.</li>
              <li>Reflectance: pixel values are not reflectance measurements. Composition needs spectra or other measurements.</li>
            </ul>
          </section>
        </div>
      </div>
    </>
  );
}
