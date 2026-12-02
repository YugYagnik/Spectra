import { useId } from "react";

import type { AlignmentInfo, InspectionResponse, PreparationInfo, UnitChoice, UnitsInfo } from "../../api/types";
import { LineChart } from "../../components/charts/LineChart";
import { Alert, MessageList } from "../../components/ui/Feedback";
import { fmtFixed, fmtRange, fmtSig } from "./format";

/** First rows of the upload, exactly as uploaded (after the loader's checks). */
export function PreviewTable({ inspection }: { inspection: InspectionResponse }) {
  if (inspection.preview.length === 0) return null;
  return (
    <div>
      <h3>Data preview</h3>
      <p className="hint">
        First {inspection.preview.length} of {inspection.validation.n_rows} rows after validation, values as uploaded.
      </p>
      <div className="table-wrap">
        <table>
          <thead><tr><th className="num">wavelength_nm</th><th className="num">reflectance</th></tr></thead>
          <tbody>
            {inspection.preview.map((r, i) => (
              <tr key={i}><td className="num">{fmtSig(r.wavelength_nm, 6)}</td><td className="num">{fmtSig(r.reflectance, 6)}</td></tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function UnitsPanel({ units, value, onChange, busy }: {
  units: UnitsInfo;
  value: UnitChoice;
  onChange: (next: UnitChoice) => void;
  busy: boolean;
}) {
  const wlName = useId();
  const rfName = useId();
  return (
    <section className="panel" aria-labelledby="units-heading">
      <h2 id="units-heading" style={{ fontSize: "1.25rem" }}>Units</h2>
      <div className="form-grid">
        <fieldset disabled={busy}>
          <legend>Wavelength unit in the file</legend>
          <div className="choice-group">
            {Object.entries(units.options.wavelength_unit).map(([key, label]) => (
              <label className="choice" key={key}>
                <input type="radio" name={wlName} value={key} checked={value.wavelengthUnit === key}
                       onChange={() => onChange({ ...value, wavelengthUnit: key as UnitChoice["wavelengthUnit"] })} />
                {label}
              </label>
            ))}
          </div>
          <p className="hint" style={{ marginTop: 8 }}>{units.detected.wavelength_reason}</p>
        </fieldset>
        <fieldset disabled={busy}>
          <legend>Reflectance scale in the file</legend>
          <div className="choice-group">
            {Object.entries(units.options.reflectance_scale).map(([key, label]) => (
              <label className="choice" key={key}>
                <input type="radio" name={rfName} value={key} checked={value.reflectanceScale === key}
                       onChange={() => onChange({ ...value, reflectanceScale: key as UnitChoice["reflectanceScale"] })} />
                {label}
              </label>
            ))}
          </div>
          <p className="hint" style={{ marginTop: 8 }}>{units.detected.reflectance_reason}</p>
        </fieldset>
      </div>
      {(value.wavelengthUnit === null || value.reflectanceScale === null) && (
        <div style={{ marginTop: 16 }}>
          <Alert tone="info" title="Choose the units to continue">
            <p>Spectra does not guess units that cannot be determined reliably from the values.</p>
          </Alert>
        </div>
      )}
    </section>
  );
}

export function PreparedSpectrum({ prep }: { prep: PreparationInfo }) {
  const m = prep.measurements;
  return (
    <section className="panel" aria-labelledby="spectrum-heading">
      <div className="panel-head">
        <h2 id="spectrum-heading" style={{ fontSize: "1.25rem" }}>Your spectrum</h2>
        <span className="badge">nanometres · reflectance fraction</span>
      </div>
      <p className="hint">
        {prep.conversions.length > 0
          ? `Conversions applied for analysis (your uploaded values are unchanged): ${prep.conversions.join(" ")}`
          : "No unit conversion was needed."}
      </p>
      {prep.spectrum && (
        <LineChart
          label="Reflectance spectrum of the uploaded file"
          xLabel="Wavelength (nm)"
          yLabel="Reflectance"
          series={[{ name: "Uploaded spectrum", x: prep.spectrum.wavelength_nm, y: prep.spectrum.reflectance, color: "#7DD3E8" }]}
        />
      )}
      {m && (
        <>
          <dl className="stats" style={{ marginTop: 16 }}>
            <div className="stat"><dt>Wavelength range</dt><dd>{fmtRange(m.wavelength_range_nm)}<small>nm</small></dd></div>
            <div className="stat"><dt>Reflectance range</dt><dd>{fmtRange(m.reflectance_range, 4)}</dd></div>
            <div className="stat"><dt>Peak reflectance</dt><dd>{fmtFixed(m.peak.reflectance, 4)}<small>at {fmtFixed(m.peak.wavelength_nm)} nm</small></dd></div>
            <div className="stat"><dt>Lowest reflectance</dt><dd>{fmtFixed(m.lowest.reflectance, 4)}<small>at {fmtFixed(m.lowest.wavelength_nm)} nm</small></dd></div>
          </dl>
          <p className="hint" style={{ marginTop: 8 }}>{m.lowest.note}</p>
          <details style={{ marginTop: 12 }}>
            <summary style={{ cursor: "pointer" }}>Summary statistics</summary>
            <div className="table-wrap" style={{ marginTop: 12 }}>
              <table>
                <thead>
                  <tr><th>Column</th>{Object.keys(Object.values(m.summary_statistics)[0] ?? {}).map((s) => <th key={s} className="num">{s}</th>)}</tr>
                </thead>
                <tbody>
                  {Object.entries(m.summary_statistics).map(([col, stats]) => (
                    <tr key={col}><td>{col}</td>{Object.values(stats).map((v, i) => <td key={i} className="num">{fmtSig(v, 6)}</td>)}</tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        </>
      )}
    </section>
  );
}

export function AlignmentPanel({ alignment, consent, onConsent }: {
  alignment: AlignmentInfo;
  consent: boolean;
  onConsent: (v: boolean) => void;
}) {
  if (!alignment.needs_resampling) {
    return (
      <Alert tone="success" title="Wavelengths match the reference grid">
        <p>Your spectrum uses the same wavelengths as the references ({alignment.target_grid.name}), so no resampling is needed.</p>
      </Alert>
    );
  }
  return (
    <section className="panel" aria-labelledby="resample-heading">
      <div className="panel-head">
        <h2 id="resample-heading" style={{ fontSize: "1.25rem" }}>Resampling required</h2>
        <span className="badge badge-warm">{alignment.blocked ? "Not possible" : "Needs your approval"}</span>
      </div>
      {alignment.explanation && <p>{alignment.explanation}</p>}
      {alignment.blocked ? (
        <Alert tone="error" title="This spectrum cannot be compared">
          <p>{alignment.blocking_reason}</p>
        </Alert>
      ) : (
        <>
          <dl className="meta">
            <dt>Your spectrum</dt>
            <dd>{alignment.input.n_points} measured points, {fmtRange(alignment.input.wavelength_range_nm, 1, "nm")}
              {alignment.input.median_spacing_nm !== null && `, typical spacing ${fmtSig(alignment.input.median_spacing_nm, 3)} nm`}</dd>
            <dt>Reference grid</dt>
            <dd>{alignment.target_grid.name}, {fmtRange(alignment.target_grid.wavelength_range_nm, 1, "nm")}
              {alignment.target_grid.spacing_range_nm && `, spacing ${fmtSig(alignment.target_grid.spacing_range_nm[0], 3)} to ${fmtSig(alignment.target_grid.spacing_range_nm[1], 3)} nm`}</dd>
            <dt>Proposed</dt>
            <dd>Estimate your spectrum at the {alignment.target_channels_in_measured_range} reference wavelengths inside your measured range ({alignment.method}).</dd>
            {alignment.interpolated_per_measured !== null && alignment.interpolated_per_measured > 1 && (
              <>
                <dt>Density</dt>
                <dd>About {fmtFixed(alignment.interpolated_per_measured)} reference wavelengths per measured point. Features narrower than your point spacing cannot be recovered.</dd>
              </>
            )}
          </dl>
          <Alert tone="warning" title="Interpolation does not create new spectral resolution">
            <p>Interpolated values are estimates between your measured points, not new measurements. Your spectrum keeps the resolution of the instrument that measured it.</p>
          </Alert>
          <MessageList tone="info" title="Limitations of resampling" items={alignment.resampling_limitations} />
          <label className="check" style={{ marginTop: 16 }}>
            <input type="checkbox" checked={consent} onChange={(e) => onConsent(e.target.checked)} />
            <span>I approve resampling my spectrum onto the reference wavelengths, with the limitations above.</span>
          </label>
          {!consent && (
            <p className="hint" style={{ marginTop: 8 }}>
              Without approval the comparison is not run: a spectrum on different wavelengths cannot be compared channel by channel.
            </p>
          )}
        </>
      )}
    </section>
  );
}
