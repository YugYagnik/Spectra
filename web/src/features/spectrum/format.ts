/** Display formatting only. Every value comes from the backend unchanged. */

import type { Range } from "../../api/types";

/** Four significant figures, like the Streamlit app's ".4g". */
export function fmtSig(v: number | null | undefined, digits = 4): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "–";
  if (v === 0) return "0";
  const a = Math.abs(v);
  if (a < 1e-4 || a >= 1e6) return v.toExponential(digits - 1);
  return Number(v.toPrecision(digits)).toString();
}

export function fmtFixed(v: number | null | undefined, digits = 1): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "–";
  return v.toFixed(digits);
}

export function fmtRange(r: Range | [number, number] | null | undefined, digits = 1, unit = ""): string {
  if (!r) return "–";
  const s = `${fmtFixed(r[0], digits)} – ${fmtFixed(r[1], digits)}`;
  return unit ? `${s} ${unit}` : s;
}

export const MAX_CSV_BYTES_DEFAULT = 2 * 1024 * 1024;

export type FileCheck = { ok: true } | { ok: false; message: string };

/** Quick checks before upload; the backend repeats them and validates the content. */
export function checkCsvFile(file: File, maxBytes = MAX_CSV_BYTES_DEFAULT): FileCheck {
  if (!file.name.toLowerCase().endsWith(".csv")) {
    return { ok: false, message: `“${file.name}” is not a CSV file. Upload a .csv file with columns wavelength_nm and reflectance.` };
  }
  if (file.size === 0) return { ok: false, message: `“${file.name}” is empty.` };
  if (file.size > maxBytes) {
    return { ok: false, message: `“${file.name}” is larger than the ${(maxBytes / (1024 * 1024)).toFixed(0)} MB upload limit.` };
  }
  return { ok: true };
}
