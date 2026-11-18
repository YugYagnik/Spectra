"""
Analyse → Reflectance spectrum.

Workflow: upload → loader validation → units (confirmed or chosen by the user)
→ preview, metrics, plot → grid check and explicit resampling consent →
comparison settings → ``match()`` → ranked candidates.

Matching runs only when the user presses the compare button, and its result
is stored in ``st.session_state`` under a key built from the file's SHA-256,
the units, the resampling decision and the settings.  Any change to those
makes the stored result stale; it is then hidden, never shown as current.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict

import streamlit as st

from src.spectral.matching import METHODS, MatchConfig, comparison_data, match
from src.spectral.preprocessing import resample_linear
from src.spectral.user_input import (
    REFLECTANCE_SCALES,
    WAVELENGTH_UNITS,
    PreparedUpload,
    assess_units,
    plan_grid_alignment,
    prepare_upload,
)
from src.ui import presenters
from src.ui.components import UploadedSpectrum, render_dataset_overview, upload_and_validate
from src.ui.layout import page_header
from src.ui.services import get_references
from src.visualisation.plots import comparison_figure

RESULT_STATE = "spectrum_match_result"
RUN_COUNT_STATE = "spectrum_match_runs"
COMPARE_BUTTON = "Compare with references"
NORMALISATION_LABELS = {None: "None", "max": "Divide by maximum", "mean": "Divide by mean"}


def render() -> None:
    page_header(
        "Reflectance spectrum",
        "Upload a reflectance spectrum to check the data, plot it and compare it "
        "with laboratory reference spectra.",
    )
    with st.expander("What file can I upload?"):
        st.markdown(
            "A **CSV file** with a header row and two columns:\n\n"
            "- `wavelength_nm`: wavelength, in **nanometres** (for example 350 to 2500) "
            "or **micrometres** (for example 0.35 to 2.5).\n"
            "- `reflectance`: reflected light as a **fraction** (0 to 1) or **percent** "
            "(0 to 100).\n\n"
            "Spectra states the units it detects. When the values could mean more than "
            "one thing, you choose. Rows with missing values are removed and unsorted "
            "wavelengths are sorted; Spectra tells you whenever it does this. Duplicate "
            "wavelengths and infinite values are not changed: you are asked to fix the file."
        )

    upload = upload_and_validate(show_header=False)
    if upload is None:
        return
    prepared = _render_units(upload)
    if prepared is None:
        return
    render_dataset_overview(prepared.converted)
    st.divider()
    _render_comparison(upload, prepared)


# ---------------------------------------------------------------------------
# Units
# ---------------------------------------------------------------------------

def _render_units(upload: UploadedSpectrum) -> PreparedUpload | None:
    assessment = assess_units(upload.data)
    st.subheader("Units")
    tag = upload.sha256[:16]          # a new file starts with fresh choices
    col1, col2 = st.columns(2)
    with col1:
        wl_options = list(WAVELENGTH_UNITS)
        wl_unit = st.radio(
            "Wavelength unit in the file", wl_options,
            index=None if assessment.wavelength_unit is None
            else wl_options.index(assessment.wavelength_unit),
            format_func=WAVELENGTH_UNITS.get, key=f"wavelength_unit_{tag}",
        )
        st.caption(assessment.wavelength_reason)
    with col2:
        rf_options = list(REFLECTANCE_SCALES)
        rf_scale = st.radio(
            "Reflectance scale in the file", rf_options,
            index=None if assessment.reflectance_scale is None
            else rf_options.index(assessment.reflectance_scale),
            format_func=REFLECTANCE_SCALES.get, key=f"reflectance_scale_{tag}",
        )
        st.caption(assessment.reflectance_reason)

    if wl_unit is None or rf_scale is None:
        st.info("Choose the units above to continue. Spectra does not guess units "
                "that cannot be determined reliably from the values.")
        return None

    prepared = prepare_upload(
        upload.data, wl_unit, rf_scale,
        name=upload.file_name or "uploaded spectrum",
        source_file=upload.file_name, content_sha256=upload.sha256,
        assessment=assessment,
    )
    for error in prepared.errors:
        st.error(error)
    for warning in prepared.warnings:
        st.warning(warning)
    if not prepared.ok:
        return None
    if prepared.conversions:
        st.caption("Conversions applied for analysis (your uploaded values are kept "
                   "unchanged): " + " ".join(prepared.conversions))
    else:
        st.caption("No unit conversion was needed.")
    return prepared


# ---------------------------------------------------------------------------
# Comparison
# ---------------------------------------------------------------------------

def _result_key(upload: UploadedSpectrum, prepared: PreparedUpload, resample: bool,
                config: MatchConfig) -> str:
    parts = {
        "sha256": upload.sha256,
        "wavelength_unit": prepared.wavelength_unit,
        "reflectance_scale": prepared.reflectance_scale,
        "resample": resample,
        "config": asdict(config),
    }
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()


def _render_comparison(upload: UploadedSpectrum, prepared: PreparedUpload) -> None:
    st.subheader("Compare with reference spectra")
    st.caption("Ranks how numerically similar your spectrum is to USGS laboratory "
               "reference spectra. It does not identify minerals.")

    load = get_references()
    if not load.available:
        st.warning(load.message)
        return
    refs = load.references
    target = refs[0]
    target_name = f"USGS Beckman grid ({target.n_channels} channels)"
    plan = plan_grid_alignment(prepared.spectrum, target,
                               min_measured_points=MatchConfig().min_channels,
                               target_name=target_name)

    if plan.needs_resampling:
        st.markdown("**Your wavelengths differ from the reference wavelengths**")
        st.markdown(presenters.GRID_EXPLANATION)
        if plan.blocking_reason:
            st.error(plan.blocking_reason)
            return
        st.markdown("\n".join(f"- {line}" for line in presenters.grid_plan_summary(plan)))
        st.markdown("**Limitations of resampling**")
        st.markdown("\n".join(f"- {line}" for line in presenters.RESAMPLING_LIMITATIONS))
        consent = st.checkbox(
            "I approve resampling my spectrum onto the reference wavelengths, "
            "with the limitations above.",
            value=False,
            key=f"resample_consent_{upload.sha256[:16]}_{prepared.wavelength_unit}_"
                f"{prepared.reflectance_scale}",
        )
        if not consent:
            st.info(presenters.NO_CONSENT_MESSAGE)
            return
    else:
        st.caption("Your spectrum uses the same wavelengths as the references, "
                   "so no resampling is needed.")

    config, submitted = _settings_form()
    if config is None:
        return

    key = _result_key(upload, prepared, plan.needs_resampling, config)
    stored = st.session_state.get(RESULT_STATE)
    if submitted and (stored is None or stored["key"] != key):
        unknown = prepared.spectrum
        if plan.needs_resampling:
            unknown = resample_linear(unknown, target.wavelength_nm, target_name=target_name)
        report = match(unknown, refs, config)
        stored = {"key": key, "report": report, "unknown": unknown, "config": config,
                  "resampled": plan.needs_resampling, "n_references": len(refs)}
        st.session_state[RESULT_STATE] = stored
        st.session_state[RUN_COUNT_STATE] = st.session_state.get(RUN_COUNT_STATE, 0) + 1

    if stored is None:
        st.caption(f"Choose the settings and press “{COMPARE_BUTTON}”.")
        return
    if stored["key"] != key:
        st.info("The file, units, resampling approval or settings have changed since the "
                f"last comparison, so those results are no longer shown. Press "
                f"“{COMPARE_BUTTON}” to compare again.")
        return
    _render_results(stored, upload, prepared)


def _settings_form() -> tuple[MatchConfig | None, bool]:
    with st.form("match_settings"):
        method = st.radio("Comparison method", list(METHODS),
                          format_func=lambda k: METHODS[k].label, key="match_method",
                          horizontal=True)
        restrict = st.checkbox("Compare only part of the wavelength range",
                               key="match_restrict")
        col1, col2 = st.columns(2)
        lo = col1.number_input("From (nm)", min_value=0.0, value=400.0, step=10.0,
                               key="match_range_min")
        hi = col2.number_input("To (nm)", min_value=0.0, value=2500.0, step=10.0,
                               key="match_range_max")
        continuum = st.checkbox("Remove the continuum before comparing",
                                key="match_continuum",
                                help="Divides each spectrum by its upper convex hull so "
                                     "that absorption features are compared, not overall slope.")
        normalisation = st.selectbox("Normalisation", list(NORMALISATION_LABELS),
                                     format_func=NORMALISATION_LABELS.get,
                                     key="match_normalisation")
        submitted = st.form_submit_button(COMPARE_BUTTON, type="primary")
    try:
        config = MatchConfig(
            method=method,
            wavelength_range_nm=(lo, hi) if restrict else None,
            continuum_removal=bool(continuum),
            normalisation=normalisation,
        )
    except ValueError as exc:        # invalid user settings, e.g. range too narrow
        st.error(f"These settings cannot be used: {exc}")
        return None, False
    return config, submitted


def _render_results(stored: dict, upload: UploadedSpectrum, prepared: PreparedUpload) -> None:
    report, config = stored["report"], stored["config"]
    st.markdown("**Results**")
    st.caption(" · ".join(presenters.config_summary(config)))
    st.markdown(presenters.method_explanation(report.method))

    if report.candidates:
        st.dataframe(presenters.candidates_table(report), hide_index=True)
    else:
        st.warning("None of the reference spectra could be compared with your spectrum. "
                   "The reasons are listed below.")
    st.markdown("\n".join(f"- {note}" for note in
                          presenters.interpretation_notes(report, stored["n_references"])))

    for warning in presenters.unique_warnings(report):
        st.warning(warning)

    if report.excluded:
        st.markdown("**References not compared**")
        st.dataframe(presenters.exclusions_table(report), hide_index=True)

    if report.candidates:
        labels = {c.rank: f"{c.rank}. {c.mineral_name or c.reference_name}"
                  for c in report.candidates}
        rank = st.selectbox("Show comparison for", list(labels), format_func=labels.get,
                            key="match_detail_rank")
        cand = report.candidates[rank - 1]
        cd = comparison_data(stored["unknown"], cand.reference, config)
        st.plotly_chart(comparison_figure(cd), key="match_detail_figure")
        if cand.limitations:
            st.caption("Reference limitations: " + " ".join(cand.limitations))

    payload = presenters.export_payload(report, prepared, resampled=stored["resampled"],
                                        file_name=upload.file_name,
                                        content_sha256=upload.sha256)
    st.download_button("Download results (JSON)",
                       json.dumps(payload, indent=2, allow_nan=False),
                       file_name="spectra_comparison.json", mime="application/json")
