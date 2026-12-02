# Deployment reference subset

`ASCIIdata_splib07a_subset.zip` contains the 10 files Spectra reads from the
USGS Spectral Library Version 7 ASCII archive (`ASCIIdata_splib07a.zip`):

- the 8 catalogue spectra listed in `Data/README.md`;
- the Beckman wavelength and bandpass (FWHM) grid files.

Each file is copied **byte for byte** at its original path inside the archive.
`MANIFEST.json` lists the SHA-256 of every member and of the source archive.
`tests/test_api_deployment.py` checks that the subset yields exactly the same
reference spectra as the full archive whenever both are present.

It exists so a hosted deployment has its reference data without the full
20.8 MB archive, which ScienceBase does not allow scripts to download. To use
it, set:

```
SPECTRA_SPLIB07_ZIP=Data/reference_subset/ASCIIdata_splib07a_subset.zip
```

Rebuild it after changing the catalogue (the full archive must be installed):

```
python scripts/build_reference_subset.py
```

## Source and licence

Kokaly, R.F., et al., 2017, USGS Spectral Library Version 7: U.S. Geological
Survey Data Series 1035, https://doi.org/10.3133/ds1035. Data release:
https://doi.org/10.5066/F7RR1WDJ.

U.S. public domain (17 U.S.C. 105). Redistribution is permitted; attribution
is requested.
