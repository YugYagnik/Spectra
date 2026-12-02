import type { FormEvent } from "react";

import type { MatchSettings, MethodInfo } from "../../api/types";

export const DEFAULT_SETTINGS: MatchSettings = {
  method: "sam",
  restrictRange: false,
  wavelengthMin: 400,
  wavelengthMax: 2500,
  continuumRemoval: false,
  normalisation: "none",
  minChannels: 30,
  minSpanNm: 100,
};

const FALLBACK_METHODS: Pick<MethodInfo, "key" | "label" | "explanation">[] = [
  { key: "sam", label: "Spectral Angle Mapper (SAM)", explanation: null },
  { key: "rmse", label: "Root mean square error (RMSE)", explanation: null },
];

function num(v: string, fallback: number) {
  const n = Number(v);
  return v.trim() === "" || !Number.isFinite(n) ? fallback : n;
}

export function SettingsForm({ settings, onChange, onSubmit, methods, disabled, running, disabledReason }: {
  settings: MatchSettings;
  onChange: (s: MatchSettings) => void;
  onSubmit: () => void;
  methods: MethodInfo[] | null;
  disabled: boolean;
  running: boolean;
  disabledReason: string | null;
}) {
  const list = methods ?? FALLBACK_METHODS;
  const selected = list.find((m) => m.key === settings.method);
  const set = <K extends keyof MatchSettings>(k: K, v: MatchSettings[K]) => onChange({ ...settings, [k]: v });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    onSubmit();
  };

  return (
    <form className="panel" aria-labelledby="settings-heading" onSubmit={submit}>
      <h2 id="settings-heading" style={{ fontSize: "1.25rem" }}>Comparison settings</h2>
      <div className="stack">
        <fieldset>
          <legend>Comparison method</legend>
          <div className="choice-group">
            {list.map((m) => (
              <label className="choice" key={m.key}>
                <input type="radio" name="method" value={m.key} checked={settings.method === m.key}
                       onChange={() => set("method", m.key)} />
                {m.label}
              </label>
            ))}
          </div>
          {selected?.explanation && <p className="hint" style={{ marginTop: 8 }}>{selected.explanation}</p>}
        </fieldset>

        <fieldset>
          <legend>Wavelength range</legend>
          <label className="check">
            <input type="checkbox" checked={settings.restrictRange} onChange={(e) => set("restrictRange", e.target.checked)} />
            <span>Compare only part of the wavelength range</span>
          </label>
          <div className="form-grid" style={{ marginTop: 12 }}>
            <div className="field">
              <label htmlFor="wl-min">From (nm)</label>
              <input id="wl-min" type="number" step="10" min="0" value={settings.wavelengthMin}
                     disabled={!settings.restrictRange}
                     onChange={(e) => set("wavelengthMin", num(e.target.value, settings.wavelengthMin))} />
            </div>
            <div className="field">
              <label htmlFor="wl-max">To (nm)</label>
              <input id="wl-max" type="number" step="10" min="0" value={settings.wavelengthMax}
                     disabled={!settings.restrictRange}
                     onChange={(e) => set("wavelengthMax", num(e.target.value, settings.wavelengthMax))} />
            </div>
          </div>
        </fieldset>

        <fieldset>
          <legend>Preprocessing</legend>
          <label className="check">
            <input type="checkbox" checked={settings.continuumRemoval}
                   onChange={(e) => set("continuumRemoval", e.target.checked)} />
            <span>
              Remove the continuum before comparing
              <span className="hint" style={{ display: "block" }}>
                Divides each spectrum by its upper convex hull so absorption features are compared rather than overall slope.
              </span>
            </span>
          </label>
          <div className="field" style={{ marginTop: 12, maxWidth: 320 }}>
            <label htmlFor="normalisation">Normalisation</label>
            <select id="normalisation" value={settings.normalisation}
                    onChange={(e) => set("normalisation", e.target.value as MatchSettings["normalisation"])}>
              <option value="none">None</option>
              <option value="max">Divide by maximum</option>
              <option value="mean">Divide by mean</option>
            </select>
          </div>
        </fieldset>

        <fieldset>
          <legend>Minimum overlap</legend>
          <div className="form-grid">
            <div className="field">
              <label htmlFor="min-channels">Minimum channels</label>
              <input id="min-channels" type="number" min="2" step="1" value={settings.minChannels}
                     onChange={(e) => set("minChannels", Math.round(num(e.target.value, settings.minChannels)))} />
              <span className="hint">Channels valid in both spectra. References with fewer are excluded.</span>
            </div>
            <div className="field">
              <label htmlFor="min-span">Minimum span (nm)</label>
              <input id="min-span" type="number" min="0" step="10" value={settings.minSpanNm}
                     onChange={(e) => set("minSpanNm", num(e.target.value, settings.minSpanNm))} />
              <span className="hint">Wavelength span those channels must cover.</span>
            </div>
          </div>
        </fieldset>

        <div className="row">
          <button type="submit" className="btn btn-primary" disabled={disabled || running}>
            {running ? "Comparing…" : "Compare with references"}
          </button>
          {disabled && disabledReason && <span className="hint">{disabledReason}</span>}
        </div>
      </div>
    </form>
  );
}
