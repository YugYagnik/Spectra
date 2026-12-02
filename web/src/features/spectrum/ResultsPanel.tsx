import { useState } from "react";

import type { MatchResponse } from "../../api/types";
import { LineChart } from "../../components/charts/LineChart";
import { Alert, MessageList } from "../../components/ui/Feedback";
import { Icon } from "../../components/ui/Icon";
import { fmtFixed, fmtRange, fmtSig } from "./format";

function configSummary(r: MatchResponse): string {
  const c = r.report.config;
  return [
    `Method: ${r.report.method_label}`,
    c.wavelength_range_nm ? `Range ${c.wavelength_range_nm[0]}–${c.wavelength_range_nm[1]} nm` : "All overlapping wavelengths",
    `Continuum removal: ${c.continuum_removal ? "yes" : "no"}`,
    `Normalisation: ${c.normalisation ?? "none"}`,
    `Minimum ${c.min_channels} channels over ${c.min_span_nm} nm`,
  ].join(" · ");
}

function download(result: MatchResponse) {
  const blob = new Blob([JSON.stringify(result, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "spectra-comparison.json";
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export function ResultsPanel({ result }: { result: MatchResponse }) {
  const { report } = result;
  const [rank, setRank] = useState(1);
  const candidate = report.candidates.find((c) => c.rank === rank) ?? report.candidates[0];
  const comparison = result.comparisons.find((c) => c.rank === candidate?.rank);
  const isSam = report.method === "sam";
  const units = result.method.score_units;
  const otherWarnings = [...result.validation_warnings, ...result.input.preparation_warnings];

  return (
    <section className="panel" aria-labelledby="results-heading">
      <div className="panel-head">
        <h2 id="results-heading" style={{ fontSize: "1.4rem" }}>Ranked candidates</h2>
        <button type="button" className="btn btn-secondary btn-small" onClick={() => download(result)}>
          <Icon name="download" size={16} /> Download results (JSON)
        </button>
      </div>
      <p className="hint">{configSummary(result)}</p>

      <div className="stack">
        <Alert tone="info" title="How to read these results">
          <ul>{result.interpretation_notes.map((n) => <li key={n}>{n}</li>)}</ul>
        </Alert>
        {result.method.explanation && <p className="muted">{result.method.explanation}</p>}

        {report.candidates.length === 0 ? (
          <Alert tone="warning" title="No reference could be compared">
            <p>None of the reference spectra could be compared with your spectrum. The reasons are listed below.</p>
          </Alert>
        ) : (
          <div className="table-wrap">
            <table>
              <caption className="visually-hidden">
                Reference spectra ranked by {report.method_label} score. Lower scores mean a closer numerical match.
              </caption>
              <thead>
                <tr>
                  <th className="num">Rank</th>
                  <th>Candidate</th>
                  <th>Sample</th>
                  <th className="num">Score ({units}; lower = closer)</th>
                  {isSam && <th className="num">Angle (°)</th>}
                  <th className="num">Channels</th>
                  <th>Wavelengths compared</th>
                  <th className="num">Gap to next</th>
                  <th><span className="visually-hidden">Comparison</span></th>
                </tr>
              </thead>
              <tbody>
                {report.candidates.map((c) => (
                  <tr key={c.rank} data-selected={c.rank === candidate?.rank}>
                    <td className="num">{c.rank}</td>
                    <td><strong>{c.mineral_name ?? c.reference_name}</strong><br /><span className="hint">{c.reference_name}</span></td>
                    <td>{c.sample_id ?? "–"}</td>
                    <td className="num result-score">{fmtSig(c.score)}</td>
                    {isSam && <td className="num">{fmtFixed(c.details.spectral_angle_deg, 2)}</td>}
                    <td className="num">{c.n_channels}</td>
                    <td>{fmtRange(c.wavelength_range_nm, 1, "nm")}</td>
                    <td className="num">{c.score_gap_to_next === null ? "–" : fmtSig(c.score_gap_to_next)}</td>
                    <td>
                      <button type="button" className="btn btn-ghost btn-small" onClick={() => setRank(c.rank)}
                              aria-pressed={c.rank === candidate?.rank}
                              aria-label={`Show comparison with ${c.mineral_name ?? c.reference_name}`}>
                        View
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {candidate && comparison && (
          <div aria-live="polite">
            <h3 style={{ marginTop: 8 }}>
              Comparison: rank {candidate.rank}, {candidate.mineral_name ?? candidate.reference_name}
            </h3>
            <p className="hint">
              {comparison.score_name} = {fmtSig(comparison.score)} ({units}; lower = closer; not a probability).
              Shown on the {comparison.wavelength_nm.length} channels compared, after: {comparison.preprocessing.join("; ")}.
            </p>
            <LineChart
              label={`Your spectrum and the ${candidate.reference_name} reference after preprocessing`}
              xLabel="Wavelength (nm)"
              yLabel="Reflectance (preprocessed)"
              series={[
                { name: "Your spectrum", x: comparison.wavelength_nm, y: comparison.unknown_processed, color: "#7DD3E8" },
                { name: `Reference: ${comparison.reference_name}`, x: comparison.wavelength_nm, y: comparison.reference_processed, color: "#E6B77A", dash: "6 4" },
              ]}
            />
            <LineChart
              height={180}
              zeroLine
              label="Residual: your spectrum minus the reference"
              xLabel="Wavelength (nm)"
              yLabel="Residual"
              series={[{ name: "Residual (yours − reference)", x: comparison.wavelength_nm, y: comparison.residual, color: "#AAB6C5" }]}
            />
            {candidate.limitations.length > 0 && (
              <MessageList tone="info" title="Reference limitations" items={candidate.limitations} />
            )}
          </div>
        )}

        <MessageList tone="warning" title="Warnings" items={result.warnings} />
        <MessageList tone="warning" title="Input notes" items={otherWarnings} />
        {result.resampling_limitations.length > 0 && (
          <MessageList tone="info" title="Your spectrum was resampled" items={result.resampling_limitations} />
        )}

        {report.excluded.length > 0 && (
          <div>
            <h3>References not compared</h3>
            <div className="table-wrap">
              <table>
                <thead><tr><th>Reference</th><th>Reason</th></tr></thead>
                <tbody>
                  {report.excluded.map((e) => (
                    <tr key={e.reference_name}><td>{e.reference_name}</td><td>{e.reason}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        <details>
          <summary style={{ cursor: "pointer" }}>Scientific caveats</summary>
          <ul className="bullets" style={{ marginTop: 12 }}>
            {report.caveats.map((c) => <li key={c}>{c}</li>)}
          </ul>
        </details>
      </div>
    </section>
  );
}
