# SAR Flood Analysis — Sentinel-1 Flood Mapping Across Three Events

A Sentinel-1 SAR change-detection flood mapping pipeline applied to three contrasting flood events, each validated against Copernicus Emergency Management Service (EMS) delineations:

| Case study | Event | Flood type |
|---|---|---|
| [Emilia-Romagna](emilia_romagna/) | Italy, May 2023 | Riverine / levee failure, rapid recession |
| [Wroclaw](wroclaw/) | Poland, Storm Boris, Sep 2024 | Riverine flood wave along the Oder |
| [Jacobabad](jacobabad/) | Pakistan, monsoon, Aug 2022 | Persistent plain inundation, dry baseline |

**Main finding.** Mapping skill depends less on the detection algorithm than on:
1. when the satellite image is acquired relative to the flood;
2. how closely the reference map matches that moment;
3. scoring only where the reference actually mapped.

On that basis, one simple change-detection method reaches IoU 0.32–0.69 across all three events, with precision of 0.70–0.79.

---

## Results

| Case study | Reference (time vs S1 pass) | IoU | Precision | Recall | F1 | IoU, Otsu threshold (no reference) |
|---|---|---|---|---|---|---|
| Emilia-Romagna | EMSR664 MONIT03, COSMO-SkyMed (12.5 h earlier) | **0.323** | 0.702 | 0.374 | 0.488 | 0.322 |
| Wroclaw | EMSR756 DEL, Sentinel-2 (6.7 h earlier) | **0.546** | 0.794 | 0.636 | 0.707 | 0.456 |
| Jacobabad | EMSR629 DEL (same day) | **0.688** | 0.763 | 0.875 | 0.815 | 0.589 |

All scores are pixel-level, at 20 m, inside the EMS-mapped area. The calibrated threshold maximises IoU against the reference, so it is a best case. The Otsu threshold uses no reference data and represents what could be produced operationally before any validation product exists.

**Separation of the flood signal from the background** (mean ΔVV inside vs outside the reference flood polygons):

| Case study | Inside flood | Outside flood | Separation |
|---|---|---|---|
| Emilia-Romagna | −7.8 dB | −0.5 dB | 7.3 dB |
| Wroclaw | −4.9 dB | +1.8 dB | 6.7 dB |
| Jacobabad | −9.5 dB | −1.8 dB | 7.6 dB |

Wroclaw's background brightened after several days of extreme rain on soil and harvested fields. The flood still shows clearly as a decrease against it.

**Reference timing matters most.** For Emilia-Romagna, the same detection scores IoU 0.08, 0.14 and 0.32 against EMS products acquired 4.5 days, 3.5 days and 12.5 hours before the Sentinel-1 pass, as the floodwater receded. For Wroclaw, swapping the post-event image from 15 to 18 September takes IoU from 0.04 to 0.55 with the pipeline otherwise unchanged.

---

## Methodology

```
CDSE search & download → SNAP RTC (γ⁰, dB) → co-located pre/post composites
   → change detection → masking → minimum mapping unit → threshold (calibrated + Otsu)
   → validation inside EMS-mapped area → figures
```

1. **Scene selection.** Pre- and post-event Sentinel-1 IW GRDH scenes from the same relative orbit. The catalogue frame covering the largest share of the study area is selected.
2. **Radiometric terrain correction.** pyroSAR / ESA SNAP: thermal and border noise removal, calibration, terrain flattening, Range-Doppler terrain correction (SRTM 1″), output at 20 m in UTM and dB.
3. **Grid alignment.** SNAP sets each output grid's origin from that acquisition's footprint, and pre/post outputs in these case studies were offset by 30–100 m. The post-event raster is resampled onto the pre-event grid by map coordinates before any differencing.
4. **Change detection.** Log-ratio change per polarisation, ΔVV and ΔVH (post − pre, in dB). The flood metric is the magnitude of the *decreases* only, √(min(ΔVV,0)² + min(ΔVH,0)²). This targets the specular drop over open water and ignores increases from crop growth, soil moisture and urban double-bounce. Three other metrics were tested on every event (below).
5. **Masking.** JRC Global Surface Water occurrence ≥ 75 % (permanent water); SRTM slope > 5°. A 2° slope limit was found to remove up to 14 % of mapped flood (levees, banks, terrace edges).
6. **Minimum mapping unit.** 0.5 ha (raster sieve, 4-connectivity).
7. **Thresholding.**
   - *Calibrated:* 30-step sweep (0.1–15 dB) maximising IoU against the EMS product nearest in time to the post-event scene.
   - *Otsu:* the threshold maximising between-class variance of the metric, with no reference used.
8. **Validation.** Pixel-level IoU, precision, recall and F1, scored only inside the EMS area of interest, excluding areas EMS marked "Not Analysed". Metrics over the full processing bbox and against every available EMS product are also written to `data/validation/validation_summary.json`.

**Detection metric comparison** (calibrated IoU):

