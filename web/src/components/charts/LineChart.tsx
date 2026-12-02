import { useId } from "react";

/**
 * Small dependency-free SVG line chart. It only DRAWS the values it is given
 * (all of which come from the backend); it performs no scientific processing.
 * Null values break the line rather than being bridged.
 */

export interface Series {
  name: string;
  x: (number | null)[];
  y: (number | null)[];
  color: string;
  dash?: string;
}

export function niceTicks(min: number, max: number, count = 5): number[] {
  if (!Number.isFinite(min) || !Number.isFinite(max)) return [];
  if (min === max) {
    const pad = Math.abs(min) * 0.1 || 1;
    min -= pad;
    max += pad;
  }
  const raw = (max - min) / Math.max(1, count);
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw) ?? raw;
  const start = Math.ceil(min / step) * step;
  const ticks: number[] = [];
  for (let v = start; v <= max + step * 1e-9; v += step) ticks.push(Number(v.toPrecision(12)));
  return ticks;
}

export function formatTick(v: number): string {
  if (v === 0) return "0";
  const a = Math.abs(v);
  if (a >= 1000) return v.toFixed(0);
  if (a >= 1) return Number(v.toPrecision(4)).toString();
  return Number(v.toPrecision(3)).toString();
}

function extent(values: (number | null)[][]): [number, number] {
  let lo = Infinity;
  let hi = -Infinity;
  for (const arr of values) {
    for (const v of arr) {
      if (v === null || !Number.isFinite(v)) continue;
      if (v < lo) lo = v;
      if (v > hi) hi = v;
    }
  }
  return [lo, hi];
}

export function LineChart({ series, height = 320, xLabel, yLabel, label, zeroLine = false }: {
  series: Series[];
  height?: number;
  xLabel: string;
  yLabel: string;
  label: string;
  zeroLine?: boolean;
}) {
  const descId = useId();
  const width = 800;
  const m = { top: 16, right: 20, bottom: 46, left: 64 };
  const iw = width - m.left - m.right;
  const ih = height - m.top - m.bottom;

  const [x0, x1] = extent(series.map((s) => s.x));
  let [y0, y1] = extent(series.map((s) => s.y));
  if (zeroLine) {
    y0 = Math.min(y0, 0);
    y1 = Math.max(y1, 0);
  }
  if (!Number.isFinite(x0) || !Number.isFinite(y0)) {
    return <p className="muted">No values to plot.</p>;
  }
  const yPad = (y1 - y0) * 0.06 || Math.abs(y1) * 0.1 || 1;
  y0 -= yPad;
  y1 += yPad;
  const xs = (v: number) => m.left + ((v - x0) / (x1 - x0 || 1)) * iw;
  const ys = (v: number) => m.top + ih - ((v - y0) / (y1 - y0 || 1)) * ih;

  const path = (s: Series) => {
    let d = "";
    let pen = false;
    for (let i = 0; i < s.x.length; i++) {
      const xv = s.x[i];
      const yv = s.y[i];
      if (xv === null || yv === null || !Number.isFinite(xv) || !Number.isFinite(yv)) {
        pen = false;
        continue;
      }
      d += `${pen ? "L" : "M"}${xs(xv).toFixed(1)},${ys(yv).toFixed(1)}`;
      pen = true;
    }
    return d;
  };

  const xTicks = niceTicks(x0, x1, 6);
  const yTicks = niceTicks(y0, y1, 5);

  return (
    <figure style={{ margin: 0 }}>
      <svg className="chart" viewBox={`0 0 ${width} ${height}`} role="img" aria-label={label}
           aria-describedby={descId} preserveAspectRatio="xMidYMid meet">
        <desc id={descId}>
          {`${series.map((s) => s.name).join(", ")}. ${xLabel} from ${formatTick(x0)} to ${formatTick(x1)}.`}
        </desc>
        <g className="grid">
          {yTicks.map((t) => <line key={`gy${t}`} x1={m.left} x2={m.left + iw} y1={ys(t)} y2={ys(t)} />)}
        </g>
        {zeroLine && y0 < 0 && y1 > 0 && (
          <line x1={m.left} x2={m.left + iw} y1={ys(0)} y2={ys(0)} stroke="#AAB6C5" strokeDasharray="3 4" />
        )}
        <g className="axis">
          <line x1={m.left} x2={m.left + iw} y1={m.top + ih} y2={m.top + ih} />
          <line x1={m.left} x2={m.left} y1={m.top} y2={m.top + ih} />
          {xTicks.map((t) => (
            <g key={`x${t}`}>
              <line x1={xs(t)} x2={xs(t)} y1={m.top + ih} y2={m.top + ih + 5} />
              <text x={xs(t)} y={m.top + ih + 20} textAnchor="middle">{formatTick(t)}</text>
            </g>
          ))}
          {yTicks.map((t) => (
            <text key={`y${t}`} x={m.left - 8} y={ys(t) + 4} textAnchor="end">{formatTick(t)}</text>
          ))}
          <text x={m.left + iw / 2} y={height - 6} textAnchor="middle">{xLabel}</text>
          <text transform={`translate(14 ${m.top + ih / 2}) rotate(-90)`} textAnchor="middle">{yLabel}</text>
        </g>
        {series.map((s) => (
          <path key={s.name} d={path(s)} fill="none" stroke={s.color} strokeWidth={1.8}
                strokeDasharray={s.dash} strokeLinejoin="round" />
        ))}
      </svg>
      {series.length > 1 && (
        <figcaption className="legend">
          {series.map((s) => (
            <span key={s.name}>
              <span className="legend-swatch" style={{ background: s.color }} />
              {s.name}
            </span>
          ))}
        </figcaption>
      )}
    </figure>
  );
}
