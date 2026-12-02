/**
 * Types for the Spectra FastAPI backend (src/api).
 *
 * They mirror src/api/serializers.py and MatchReport.to_dict() in
 * src/spectral/matching.py. The backend is the source of truth: nothing in the
 * frontend recalculates a scientific value.
 */

export type Range = [number | null, number | null];

export interface ApiErrorBody {
  error: { status: number; code: string; message: string; details: string[] };
}

export interface Health {
  status: string;
  service: string;
  version: string;
  api_version: string;
  reference_library: { installed: boolean };
}

// -- reference library --------------------------------------------------------

export interface ReferenceEntry {
  key: string;
  display_name: string;
  mineral_class: string;
  sample_id: string;
  spectrometer_code: string;
  archive_record: number;
  archive_title: string;
  composition_label: string | null;
  other_labels: string[];
  origin: string;
  uncertainty_notes: string[];
  limitations: string[];
  loaded: boolean;
  n_channels: number | null;
  n_valid_channels: number | null;
  valid_wavelength_range_nm: Range | null;
  fwhm_range_nm: Range | null;
}

export interface ReferencesResponse {
  available: boolean;
  message: string | null;
  archive: { expected_relative_path: string; override_env_var: string };
  source: { name: string; citation: string; license: string };
  grid: { name: string; n_channels: number; wavelength_range_nm: Range; fwhm_known: boolean } | null;
  references: ReferenceEntry[];
  notes: string[];
}

// -- methods ------------------------------------------------------------------

export interface MethodInfo {
  key: string;
  label: string;
  score_name: string;
  score_kind: string;
  score_units: string;
  lower_is_better: boolean;
  brightness_sensitive: boolean;
  description: string;
  explanation: string | null;
}

export interface MethodsResponse {
  methods: MethodInfo[];
  settings: Record<string, { default: unknown; allowed?: unknown[]; minimum?: number; description?: string }>;
  units: { wavelength_unit: Record<string, string>; reflectance_scale: Record<string, string> };
  upload: { extensions: string[]; max_bytes: number; required_columns: string[] };
  caveats: string[];
}

// -- inspection ---------------------------------------------------------------

export type WavelengthUnit = "nm" | "um";
export type ReflectanceScale = "fraction" | "percent";

export interface FileInfo {
  name: string | null;
  sha256: string;
  size_bytes: number;
}

export interface UnitsInfo {
  wavelength_unit: WavelengthUnit | null;
  reflectance_scale: ReflectanceScale | null;
  units_required: boolean;
  detected: {
    wavelength_unit: WavelengthUnit | null;
    wavelength_reason: string;
    reflectance_scale: ReflectanceScale | null;
    reflectance_reason: string;
  };
  options: { wavelength_unit: Record<string, string>; reflectance_scale: Record<string, string> };
}

export interface Measurements {
  wavelength_range_nm: Range;
  reflectance_range: Range;
  peak: { wavelength_nm: number | null; reflectance: number | null };
  lowest: { wavelength_nm: number | null; reflectance: number | null; note: string };
  summary_statistics: Record<string, Record<string, number | null>>;
}

export interface PreparationInfo {
  ok: boolean;
  wavelength_unit_as_uploaded: string;
  reflectance_scale_as_uploaded: string;
  conversions: string[];
  errors: string[];
  warnings: string[];
  spectrum: { wavelength_nm: (number | null)[]; reflectance: (number | null)[] } | null;
  measurements: Measurements | null;
}

export interface AlignmentInfo {
  needs_resampling: boolean;
  blocked: boolean;
  blocking_reason: string | null;
  resampling_consent_required: boolean;
  target_grid: { name: string; n_channels: number; wavelength_range_nm: Range; spacing_range_nm: Range | null };
  input: { n_points: number; wavelength_range_nm: Range; median_spacing_nm: number | null };
  target_channels_in_measured_range: number;
  measured_points_in_reference_range: number;
  interpolated_per_measured: number | null;
  method: string;
  explanation: string | null;
  resampling_limitations: string[];
}

export interface InspectionResponse {
  file: FileInfo;
  validation: { ok: boolean; errors: string[]; warnings: string[]; n_rows: number | null };
  preview: { wavelength_nm: number | null; reflectance: number | null }[];
  units: UnitsInfo | null;
  preparation: PreparationInfo | null;
  reference_library: { available: boolean; message: string | null; n_references: number | null } | null;
  alignment: AlignmentInfo | null;
}

// -- matching -----------------------------------------------------------------

export interface MatchCandidate {
  rank: number;
  reference_name: string;
  mineral_name: string | null;
  catalogue_key: string | null;
  sample_id: string | null;
  spectrometer_code: string | null;
  instrument_family: string | null;
  method: string;
  method_label: string;
  score_name: string;
  score: number;
  score_kind: string;
  score_units: string;
  lower_is_better: boolean;
  score_gap_to_next: number | null;
  n_channels: number;
  wavelength_range_nm: [number, number];
  preprocessing: string[];
  unknown_operations: string[];
  reference_operations: string[];
  warnings: string[];
  limitations: string[];
  details: { spectral_angle_deg?: number };
  resolution_status: string;
  interpretation: string;
}

export interface ExcludedReference {
  reference_name: string;
  catalogue_key: string | null;
  reason: string;
  error_type: string;
}

export interface MatchReport {
  unknown_name: string;
  status: "candidates_ranked" | "no_valid_comparison";
  method: string;
  method_label: string;
  score_name: string;
  score_kind: string;
  lower_is_better: boolean;
  config: {
    method: string;
    wavelength_range_nm: [number, number] | null;
    continuum_removal: boolean;
    normalisation: string | null;
    min_channels: number;
    min_span_nm: number;
  };
  candidates: MatchCandidate[];
  excluded: ExcludedReference[];
  caveats: string[];
}

export interface ComparisonSeries {
  rank: number;
  reference_name: string;
  score_name: string;
  score: number;
  wavelength_range_nm: Range;
  preprocessing: string[];
  wavelength_nm: (number | null)[];
  unknown_processed: (number | null)[];
  reference_processed: (number | null)[];
  residual: (number | null)[];
  unknown_input: (number | null)[];
  reference_input: (number | null)[];
}

export interface MatchResponse {
  result_key: string;
  file: FileInfo | null;
  validation_warnings: string[];
  input: {
    wavelength_unit_as_uploaded: string;
    reflectance_scale_as_uploaded: string;
    conversions: string[];
    preparation_warnings: string[];
    resampled_onto_reference_grid: boolean;
  };
  alignment: AlignmentInfo | null;
  method: MethodInfo;
  report: MatchReport;
  warnings: string[];
  interpretation_notes: string[];
  resampling_limitations: string[];
  comparisons: ComparisonSeries[];
}

/** Units the user chose (null = let the backend use the unambiguously detected unit). */
export interface UnitChoice {
  wavelengthUnit: WavelengthUnit | null;
  reflectanceScale: ReflectanceScale | null;
}

export interface MatchSettings {
  method: string;
  restrictRange: boolean;
  wavelengthMin: number;
  wavelengthMax: number;
  continuumRemoval: boolean;
  normalisation: "none" | "max" | "mean";
  minChannels: number;
  minSpanNm: number;
}
