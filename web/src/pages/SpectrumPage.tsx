import { useEffect, useRef, useState } from "react";

import { getMethods, inspectSpectrum, matchSpectrum } from "../api/client";
import type { InspectionResponse, MatchResponse, MatchSettings, MethodsResponse, UnitChoice } from "../api/types";
import { Alert, ApiErrorAlert, MessageList, Spinner } from "../components/ui/Feedback";
import { FileDropzone, formatBytes } from "../components/ui/FileDropzone";
import { PageHeader } from "../components/ui/PageHeader";
import { checkCsvFile, MAX_CSV_BYTES_DEFAULT } from "../features/spectrum/format";
import { AlignmentPanel, PreparedSpectrum, PreviewTable, UnitsPanel } from "../features/spectrum/InspectionPanels";
import { ResultsPanel } from "../features/spectrum/ResultsPanel";
import { DEFAULT_SETTINGS, SettingsForm } from "../features/spectrum/SettingsForm";

type Async<T> =
  | { status: "idle" }
  | { status: "loading" }
  | { status: "done"; data: T }
  | { status: "error"; error: unknown };

const NO_UNITS: UnitChoice = { wavelengthUnit: null, reflectanceScale: null };

/**
 * Reflectance spectrum workflow, driven entirely by the FastAPI backend:
 * POST /api/v1/spectra/inspect for checks, units, conversion and the grid plan;
 * POST /api/v1/spectra/match for ranking. Results are shown only while the
 * file, units, consent and settings are unchanged since they were computed.
 */