| Metric | Emilia-Romagna | Wroclaw | Jacobabad |
|---|---|---|---|
| `directional_decrease` (used) | **0.323** | **0.546** | 0.688 |
| `vv_only` | 0.297 | 0.538 | 0.698 |
| `combined_magnitude` | 0.305 | 0.302 | 0.665 |
| `pol_ratio` | 0.030 | 0.142 | 0.287 |

### Per-case parameters

| Parameter | Emilia-Romagna | Wroclaw | Jacobabad |
|---|---|---|---|
| Pre / post (UTC) | 10 / 22 May 2023, 05:19 | 6 / 18 Sep 2024, 16:35 | 25 Jul / 30 Aug 2022, 01:25 |
| Orbit | Descending, track 44 | Ascending, track 175 | Descending |
| Projection | UTM 32N | UTM 33N | UTM 42N |
| Calibrated / Otsu threshold | 7.29 / 6.77 dB | 3.18 / 6.65 dB | 5.75 / 11.16 dB |
| EMS activation / AOI | EMSR664 AOI01 | EMSR756 AOI06 | EMSR629 AOI01 |

---

## Lessons for operational flood mapping

- **Timing beats algorithm.** At Wroclaw, no detection metric recovered the flood from the 15 September image (IoU ≤ 0.08), while the 18 September image reaches 0.55 with the simplest one. Floods recede within days, often hours, so revisit and acquisition latency set the ceiling on what can be mapped.
- **A validation score is only as good as its reference.** The same Emilia-Romagna detection scores 0.08–0.32 depending on which day's EMS product it is compared with. Scoring Jacobabad over the whole processing area, rather than only where EMS mapped, would almost halve its IoU (0.38 vs 0.69).
- **Align grids explicitly.** Rasters can overlay perfectly in a GIS yet be misaligned as arrays. Pre/post SNAP outputs here started 30–100 m apart, so differencing must be done on a common grid.
- **Report a reference-free result.** Calibrating against the validation product gives an upper bound. Otsu thresholds came within 0.00–0.10 IoU of the calibrated values.

---

## Project structure

```
SARFloodAnalysis/
├── emilia_romagna/ | wroclaw/ | jacobabad/     # one self-contained package per event
│   ├── config/pipeline_config.yaml   # scenes, masks, EMS references, figure settings
│   ├── src/pipeline/                 # download, process, composite, change, terrain, validate
│   ├── scripts/                      # check_scenes, run_processing, download_jrc, run_analysis, make_figures
│   ├── tests/unit/                   # pytest: alignment, change detection, compositing, validation
│   ├── data/external/                # EMS delineations, AOI and footprint layers
│   ├── data/validation/              # validation_summary.json
│   └── outputs/figures/              # fig01–fig05
├── scripts/sync_to_s3.py
├── Dockerfile, docker-compose.yml
└── .github/workflows/ci.yml
```

The pipeline code is identical across the three packages; all event-specific settings live in each `config/pipeline_config.yaml`.

### Running a case study

```bash
cd wroclaw/                          # or emilia_romagna/ or jacobabad/
python scripts/check_scenes.py       # confirm scene availability (no login needed)
python scripts/run_processing.py     # CDSE download + SNAP RTC (needs SNAP and CDSE_USER/CDSE_PASSWORD in config/.env)
python scripts/download_jrc.py       # JRC permanent-water tile
python scripts/run_analysis.py       # composites → slope mask → change detection → validation
python scripts/make_figures.py
```

### Docker, CI and outputs

- **Docker.** The analysis stage (change detection, validation, figures) is containerised. SNAP processing runs outside the container (≈ 2 GB Java install, 30–60 min per scene), and containers mount each case study's `data/` and `outputs/`.
  ```bash
  docker compose build
  docker compose run --rm wroclaw
  ```
- **CI.** GitHub Actions runs flake8, the unit tests for each case study, and a Docker build smoke test.
- **Outputs.** On `master`, figures are synced to AWS S3.

---

## Data sources

| Dataset | Source |
|---|---|
| Sentinel-1 IW GRD | [Copernicus Data Space Ecosystem](https://dataspace.copernicus.eu/) |
| Flood delineations, AOIs, image footprints | [Copernicus EMS Rapid Mapping](https://rapidmapping.emergency.copernicus.eu/) |
| SRTM 1-arc-second DEM | NASA/USGS via SNAP auxdata |
| JRC Global Surface Water v1.4 | [EC JRC](https://global-surface-water.appspot.com/) |

## References

- Twele, A. et al. (2016). Sentinel-1-based flood mapping: a fully automated processing chain. *Int. J. Remote Sens.* 37(13), 2990–3004.
- Chini, M. et al. (2017). A hierarchical split-based approach for parametric thresholding of SAR images: flood inundation as a test case. *IEEE TGRS* 55(12), 6975–6988.
- Otsu, N. (1979). A threshold selection method from gray-level histograms. *IEEE Trans. Syst. Man Cybern.* 9(1), 62–66.
- Pekel, J.-F. et al. (2016). High-resolution mapping of global surface water and its long-term changes. *Nature* 540, 418–422.
- Farr, T.G. et al. (2007). The Shuttle Radar Topography Mission. *Rev. Geophys.* 45, RG2004.
