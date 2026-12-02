import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { getReferences } from "../api/client";
import type { ReferenceEntry, ReferencesResponse } from "../api/types";
import { Alert, ApiErrorAlert, EmptyState, Spinner } from "../components/ui/Feedback";
import { Modal } from "../components/ui/Modal";
import { PageHeader } from "../components/ui/PageHeader";
import { fmtRange } from "../features/spectrum/format";

type State = { kind: "loading" } | { kind: "ready"; data: ReferencesResponse } | { kind: "error"; error: unknown };

function mineralName(e: ReferenceEntry) {
  return e.display_name.split(" (")[0];
}

/**
 * Broad class: the catalogue's own mineral_class up to any parenthesised
 * sub-class ("Silicate (phyllosilicate)" -> "Silicate"). Nothing is inferred;
 * sub-classes remain searchable.
 */
function broadClass(mineralClass: string) {
  return mineralClass.split(" (")[0];
}

const ARCHIVE_NEEDED = "Unavailable until the reference archive is installed";
const NOT_IN_FILENAME = "None in the filename";

function matches(e: ReferenceEntry, q: string) {
  if (!q) return true;
  const hay = [e.display_name, e.sample_id, e.mineral_class, e.spectrometer_code, e.composition_label ?? "",
               ...e.other_labels, e.archive_title].join(" ").toLowerCase();
  return q.toLowerCase().split(/\s+/).filter(Boolean).every((t) => hay.includes(t));
}

function ReferenceDetail({ entry, data }: { entry: ReferenceEntry; data: ReferencesResponse }) {
  return (
    <div className="stack">
      <dl className="meta">
        <dt>Mineral class</dt><dd>{entry.mineral_class}</dd>
        <dt>Sample ID</dt><dd>{entry.sample_id}</dd>
        <dt>Instrument</dt><dd>Beckman spectrometer, code {entry.spectrometer_code}</dd>
        <dt>Archive record</dt><dd>{entry.archive_record}</dd>
        <dt>Archive title</dt><dd className="mono">{entry.archive_title}</dd>
        <dt>Composition label</dt><dd>{entry.composition_label ?? NOT_IN_FILENAME}</dd>
        <dt>Other labels</dt><dd>{entry.other_labels.length > 0 ? entry.other_labels.join(", ") : NOT_IN_FILENAME}</dd>
        <dt>Origin</dt><dd>{entry.origin}</dd>
        {entry.loaded ? (
          <>
            {data.grid && (<><dt>Wavelength grid</dt><dd>{data.grid.name}</dd></>)}
            <dt>Channels</dt><dd>{entry.n_valid_channels} valid of {entry.n_channels}</dd>
            <dt>Wavelength coverage</dt><dd>{fmtRange(entry.valid_wavelength_range_nm, 1, "nm")} (valid channels)</dd>
            <dt>Bandpass (FWHM)</dt><dd>{entry.fwhm_range_nm ? fmtRange(entry.fwhm_range_nm, 1, "nm") : "Not supplied"}</dd>
          </>
        ) : (
          <>
            <dt>Channels</dt><dd>{ARCHIVE_NEEDED}</dd>
            <dt>Wavelength coverage</dt><dd>{ARCHIVE_NEEDED}</dd>
            <dt>Bandpass (FWHM)</dt><dd>{ARCHIVE_NEEDED}</dd>
          </>
        )}
      </dl>
      <Alert tone="info" title="Limitations of this reference">
        <ul>{entry.limitations.map((l) => <li key={l}>{l}</li>)}</ul>
      </Alert>
      <p className="hint">Source: {data.source.name}. Labels such as composition or size qualifiers are reproduced verbatim from the archive filename and are not interpreted.</p>
    </div>
  );
}

