"""
Column name and dtype contracts for spectral datasets.

Centralising these constants means a column rename only
ever requires a single edit here.
"""

# Required column names
WAVELENGTH_COL = "wavelength_nm"
REFLECTANCE_COL = "reflectance"

REQUIRED_COLUMNS: tuple[str, ...] = (WAVELENGTH_COL, REFLECTANCE_COL)

# Human-readable axis labels used in plots
AXIS_LABELS: dict[str, str] = {
    WAVELENGTH_COL: "Wavelength (nm)",
    REFLECTANCE_COL: "Reflectance",
}
