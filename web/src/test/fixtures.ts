/**
 * API fixtures shaped exactly like the FastAPI responses (src/api/serializers.py).
 * Values are illustrative test data, not scientific results.
 */
import type {
  AlignmentInfo,
  Health,
  InspectionResponse,
  MatchResponse,
  MethodsResponse,
  ReferenceEntry,
  ReferencesResponse,
} from "../api/types";

export const HEALTH: Health = {
  status: "ok", service: "Spectra API", version: "0.1.0", api_version: "v1",
  reference_library: { installed: true },
};

const LAB_NOTE = "Laboratory reflectance of a prepared sample (USGS splib07). It is not equivalent to a remote or planetary observation.";

function entry(key: string, display: string, cls: string, sample: string, loaded: boolean): ReferenceEntry {
  return {
    key, display_name: display, mineral_class: cls, sample_id: sample, spectrometer_code: "BECKb",
    archive_record: 1, archive_title: `${display} BECKb AREF`, composition_label: null, other_labels: [],
    origin: "unknown (not stated in the ASCII archive)", uncertainty_notes: [`${display}: origin not stated.`],
    limitations: [LAB_NOTE, `${display}: origin not stated.`], loaded,
    n_channels: loaded ? 480 : null, n_valid_channels: loaded ? 478 : null,
    valid_wavelength_range_nm: loaded ? [205.1, 2976] : null, fwhm_range_nm: loaded ? [0.8, 32] : null,
  };
}

export function references(available: boolean): ReferencesResponse {
  return {
    available,
    message: available ? null : "The USGS Spectral Library archive was not found at `X`. Comparison with reference spectra is unavailable until it is installed (see Data/README.md).",
    archive: { expected_relative_path: "Data/usgs_splib07/ASCIIdata/ASCIIdata_splib07a.zip", override_env_var: "SPECTRA_SPLIB07_ZIP" },
    source: { name: "USGS Spectral Library Version 7 (splib07a)", citation: "Kokaly, R.F., et al., 2017.", license: "U.S. public domain." },
    grid: available ? { name: "USGS Beckman grid (480 channels)", n_channels: 480, wavelength_range_nm: [205.1, 2976], fwhm_known: true } : null,
    references: [
      entry("kaolinite_kga1", "Kaolinite (KGa-1)", "Phyllosilicate (kaolin group clay)", "KGa-1", available),
      entry("hematite_gds27", "Hematite (GDS27)", "Oxide (iron oxide)", "GDS27", available),
      entry("gypsum_hs333_3b", "Gypsum (HS333.3B)", "Sulfate", "HS333.3B", available),
    ],
    notes: [LAB_NOTE, "Only these reference spectra are compared."],
  };
}

export const METHODS: MethodsResponse = {
  methods: [
    { key: "sam", label: "Spectral Angle Mapper (SAM)", score_name: "spectral_angle_rad", score_kind: "distance", score_units: "radians", lower_is_better: true, brightness_sensitive: false, description: "", explanation: "SAM measures the angle between spectra. 0 means the same shape." },
    { key: "rmse", label: "Root mean square error (RMSE)", score_name: "rmse", score_kind: "error", score_units: "reflectance (after preprocessing)", lower_is_better: true, brightness_sensitive: true, description: "", explanation: "RMSE is the typical difference. 0 means identical values." },
  ],
  settings: {},
  units: { wavelength_unit: { nm: "nanometres (nm)", um: "micrometres (µm)" }, reflectance_scale: { fraction: "fraction (0 to 1)", percent: "percent (0 to 100)" } },
  upload: { extensions: [".csv"], max_bytes: 2 * 1024 * 1024, required_columns: ["wavelength_nm", "reflectance"] },
  caveats: [],
};

const RESAMPLE_ALIGNMENT: AlignmentInfo = {
  needs_resampling: true, blocked: false, blocking_reason: null, resampling_consent_required: true,
  target_grid: { name: "USGS Beckman grid (480 channels)", n_channels: 480, wavelength_range_nm: [205.1, 2976], spacing_range_nm: [1.6, 32] },
  input: { n_points: 421, wavelength_range_nm: [400, 2500], median_spacing_nm: 5 },
  target_channels_in_measured_range: 415, measured_points_in_reference_range: 421, interpolated_per_measured: 0.99,
  method: "linear interpolation onto the reference wavelengths; no extrapolation; no instrument-response convolution",
  explanation: "Two spectra can only be compared channel by channel when their values are at the same wavelengths.",
  resampling_limitations: ["No extrapolation: reference wavelengths outside your measured range are left out."],
};

