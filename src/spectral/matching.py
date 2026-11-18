"""
Spectral comparison and ranking against reference spectra.

What a result means
-------------------
Each method returns a DISTANCE or ERROR: lower means the two spectra are
numerically closer over the channels compared.  It is not a probability, not a
confidence level, and not a mineral identification.  A close numerical match
can arise from a different mineral with similar features, from mixtures, or
from limited wavelength coverage; a real identification needs diagnostic
absorption features, context and, ideally, independent evidence.

Pipeline for one unknown/reference pair (see ``prepare_pair``)
---------------------------------------------------------------
1. Grid check: both spectra must share one wavelength grid.  Different grids
   are rejected; resample explicitly with
   ``src.spectral.preprocessing.resample_linear`` beforehand if appropriate.
2. Optional wavelength-range selection (same range for both).
3. Overlap: keep only channels valid in BOTH spectra.  Too few channels or too
   narrow a span -> ``InsufficientOverlapError`` (no score is produced).
4. Optional continuum removal, then optional normalisation, applied to both
   spectra on the identical overlap channels.
5. Score with the chosen method.

Methods are kept in a registry so more can be added (``register_method``).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields, replace
from typing import Any, Callable, Iterable, Literal

import numpy as np

import math
from numbers import Integral, Real

from src.spectral.errors import (
    ComparisonError,
    GridMismatchError,
    InsufficientOverlapError,
    PreprocessingUndefinedError,
    ScoreUndefinedError,
)
from src.spectral.preprocessing import (
    check_grid_compatibility,
    mask_channels,
    normalise,
    remove_continuum,
    resolution_assessment,
    select_wavelength_range,
)
from src.spectral.spectrum import Spectrum

INTERPRETATION_NOTE = (
    "Numerical spectral similarity only. This is not a mineral identification "
    "and the score is not a probability or confidence level."
)

GLOBAL_CAVEATS: tuple[str, ...] = (
    "Scores rank numerical similarity between spectra over the channels compared. "
    "They are not probabilities and do not establish mineral identity.",
    "A strong numerical match is not a scientifically reliable identification. "
    "That requires diagnostic absorption features, geological context and, "
    "ideally, independent measurements.",
    "Reflectance spectra alone do not determine elemental composition.",
    "Reference spectra are laboratory measurements of prepared samples and are not "
    "equivalent to remote or planetary observations.",
    "Only the supplied reference spectra were compared. A material that is not in "
    "the reference set cannot appear as a candidate, and the best-ranked candidate "
    "may still be wrong.",
)


__all__ = [
    "ComparisonError", "GridMismatchError", "InsufficientOverlapError",
    "PreprocessingUndefinedError", "ScoreUndefinedError",
    "spectral_angle", "root_mean_square_error", "ComparisonMethod", "METHODS",
    "register_method", "MatchConfig", "PreparedPair", "prepare_pair", "MatchCandidate",
    "ExcludedReference", "MatchReport", "compare", "match", "ComparisonData",
    "comparison_data",
]


# ---------------------------------------------------------------------------
# Comparison methods
# ---------------------------------------------------------------------------

def spectral_angle(a: np.ndarray, b: np.ndarray) -> float:
    """
    Spectral Angle Mapper: the angle (radians) between two spectra as vectors.

    0 = identical shape.  Insensitive to a uniform positive scale factor
    (overall brightness).  Range 0..pi; for non-negative reflectance 0..pi/2.
    """
    a, b = np.asarray(a, float), np.asarray(b, float)
    if a.shape != b.shape or a.ndim != 1 or a.size == 0:
        raise ValueError("spectral_angle needs two non-empty 1-D arrays of equal length.")
    na, nb = float(np.linalg.norm(a)), float(np.linalg.norm(b))
    if na == 0.0 or nb == 0.0:
        raise ScoreUndefinedError(
            "spectral angle is undefined: at least one spectrum is all zeros on the compared channels."
        )
    cos = float(np.dot(a, b) / (na * nb))
    return float(np.arccos(np.clip(cos, -1.0, 1.0)))


def root_mean_square_error(a: np.ndarray, b: np.ndarray) -> float:
    """
    Root mean square difference between two spectra, channel by channel.

    0 = identical values.  Sensitive to overall brightness unless both spectra
    are normalised (or continuum-removed) first.  Units: reflectance after
    whatever preprocessing was applied.
    """
    a, b = np.asarray(a, float), np.asarray(b, float)
    if a.shape != b.shape or a.ndim != 1 or a.size == 0:
        raise ValueError("root_mean_square_error needs two non-empty 1-D arrays of equal length.")
    return float(np.sqrt(np.mean((a - b) ** 2)))


@dataclass(frozen=True)
class ComparisonMethod:
    """A registered comparison method and how to read its score."""

    key: str
    label: str
    score_name: str
    score_kind: Literal["distance", "error"]
    score_units: str
    lower_is_better: bool
    brightness_sensitive: bool
    description: str
    compute: Callable[[np.ndarray, np.ndarray], float] = field(repr=False, compare=False)


METHODS: dict[str, ComparisonMethod] = {}


def register_method(method: ComparisonMethod) -> None:
    """Add a comparison method to the registry."""
    if method.key in METHODS:
        raise ValueError(f"method {method.key!r} is already registered.")
    METHODS[method.key] = method


register_method(ComparisonMethod(
    key="sam",
    label="Spectral Angle Mapper (SAM)",
    score_name="spectral_angle_rad",
    score_kind="distance",
    score_units="radians",
    lower_is_better=True,
    brightness_sensitive=False,
    description="Angle between the two spectra as vectors; 0 = identical shape.",
    compute=spectral_angle,
))
register_method(ComparisonMethod(
    key="rmse",
    label="Root mean square error (RMSE)",
    score_name="rmse",
    score_kind="error",
    score_units="reflectance (after preprocessing)",
    lower_is_better=True,
    brightness_sensitive=True,
    description="Root mean square of channel-by-channel differences; 0 = identical values.",
    compute=root_mean_square_error,
))


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class MatchConfig:
    """
    Explicit choices for one comparison run.  Nothing else is applied.

    method:
        Registry key, e.g. ``"sam"`` or ``"rmse"``.
    wavelength_range_nm:
        ``(min, max)`` to restrict the comparison, or ``None`` for all valid overlap.
    continuum_removal:
        Divide both spectra by their upper convex hull (on the overlap channels).
    normalisation:
        ``None``, ``"max"`` or ``"mean"``; applied to both on the overlap channels.
    min_channels:
        Minimum number of channels valid in both spectra.
    min_span_nm:
        Minimum wavelength span of those channels.
    """

    method: str = "sam"
    wavelength_range_nm: tuple[float, float] | None = None
    continuum_removal: bool = False
    normalisation: Literal["max", "mean"] | None = None
    min_channels: int = 30
    min_span_nm: float = 100.0

    def __post_init__(self) -> None:
        if not isinstance(self.method, str) or self.method not in METHODS:
            raise ValueError(f"unknown method {self.method!r}; available: {sorted(METHODS)}")
        if self.normalisation not in (None, "max", "mean"):
            raise ValueError("normalisation must be None, 'max' or 'mean'.")
        if not isinstance(self.continuum_removal, bool):
            raise ValueError("continuum_removal must be True or False.")
        if isinstance(self.min_channels, bool) or not isinstance(self.min_channels, Integral):
            raise ValueError(f"min_channels must be an integer; got {self.min_channels!r}.")
        if self.min_channels < 2:
            raise ValueError("min_channels must be at least 2.")
        if (isinstance(self.min_span_nm, bool) or not isinstance(self.min_span_nm, Real)
                or not math.isfinite(self.min_span_nm) or self.min_span_nm < 0):
            raise ValueError(f"min_span_nm must be a finite number >= 0; got {self.min_span_nm!r}.")
        if self.wavelength_range_nm is not None:
            try:
                lo, hi = (float(v) for v in self.wavelength_range_nm)
            except (TypeError, ValueError):
                raise ValueError(
                    f"wavelength_range_nm must be a (min, max) pair of numbers; got {self.wavelength_range_nm!r}."
                ) from None
            if not (math.isfinite(lo) and math.isfinite(hi)) or not lo < hi:
                raise ValueError("wavelength_range_nm must be finite (min, max) with min < max.")
            object.__setattr__(self, "wavelength_range_nm", (lo, hi))
            if (hi - lo) < self.min_span_nm:
                raise ValueError(
                    f"wavelength_range_nm spans {hi - lo:g} nm, less than min_span_nm "
                    f"({self.min_span_nm:g} nm); no comparison could ever pass."
                )
        object.__setattr__(self, "min_channels", int(self.min_channels))
        object.__setattr__(self, "min_span_nm", float(self.min_span_nm))

    def describe(self) -> tuple[str, ...]:
        steps = ["grid compatibility check (no resampling)"]
        if self.wavelength_range_nm:
            steps.append(f"wavelength range {self.wavelength_range_nm[0]:g}-{self.wavelength_range_nm[1]:g} nm")
        steps.append("restriction to channels valid in both spectra")
        if self.continuum_removal:
            steps.append("continuum removal (upper convex hull)")
        if self.normalisation:
            steps.append(f"normalisation by {self.normalisation}")
        return tuple(steps)


# ---------------------------------------------------------------------------
# Pair preparation
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PreparedPair:
    """Two spectra prepared identically and restricted to their common channels."""

    unknown: Spectrum
    reference: Spectrum
    channels: np.ndarray          # boolean mask on the shared grid
    n_channels: int
    wavelength_range_nm: tuple[float, float]


def prepare_pair(unknown: Spectrum, reference: Spectrum, config: MatchConfig) -> PreparedPair:
    """Apply the configured steps to both spectra on the same channels."""
    check_grid_compatibility(unknown, reference)
    u, r = unknown, reference
    if config.wavelength_range_nm:
        lo, hi = config.wavelength_range_nm
        u, r = select_wavelength_range(u, lo, hi), select_wavelength_range(r, lo, hi)

    overlap = u.valid & r.valid
    n = int(overlap.sum())
    if n < config.min_channels:
        raise InsufficientOverlapError(
            f"only {n} channel(s) are valid in both '{unknown.name}' and "
            f"'{reference.name}'; at least {config.min_channels} are required."
        )
    w = u.wavelength_nm[overlap]
    span = float(w.max() - w.min())
    if span < config.min_span_nm:
        raise InsufficientOverlapError(
            f"overlapping valid channels of '{unknown.name}' and '{reference.name}' "
            f"span only {span:.1f} nm; at least {config.min_span_nm:g} nm is required."
        )

    reason = "not valid in both spectra"
    u, r = mask_channels(u, ~overlap, reason), mask_channels(r, ~overlap, reason)
    if config.continuum_removal:
        u, r = remove_continuum(u), remove_continuum(r)
    if config.normalisation:
        u, r = normalise(u, config.normalisation), normalise(r, config.normalisation)
    if not np.array_equal(u.valid, overlap) or not np.array_equal(r.valid, overlap):
        # Preprocessing produced a non-finite value on a compared channel
        # (e.g. overflow); the requested preprocessing is undefined for this pair.
        raise PreprocessingUndefinedError(
            f"preprocessing produced non-finite values for '{unknown.name}' or '{reference.name}'."
        )
    return PreparedPair(u, r, overlap, n, (float(w.min()), float(w.max())))


# ---------------------------------------------------------------------------
# Results
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class MatchCandidate:
    """
    One reference compared against the unknown, with the evidence behind it.

    ``score`` is a distance or error (see ``score_kind``); lower is closer.
    There is intentionally no probability or confidence field.
    """

    rank: int
    reference_name: str
    mineral_name: str | None
    catalogue_key: str | None
    sample_id: str | None
    spectrometer_code: str | None
    instrument_family: str | None
    method: str
    method_label: str
    score_name: str
    score: float
    score_kind: str
    score_units: str
    lower_is_better: bool
    score_gap_to_next: float | None
    n_channels: int
    wavelength_range_nm: tuple[float, float]
    preprocessing: tuple[str, ...]
    unknown_operations: tuple[str, ...]
    reference_operations: tuple[str, ...]
    warnings: tuple[str, ...]
    limitations: tuple[str, ...]
    details: dict[str, float]
    resolution_status: str = "fwhm_unknown"
    interpretation: str = INTERPRETATION_NOTE
    reference: Spectrum | None = field(default=None, repr=False, compare=False)

    def to_dict(self) -> dict[str, Any]:
        """JSON-safe fields (the attached reference Spectrum is omitted)."""
        return {f.name: _jsonable(getattr(self, f.name)) for f in fields(self) if f.name != "reference"}


@dataclass(frozen=True)
class ExcludedReference:
    """A reference that produced no score, and why."""

    reference_name: str
    catalogue_key: str | None
    reason: str
    error_type: str = "ComparisonError"


def _jsonable(value: Any) -> Any:
    """
    Convert to plain JSON types (dict/list/str/int/float/bool/None).

    Raises ``ValueError`` on a non-finite float: a NaN or infinity in a result
    would be misleading, and every score is already checked to be finite.
    """
    if value is None or isinstance(value, (str, bool)):
        return value
    if isinstance(value, np.bool_):
        return bool(value)
    if isinstance(value, (Integral, np.integer)):
        return int(value)
    if isinstance(value, (Real, np.floating)):
        f = float(value)
        if not math.isfinite(f):
            raise ValueError(f"non-finite value {f!r} cannot be serialised in a match result.")
        return f
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, np.ndarray):
        return [_jsonable(v) for v in value.tolist()]
    raise TypeError(f"cannot serialise object of type {type(value).__name__} in a match result.")


@dataclass(frozen=True)
class MatchReport:
    """Ranked candidates plus everything needed to interpret them."""

    unknown_name: str
    method: str
    method_label: str
    score_name: str
    score_kind: str
    lower_is_better: bool
    config: dict[str, Any]
    candidates: tuple[MatchCandidate, ...]
    excluded: tuple[ExcludedReference, ...]
    caveats: tuple[str, ...]

    @property
    def status(self) -> str:
        return "candidates_ranked" if self.candidates else "no_valid_comparison"

    @property
    def best(self) -> MatchCandidate | None:
        return self.candidates[0] if self.candidates else None

    def to_dict(self) -> dict[str, Any]:
        """JSON-safe representation for a frontend (``json.dumps(..., allow_nan=False)`` works)."""
        return {
            "unknown_name": self.unknown_name,
            "status": self.status,
            "method": self.method,
            "method_label": self.method_label,
            "score_name": self.score_name,
            "score_kind": self.score_kind,
            "lower_is_better": self.lower_is_better,
            "config": _jsonable(dict(self.config)),
            "candidates": [c.to_dict() for c in self.candidates],
            "excluded": [_jsonable(asdict(e)) for e in self.excluded],
            "caveats": _jsonable(self.caveats),
        }


def _meta(s: Spectrum, key: str) -> Any:
    return s.metadata.get(key)


def _pair_warnings(unknown: Spectrum, reference: Spectrum, pair: PreparedPair,
                   method: ComparisonMethod, config: MatchConfig,
                   resolution_warnings: tuple[str, ...]) -> list[str]:
    warns: list[str] = list(resolution_warnings)
    if method.brightness_sensitive and not (config.normalisation or config.continuum_removal):
        warns.append(
            f"{method.label} is sensitive to overall brightness (grain size, illumination) "
            "and no normalisation or continuum removal was applied."
        )
    u_avail = unknown.valid.copy()
    if config.wavelength_range_nm:
        lo, hi = config.wavelength_range_nm
        u_avail &= (unknown.wavelength_nm >= lo) & (unknown.wavelength_nm <= hi)
    if u_avail.sum() and pair.n_channels < 0.5 * u_avail.sum():
        warns.append(
            f"Only {pair.n_channels} of the unknown's {int(u_avail.sum())} available "
            "channels overlap with this reference's valid channels."
        )
    warns.extend(unknown.warnings)
    warns.extend(reference.warnings)
    return warns


def compare(unknown: Spectrum, reference: Spectrum, config: MatchConfig) -> MatchCandidate:
    """
    Score one reference against the unknown (rank is set to 1; ``match`` re-ranks).

    Raises a ``ComparisonError`` subclass for expected data problems
    (``GridMismatchError``, ``InsufficientOverlapError``,
    ``PreprocessingUndefinedError``, ``ScoreUndefinedError``); never returns a
    score for incompatible or insufficient data.  Anything else is a bug and
    propagates unchanged.
    """
    if not isinstance(unknown, Spectrum) or not isinstance(reference, Spectrum):
        raise TypeError("compare() needs two Spectrum objects.")
    method = METHODS[config.method]
    pair = prepare_pair(unknown, reference, config)
    a = pair.unknown.reflectance[pair.channels]
    b = pair.reference.reflectance[pair.channels]
    if not (np.isfinite(a).all() and np.isfinite(b).all()):
        # prepare_pair guarantees finite inputs; reaching here is a bug, not data.
        raise RuntimeError("internal error: non-finite values reached the comparison method.")
    raw_score = method.compute(a, b)
    try:
        score = float(raw_score)
    except (TypeError, ValueError):
        raise TypeError(
            f"method {method.key!r} returned {type(raw_score).__name__}, not a number."
        ) from None
    if not math.isfinite(score):
        raise ScoreUndefinedError(
            f"{method.label} produced a non-finite score ({score!r}) for '{unknown.name}' "
            f"vs '{reference.name}'; no score is reported."
        )
    resolution_status, resolution_warnings = resolution_assessment(unknown, reference, pair.channels)
    details: dict[str, float] = {}
    if config.method == "sam":
        details["spectral_angle_deg"] = float(np.degrees(score))
    limitations = tuple(_meta(reference, "limitations") or ())
    return MatchCandidate(
        rank=1,
        reference_name=reference.name,
        mineral_name=_meta(reference, "mineral_name"),
        catalogue_key=_meta(reference, "catalogue_key"),
        sample_id=_meta(reference, "sample_id"),
        spectrometer_code=_meta(reference, "spectrometer_code"),
        instrument_family=_meta(reference, "instrument_family"),
        method=method.key,
        method_label=method.label,
        score_name=method.score_name,
        score=score,
        score_kind=method.score_kind,
        score_units=method.score_units,
        lower_is_better=method.lower_is_better,
        score_gap_to_next=None,
        n_channels=pair.n_channels,
        wavelength_range_nm=pair.wavelength_range_nm,
        preprocessing=config.describe(),
        unknown_operations=pair.unknown.operations,
        reference_operations=pair.reference.operations,
        warnings=tuple(dict.fromkeys(
            _pair_warnings(unknown, reference, pair, method, config, resolution_warnings)
        )),
        limitations=limitations,
        details=details,
        resolution_status=resolution_status,
        reference=reference,
    )


def match(unknown: Spectrum, references: Iterable[Spectrum],
          config: MatchConfig | None = None) -> MatchReport:
    """
    Compare the unknown against every reference and rank the results.

    References that cannot be compared for an EXPECTED data reason (a
    ``ComparisonError``: different grid, insufficient overlap, undefined
    preprocessing, undefined score) are listed in ``excluded`` with the reason
    and error type; they are never scored.  Every other exception is a bug or
    a misuse and propagates.  If none can be compared, ``candidates`` is empty
    and ``status`` is ``"no_valid_comparison"``.
    """
    config = config or MatchConfig()
    if not isinstance(config, MatchConfig):
        raise TypeError("config must be a MatchConfig.")
    if not isinstance(unknown, Spectrum):
        raise TypeError("unknown must be a Spectrum.")
    method = METHODS[config.method]
    scored: list[MatchCandidate] = []
    excluded: list[ExcludedReference] = []
    refs = list(references)
    for ref in refs:
        if not isinstance(ref, Spectrum):
            raise TypeError(f"every reference must be a Spectrum; got {type(ref).__name__}.")
        try:
            scored.append(compare(unknown, ref, config))
        except ComparisonError as exc:
            excluded.append(ExcludedReference(
                ref.name, _meta(ref, "catalogue_key"), str(exc), type(exc).__name__,
            ))

    sign = 1.0 if method.lower_is_better else -1.0
    scored.sort(key=lambda c: (sign * c.score, c.reference_name))
    ranked = []
    for i, c in enumerate(scored):
        gap = abs(scored[i + 1].score - c.score) if i + 1 < len(scored) else None
        ranked.append(replace(c, rank=i + 1, score_gap_to_next=gap))

    caveats = GLOBAL_CAVEATS + (
        f"{len(refs)} reference spectra were supplied; {len(ranked)} were scored and "
        f"{len(excluded)} could not be compared.",
    )
    return MatchReport(
        unknown_name=unknown.name,
        method=method.key,
        method_label=method.label,
        score_name=method.score_name,
        score_kind=method.score_kind,
        lower_is_better=method.lower_is_better,
        config=asdict(config),
        candidates=tuple(ranked),
        excluded=tuple(excluded),
        caveats=caveats,
    )


# ---------------------------------------------------------------------------
# Visualisation support (data only; plotting lives in src.visualisation.plots)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ComparisonData:
    """Arrays for plotting one unknown/reference comparison on the channels used."""

    unknown_name: str
    reference_name: str
    method: str
    score_name: str
    score: float
    wavelength_nm: np.ndarray
    unknown_processed: np.ndarray
    reference_processed: np.ndarray
    residual: np.ndarray            # unknown_processed - reference_processed
    unknown_input: np.ndarray       # values before preprocessing, same channels
    reference_input: np.ndarray
    wavelength_range_nm: tuple[float, float]
    preprocessing: tuple[str, ...]


def comparison_data(unknown: Spectrum, reference: Spectrum, config: MatchConfig) -> ComparisonData:
    """Prepare the arrays behind one comparison (raises like ``compare``)."""
    score = compare(unknown, reference, config).score     # same validation as compare()
    pair = prepare_pair(unknown, reference, config)
    m = pair.channels
    u, r = pair.unknown.reflectance[m], pair.reference.reflectance[m]
    method = METHODS[config.method]
    return ComparisonData(
        unknown_name=unknown.name,
        reference_name=reference.name,
        method=method.key,
        score_name=method.score_name,
        score=score,
        wavelength_nm=unknown.wavelength_nm[m].copy(),
        unknown_processed=u.copy(),
        reference_processed=r.copy(),
        residual=u - r,
        unknown_input=unknown.reflectance[m].copy(),
        reference_input=reference.reflectance[m].copy(),
        wavelength_range_nm=pair.wavelength_range_nm,
        preprocessing=config.describe(),
    )