export function SpectrumPage() {
  const [methods, setMethods] = useState<MethodsResponse | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [fileError, setFileError] = useState<string | null>(null);
  const [units, setUnits] = useState<UnitChoice>(NO_UNITS);
  const [inspection, setInspection] = useState<Async<InspectionResponse>>({ status: "idle" });
  const [consent, setConsent] = useState(false);
  const [settings, setSettings] = useState<MatchSettings>(DEFAULT_SETTINGS);
  const [match, setMatch] = useState<Async<MatchResponse>>({ status: "idle" });
  const [matchSignature, setMatchSignature] = useState<string | null>(null);
  const inspectSeq = useRef(0);
  const matchSeq = useRef(0);

  useEffect(() => {
    const controller = new AbortController();
    getMethods(controller.signal).then(setMethods).catch(() => { /* optional: defaults are used */ });
    return () => controller.abort();
  }, []);

  const maxBytes = methods?.upload.max_bytes ?? MAX_CSV_BYTES_DEFAULT;
  const data = inspection.status === "done" ? inspection.data : null;
  const signature = JSON.stringify({ sha: data?.file.sha256 ?? null, units, consent, settings });

  async function runInspect(f: File, u: UnitChoice, adoptDetected: boolean) {
    const seq = ++inspectSeq.current;
    setInspection({ status: "loading" });
    try {
      const result = await inspectSpectrum(f, u);
      if (seq !== inspectSeq.current) return;          // a newer request superseded this one
      setInspection({ status: "done", data: result });
      if (adoptDetected && result.units) {
        // Pre-select only what the backend reports as unambiguous (null otherwise).
        setUnits({ wavelengthUnit: result.units.wavelength_unit, reflectanceScale: result.units.reflectance_scale });
      }
    } catch (error) {
      if (seq === inspectSeq.current) setInspection({ status: "error", error });
    }
  }

  function chooseFile(f: File) {
    const check = checkCsvFile(f, maxBytes);
    if (!check.ok) {
      setFileError(check.message);
      return;
    }
    setFileError(null);
    setFile(f);
    setUnits(NO_UNITS);
    setConsent(false);
    setMatch({ status: "idle" });
    setMatchSignature(null);
    void runInspect(f, NO_UNITS, true);
  }

  function removeFile() {
    inspectSeq.current++;
    matchSeq.current++;
    setFile(null);
    setFileError(null);
    setUnits(NO_UNITS);
    setConsent(false);
    setInspection({ status: "idle" });
    setMatch({ status: "idle" });
    setMatchSignature(null);
  }

  function changeUnits(next: UnitChoice) {
    setUnits(next);
    setConsent(false);                                 // approval is tied to the units it was given for
    if (file) void runInspect(file, next, false);
  }

  async function runMatch() {
    if (!file) return;
    const seq = ++matchSeq.current;
    setMatch({ status: "loading" });
    setMatchSignature(signature);
    try {
      const result = await matchSpectrum(file, units, consent, settings);
      if (seq === matchSeq.current) setMatch({ status: "done", data: result });
    } catch (error) {
      if (seq === matchSeq.current) setMatch({ status: "error", error });
    }
  }

  // What blocks the comparison, in the order a user meets it.
  const prep = data?.preparation ?? null;
  const library = data?.reference_library ?? null;
  const alignment = data?.alignment ?? null;
  let blocker: string | null = null;
  if (!data || !prep?.ok) blocker = "Fix the file or choose its units first.";
  else if (!library?.available) blocker = "The reference library is not installed.";
  else if (!alignment || alignment.blocked) blocker = "This spectrum cannot be compared with the references.";
  else if (alignment.needs_resampling && !consent) blocker = "Approve resampling above to compare.";

  const current = match.status === "done" && matchSignature === signature ? match.data : null;
  const stale = match.status === "done" && matchSignature !== signature;

  return (
    <>
      <PageHeader eyebrow="Analyse" title="Reflectance spectrum">
        Upload a reflectance spectrum to check it, plot it and compare it with USGS laboratory reference spectra.
        Results rank numerical similarity; they do not identify minerals.
      </PageHeader>

      <div className="stack-l">
        <details className="panel">
          <summary style={{ cursor: "pointer", fontWeight: 600 }}>What file can I upload?</summary>
          <div style={{ marginTop: 12 }}>
            <p>A <strong>CSV file</strong> with a header row and two columns:</p>
            <ul className="bullets">
              <li><code>wavelength_nm</code>: wavelength in nanometres (for example 350 to 2500) or micrometres (0.35 to 2.5).</li>
              <li><code>reflectance</code>: reflected light as a fraction (0 to 1) or percent (0 to 100).</li>
            </ul>
            <p className="hint" style={{ marginTop: 12 }}>
              Rows with missing values are removed and unsorted wavelengths are sorted, and you are told when this happens.
              Duplicate wavelengths and infinite values are never changed: you are asked to fix the file.
            </p>
          </div>
        </details>

        {fileError && <Alert tone="error" title="This file cannot be used"><p>{fileError}</p></Alert>}

        {!file ? (
          <FileDropzone accept=".csv,text/csv" title="Upload a reflectance spectrum"
                        hint={`CSV, up to ${formatBytes(maxBytes)}. Columns: wavelength_nm, reflectance.`}
                        inputLabel="Spectrum CSV file" onFile={chooseFile} />
        ) : (
          <div className="panel file-bar">
            <div>
              <strong>{file.name}</strong>
              <div className="hint">{formatBytes(file.size)}{data && ` · SHA-256 ${data.file.sha256.slice(0, 12)}…`}</div>
            </div>
            <div className="row">
              <label className="btn btn-secondary btn-small" style={{ cursor: "pointer" }}>
                Replace
                <input type="file" accept=".csv,text/csv" className="visually-hidden" aria-label="Replace spectrum file"
                       onChange={(e) => { const f = e.target.files?.[0]; if (f) chooseFile(f); e.target.value = ""; }} />
              </label>
              <button type="button" className="btn btn-ghost btn-small" onClick={removeFile}>Remove</button>
            </div>
          </div>
        )}

        {inspection.status === "loading" && <Spinner label="Checking the file…" />}
        {inspection.status === "error" && (
          <ApiErrorAlert error={inspection.error} onRetry={file ? () => void runInspect(file, units, false) : undefined} />
        )}

        {data && (
          <>
            {data.validation.ok
              ? <Alert tone="success" title="File loaded"><p>{data.validation.n_rows} rows passed the file checks.</p></Alert>
              : <MessageList tone="error" title="The file could not be used" items={data.validation.errors} />}
            <MessageList tone="warning" title="File notes" items={data.validation.warnings} />
            <PreviewTable inspection={data} />

            {data.units && (
              <UnitsPanel units={data.units} value={units} onChange={changeUnits}
                          busy={false} />
            )}

            {prep && (
              <>
                <MessageList tone="error" title="The spectrum cannot be prepared" items={prep.errors} />
                <MessageList tone="warning" title="Check these values" items={prep.warnings} />
                {prep.ok && <PreparedSpectrum prep={prep} />}
              </>
            )}

            {prep?.ok && library && !library.available && (
              <Alert tone="warning" title="Reference library unavailable">
                <p>{library.message}</p>
              </Alert>
            )}

            {prep?.ok && library?.available && alignment && (
              <>
                <AlignmentPanel alignment={alignment} consent={consent} onConsent={setConsent} />
                <SettingsForm settings={settings} onChange={setSettings} onSubmit={() => void runMatch()}
                              methods={methods?.methods ?? null} disabled={blocker !== null}
                              running={match.status === "loading"} disabledReason={blocker} />
              </>
            )}
          </>
        )}

        {match.status === "loading" && <Spinner label="Comparing with the reference spectra…" />}
        {match.status === "error" && matchSignature === signature && <ApiErrorAlert error={match.error} />}
        {stale && (
          <Alert tone="info" title="Results hidden">
            <p>The file, units, resampling approval or settings have changed since the last comparison, so those results are no longer shown. Press “Compare with references” to compare again.</p>
          </Alert>
        )}
        {current && <ResultsPanel key={current.result_key} result={current} />}
      </div>
    </>
  );
}
