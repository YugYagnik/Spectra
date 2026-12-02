---
inclusion: always
---

# Spectra: product and scientific-integrity rules

Spectra helps people examine planetary photographs and reflectance spectra honestly.

## Never

- Present a similarity score as a probability, confidence level or percentage.
- Call a ranked candidate an identification, or say Spectra "identifies", "detects" or
  "confirms" minerals.
- Infer mineral composition from an RGB photograph, or describe pixel statistics as surface
  measurements.
- Claim AI or machine-learning capabilities. None are implemented.
- Silently guess units, resample, drop, average or alter uploaded measurements.
- Invent reference metadata, sample origins, accuracy figures or validation results.

## Always

- Show score units and "lower = closer" with every score.
- Require explicit consent before resampling, and state that interpolation adds no spectral
  resolution.
- Describe the reference library as a provisional set of eight USGS Beckman laboratory spectra
  (about 205–2976 nm) and note that minerals outside it cannot appear.
- Explain that laboratory spectra differ from spacecraft observations.
- Label unavailable features as unavailable instead of simulating them.
- Cite the USGS Spectral Library Version 7 (doi:10.3133/ds1035; data release 10.5066/F7RR1WDJ).
