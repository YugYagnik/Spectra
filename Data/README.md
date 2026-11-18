# Data Directory

Reference spectral data used by Spectra. **Raw archives are not committed to
Git** (see `.gitignore`); each person downloads them from the official source.

---

## USGS Spectral Library Version 7 (measured spectra, ASCII)

### Citation (required)

> Kokaly, R.F., Clark, R.N., Swayze, G.A., Livo, K.E., Hoefen, T.M.,
> Pearson, N.C., Wise, R.A., Benzel, W.M., Lowers, H.A., Driscoll, R.L.,
> and Klein, A.J., 2017, **USGS Spectral Library Version 7**:
> U.S. Geological Survey Data Series 1035, 61 p.
> https://doi.org/10.3133/ds1035
>
> Data release: https://doi.org/10.5066/F7RR1WDJ

### Licence

U.S. public domain (17 U.S.C. 105). Attribution is requested but not legally
required. See the [USGS data licensing policy](https://www.usgs.gov/data-management/data-licensing).

### Download

ScienceBase blocks automated downloads, so use a normal web browser.

1. Open https://doi.org/10.5066/F7RR1WDJ and find the **ASCIIdata** item.
2. Download **`ASCIIdata_splib07a.zip`** (about 20.8 MB). Do not download the
   5.1 GB `usgs_splib07.zip`; it is not needed.
3. Save it, **without extracting**, at:

   ```
   Data/usgs_splib07/ASCIIdata/ASCIIdata_splib07a.zip
   ```

To keep the file elsewhere, set the environment variable
`SPECTRA_SPLIB07_ZIP` to its full path.

### Archive layout (verified)

3,147 `.txt` files, 110 MB uncompressed, under one top-level folder:

```
ASCIIdata_splib07a/
├── ChapterM_Minerals/            1,276 spectra
├── ChapterS_SoilsAndMixtures/      209
├── ChapterO_OrganicCompounds/      360
├── ChapterA_ArtificialMaterials/   290
├── ChapterV_Vegetation/            286
├── ChapterL_Liquids/                24
├── ChapterC_Coatings/               12
├── errorbars/                      679   (errorbars_for_<spectrum>.txt)
└── 11 wavelength / bandpass / wavenumber files (instrument grids)
```

The archive contains **no HTML metadata files**. Sample descriptions, XRD and
similar results are not available from this ZIP.

### File format (verified)

- One title line, then one value per line (`480` values for Beckman spectra).
- The title line looks like ` splib07a Record=4865: Hematite GDS27   BECKa AREF`.
- Wavelength and bandpass files are in **micrometres**. Spectra converts to
  nanometres for internal use (x 1000) and keeps the original values.
- Deleted channels are `-1.23e34` and are masked.
- Spectrum filenames end `<instrument><variant>_AREF.txt` (`AREF` = absolute
  reflectance). The meaning of the variant letter (`a`, `b`, `c`) is not defined
  in the ASCII archive.

### Beckman grid (shared by BECKa, BECKb and BECKc)

| File (under `ASCIIdata_splib07a/`) | Contents |
|---|---|
| `splib07a_Wavelengths_BECK_Beckman_0.2-3.0_microns.txt` | 480 wavelengths, 0.2051-2.9760 um |
| `splib07a_Bandpass_(FWHM)_BECK_Beckman_in_microns.txt` | 480 FWHM values, 0.0008-0.032 um |

The grid is **not uniformly spaced** (steps of 0.0016 to 0.032 um) and the
bandpass varies by channel. Do not assume a regular grid, and do not treat
spectra from different instruments as directly comparable without resampling.
The archive provides one Beckman grid and no separate grids per variant letter.

### Prototype catalogue (Beckman AREF, provisional)

Files are under `ASCIIdata_splib07a/ChapterM_Minerals/`. Labels are copied
verbatim from the filenames; the archive does not define them. Natural vs
synthetic origin, crystallinity and grain size are not stated for any entry.

| Key | File | Record | Deleted channels |
|---|---|---|---|
| `hematite_gds27` | `splib07a_Hematite_GDS27_BECKa_AREF.txt` | 4865 | 6 |
| `olivine_gds71b` | `splib07a_Olivine_GDS71.b_Fo91_lt60um_BECKb_AREF.txt` | 8125 | 13 |
| `enstatite_nmnh128288` | `splib07a_Enstatite_NMNH128288_BECKc_AREF.txt` | 3859 | 5 |
| `labradorite_hs17_3b` | `splib07a_Labradorite_HS17.3B_BECKc_AREF.txt` | 6257 | 3 |
| `jarosite_jr2501` | `splib07a_Jarosite_JR2501_(K)_BECKb_AREF.txt` | 5820 | 1 |
| `kaolinite_kga1` | `splib07a_Kaolinite_KGa-1_(wxl)_BECKb_AREF.txt` | 6043 | 2 |
| `montmorillonite_swy1` | `splib07a_Montmorillonite_SWy-1_BECKb_AREF.txt` | 7333 | 2 |
| `gypsum_hs333_3b` | `splib07a_Gypsum_HS333.3B_(Selenite)_BECKa_AREF.txt` | 4570 | 3 |

Caveats:

- **Jarosite JR2501:** natural/synthetic origin is unknown; do not describe it
  as natural.
- **Montmorillonite SWy-1:** a montmorillonite reference only. It is not
  representative of Martian Fe/Mg smectites.
- **Enstatite:** whether a bronzite or hypersthene spectrum is a better
  Mars-relevant pyroxene reference is unresolved (the archive carries no
  compositions).

### Running the integration tests

```
python -m pytest tests/test_usgs_integration.py -v
```

They read the ZIP directly, extract only 10 small files into a temporary
folder, and are skipped automatically if the archive is absent.