export function ExplorePage() {
  const [state, setState] = useState<State>({ kind: "loading" });
  const [query, setQuery] = useState("");
  const [cls, setCls] = useState("all");
  const [selected, setSelected] = useState<ReferenceEntry | null>(null);

  const load = useCallback((signal?: AbortSignal) => {
    setState({ kind: "loading" });
    getReferences(signal)
      .then((data) => setState({ kind: "ready", data }))
      .catch((error: unknown) => { if (!signal?.aborted) setState({ kind: "error", error }); });
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    load(controller.signal);
    return () => controller.abort();
  }, [load]);

  const data = state.kind === "ready" ? state.data : null;
  const classes = useMemo(
    () => [...new Set(data?.references.map((r) => broadClass(r.mineral_class)) ?? [])].sort(), [data]);
  const shown = useMemo(
    () => (data?.references ?? []).filter(
      (r) => (cls === "all" || broadClass(r.mineral_class) === cls) && matches(r, query)),
    [data, cls, query]);
  const closeDetail = useCallback(() => setSelected(null), []);
  const searchInput = useRef<HTMLInputElement>(null);
  const filtered = query.trim() !== "" || cls !== "all";
  const clearFilters = () => {
    setQuery("");
    setCls("all");
    searchInput.current?.focus();          // the clear button disappears; keep keyboard focus in the panel
  };

  return (
    <>
      <PageHeader eyebrow="Explore" title="Reference library">
        The laboratory reflectance spectra Spectra compares against: known mineral samples from the USGS
        Spectral Library Version 7, all measured on the same Beckman spectrometer.
      </PageHeader>

      {state.kind === "loading" && <Spinner label="Loading the reference library…" />}
      {state.kind === "error" && <ApiErrorAlert error={state.error} onRetry={() => load()} />}

      {data && data.references.length === 0 && (
        <EmptyState title="The reference catalogue is empty">
          <p>The Spectra API returned no reference spectra, so there is nothing to browse or compare against.</p>
        </EmptyState>
      )}

      {data && data.references.length > 0 && (
        <div className="stack-l">
          {data.available ? (
            <Alert tone="success" title="Reference archive installed">
              <p>{data.references.filter((r) => r.loaded).length} of {data.references.length} reference spectra are loaded
                {data.grid && ` on the ${data.grid.name}, ${fmtRange(data.grid.wavelength_range_nm, 1, "nm")}`}.</p>
            </Alert>
          ) : (
            <Alert tone="warning" title="Reference archive not installed">
              <p>{data.message}</p>
              <p>The catalogue below is still shown, but channel and wavelength details need the archive. Save it as <code>{data.archive.expected_relative_path}</code> (or set <code>{data.archive.override_env_var}</code>) and reload.</p>
            </Alert>
          )}

          <section className="panel" aria-label="Search and filter">
            <div className="filters">
              <div className="field">
                <label htmlFor="ref-search">Search</label>
                <input ref={searchInput} id="ref-search" type="search" placeholder="Mineral, sample ID or label"
                       value={query} onChange={(e) => setQuery(e.target.value)} />
              </div>
              <div className="field">
                <label htmlFor="ref-class">Mineral class</label>
                <select id="ref-class" value={cls} onChange={(e) => setCls(e.target.value)}
                        aria-describedby="ref-class-hint">
                  <option value="all">All classes</option>
                  {classes.map((c) => <option key={c} value={c}>{c}</option>)}
                </select>
              </div>
            </div>
            <p className="hint" id="ref-class-hint" style={{ marginTop: 8 }}>
              Classes are grouped broadly; search for a sub-class such as “phyllosilicate”.
            </p>
            <div className="row" style={{ marginTop: 8, justifyContent: "space-between" }}>
              <p className="hint" style={{ margin: 0 }} role="status">
                Showing {shown.length} of {data.references.length} reference spectra.
              </p>
              {filtered && (
                <button type="button" className="btn btn-ghost btn-small" onClick={clearFilters}>
                  Clear search and filter
                </button>
              )}
            </div>
          </section>

          {shown.length === 0 ? (
            <EmptyState title="No reference matches your search">
              <p>Try another mineral name, sample ID or label, or clear the search and filter.</p>
            </EmptyState>
          ) : (
            <ul className="ref-grid list-clean">
              {shown.map((r) => (
                <li key={r.key}>
                  {/* The heading stays a real heading; a full-card button sits over the card. */}
                  <article className="ref-card">
                    <span className="eyebrow" style={{ margin: 0 }}>{r.mineral_class}</span>
                    <h3>{mineralName(r)}</h3>
                    <span className="muted small">Sample {r.sample_id} · Beckman {r.spectrometer_code}</span>
                    <span className="small">
                      {r.loaded ? `${fmtRange(r.valid_wavelength_range_nm, 0, "nm")} · ${r.n_valid_channels} valid channels`
                        : "Channel data unavailable"}
                    </span>
                    <button type="button" className="ref-card-open" onClick={() => setSelected(r)}
                            aria-label={`${r.display_name}: show details`} />
                  </article>
                </li>
              ))}
            </ul>
          )}

          <section className="grid-2">
            <div className="panel">
              <h2 style={{ fontSize: "1.2rem" }}>About these references</h2>
              <p>
                This is a small, provisional collection of {data.references.length} laboratory spectra chosen for an
                early, experimental version of Spectra. Each one is a single prepared sample measured in the
                laboratory. It does not represent every occurrence of that mineral on Earth or on other worlds:
                grain size, mixing, composition, weathering and viewing conditions all change a spectrum.
              </p>
              <p>
                When an uploaded spectrum is compared with these references, the scores rank numerical similarity.
                They are not probabilities, and a close match is not a mineral identification.
              </p>
              <ul className="bullets">{data.notes.map((n) => <li key={n}>{n}</li>)}</ul>
            </div>
            <div className="panel">
              <h2 style={{ fontSize: "1.2rem" }}>Source</h2>
              <p className="small">{data.source.citation}</p>
              <p className="hint">{data.source.license}</p>
            </div>
          </section>
        </div>
      )}

      {selected && data && (
        <Modal title={selected.display_name} onClose={closeDetail}>
          <ReferenceDetail entry={selected} data={data} />
        </Modal>
      )}
    </>
  );
}