export function inspection(over: Partial<InspectionResponse> = {}): InspectionResponse {
  return {
    file: { name: "spectrum.csv", sha256: "a".repeat(64), size_bytes: 120 },
    validation: { ok: true, errors: [], warnings: [], n_rows: 3 },
    preview: [{ wavelength_nm: 400, reflectance: 0.1 }, { wavelength_nm: 500, reflectance: 0.2 }],
    units: {
      wavelength_unit: "nm", reflectance_scale: "fraction", units_required: false,
      detected: { wavelength_unit: "nm", wavelength_reason: "Values run from 400 to 2500 (nm).", reflectance_scale: "fraction", reflectance_reason: "Largest value 0.3 (fraction)." },
      options: METHODS.units,
    },
    preparation: {
      ok: true, wavelength_unit_as_uploaded: "nm", reflectance_scale_as_uploaded: "fraction", conversions: [], errors: [], warnings: [],
      spectrum: { wavelength_nm: [400, 500, 600], reflectance: [0.1, 0.2, 0.15] },
      measurements: {
        wavelength_range_nm: [400, 600], reflectance_range: [0.1, 0.2],
        peak: { wavelength_nm: 500, reflectance: 0.2 }, lowest: { wavelength_nm: 400, reflectance: 0.1, note: "The lowest value is not necessarily an absorption feature." },
        summary_statistics: { wavelength_nm: { min: 400, max: 600, mean: 500, std: 100, count: 3 } },
      },
    },
    reference_library: { available: true, message: null, n_references: 8 },
    alignment: RESAMPLE_ALIGNMENT,
    ...over,
  };
}

export function matchResult(over: Partial<MatchResponse> = {}): MatchResponse {
  const cand = (rank: number, mineral: string, score: number) => ({
    rank, reference_name: `${mineral} (X${rank})`, mineral_name: mineral, catalogue_key: mineral.toLowerCase(),
    sample_id: `X${rank}`, spectrometer_code: "BECKb", instrument_family: "BECK", method: "sam",
    method_label: "Spectral Angle Mapper (SAM)", score_name: "spectral_angle_rad", score, score_kind: "distance",
    score_units: "radians", lower_is_better: true, score_gap_to_next: rank === 1 ? 0.0682 : null, n_channels: 415,
    wavelength_range_nm: [401.1, 2496] as [number, number], preprocessing: ["grid compatibility check (no resampling)"],
    unknown_operations: [], reference_operations: [], warnings: ["'spectrum.csv' was linearly interpolated onto the grid."],
    limitations: [LAB_NOTE], details: { spectral_angle_deg: score * 57.2958 },
    resolution_status: "resampled_without_convolution",
    interpretation: "Numerical spectral similarity only. This is not a mineral identification and the score is not a probability or confidence level.",
  });
  return {
    result_key: "k".repeat(64),
    file: { name: "spectrum.csv", sha256: "a".repeat(64), size_bytes: 120 },
    validation_warnings: [],
    input: { wavelength_unit_as_uploaded: "nm", reflectance_scale_as_uploaded: "fraction", conversions: [], preparation_warnings: [], resampled_onto_reference_grid: true },
    alignment: RESAMPLE_ALIGNMENT,
    method: METHODS.methods[0],
    report: {
      unknown_name: "spectrum.csv", status: "candidates_ranked", method: "sam", method_label: "Spectral Angle Mapper (SAM)",
      score_name: "spectral_angle_rad", score_kind: "distance", lower_is_better: true,
      config: { method: "sam", wavelength_range_nm: null, continuum_removal: false, normalisation: null, min_channels: 30, min_span_nm: 100 },
      candidates: [cand(1, "Kaolinite", 0.002806), cand(2, "Montmorillonite", 0.071)],
      excluded: [{ reference_name: "Gypsum (HS333.3B)", catalogue_key: "gypsum", reason: "only 12 channel(s) are valid in both; at least 30 are required.", error_type: "InsufficientOverlapError" }],
      caveats: ["Scores rank numerical similarity. They are not probabilities and do not establish mineral identity."],
    },
    warnings: ["'spectrum.csv' was linearly interpolated onto the grid."],
    interpretation_notes: [
      "Lower scores mean a closer numerical match (radians).",
      "Scores are not probabilities or confidence levels.",
      "A ranked candidate is not a confirmed mineral identification.",
    ],
    resampling_limitations: ["No extrapolation: reference wavelengths outside your measured range are left out."],
    comparisons: [1, 2].map((rank) => ({
      rank, reference_name: rank === 1 ? "Kaolinite (X1)" : "Montmorillonite (X2)", score_name: "spectral_angle_rad",
      score: rank === 1 ? 0.002806 : 0.071, wavelength_range_nm: [401.1, 2496] as [number, number], preprocessing: ["grid compatibility check (no resampling)"],
      wavelength_nm: [400, 500, 600], unknown_processed: [0.1, 0.2, 0.15], reference_processed: [0.11, 0.19, 0.16],
      residual: [-0.01, 0.01, -0.01], unknown_input: [0.1, 0.2, 0.15], reference_input: [0.11, 0.19, 0.16],
    })),
    ...over,
  };
}
