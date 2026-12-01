# SAR Flood Mapping — Emilia-Romagna, Italy (May 2023)

Sentinel-1 change-detection flood mapping of the May 2023 Romagna floods, validated against three Copernicus EMS (EMSR664) delineations acquired on different days. Part of [SARFloodAnalysis](../README.md).

**Result:** IoU **0.32** (precision 0.70, recall 0.37) against the EMS product acquired ~12 hours before the Sentinel-1 pass. Agreement falls to 0.14 and 0.08 against products 4–5 days older, so the choice of reference dominates the score.

---

## Event and data

Two flood waves hit the region in May 2023: 2–3 May and 16–17 May (the larger, which triggered EMSR664). Sentinel-1B was out of service, so only Sentinel-1A on its 12-day repeat was available.

| Role | Acquisition (UTC) | Scene |
|---|---|---|
| Pre-event | 10 May 2023 05:19 | `S1A_IW_GRDH_1SDV_20230510T051945`, descending, relative orbit 44 |
| Post-event | 22 May 2023 05:19 | `S1A_IW_GRDH_1SDV_20230522T051946`, descending, relative orbit 44 |

EMSR664 AOI01 (Forlì) delineations used as references:

| Product | Source image | Time before the post-event S1 scene | Flooded area in product |
|---|---|---|---|
| DEL (first delineation) | COSMO-SkyMed, 17 May 16:56 | 4.5 days | 8,798 ha |
| MONIT01 | RADARSAT-2, 18 May 16:55 | 3.5 days | 11,212 ha |
| **MONIT03** | COSMO-SkyMed, 21 May 16:50 | **12.5 hours** | 4,477 ha |

<p align="center"><img src="outputs/figures/fig05_timeline.png" width="850"></p>

*Figure 5: Sentinel-1 acquisitions relative to the event and to the EMS source images.*

The floodwater receded quickly between 17 and 22 May: the mapped area halves between MONIT01 and MONIT03. A 22 May SAR scene can only be expected to agree with a delineation from about the same time.

---

## Method

- **Pre-processing**: pyroSAR/SNAP gamma-naught radiometric terrain correction (SRTM 1″), 20 m, UTM 32N, dB.
- **Grid alignment**: the post-event scene is resampled onto the pre-event grid by map coordinates before differencing (the two SNAP outputs start ~99 m apart).
- **Change metric**: `directional_decrease` = √(min(ΔVV,0)² + min(ΔVH,0)²), which responds only to backscatter decreases (specular open water).
- **Masks**: JRC Global Surface Water occurrence ≥ 75 % (permanent water); SRTM slope > 5° (Apennine foothills).
- **Minimum mapping unit**: 0.5 ha (sieve, 4-connectivity).
- **Validation domain**: the EMS area of interest minus areas the MONIT03 image did not cover. Pixels EMS never mapped are not scored.
- **Threshold**: swept 0.1–15 dB against MONIT03 (the product nearest in time). An Otsu threshold, which uses no reference, is reported alongside as the operational figure.

| Detection mode | Threshold (dB) | IoU vs MONIT03 |
|---|---|---|
| **directional_decrease** | 7.29 | **0.323** |
| combined_magnitude | 7.81 | 0.305 |
| vv_only | 5.24 | 0.297 |
| pol_ratio | 3.18 | 0.030 |

---

## Backscatter and change

<p align="center"><img src="outputs/figures/fig01_backscatter_comparison.png" width="850"></p>

*Figure 1: VV γ⁰ before and after the flood; dashed outline = EMS area of interest.*

<p align="center"><img src="outputs/figures/fig02_change_map.png" width="700"></p>

*Figure 2: ΔVV (post − pre). Green outlines = MONIT03 flood polygons.*

Inside the MONIT03 flood polygons VV fell by 7.8 dB on average (σ 5.8 dB). Outside them the mean change was −0.5 dB (σ 2.6 dB), so the flood signal separates cleanly from the background.

---

## Detection vs reference

<p align="center"><img src="outputs/figures/fig03_flood_detection.png" width="760"></p>

*Figure 3: Classification vs MONIT03 inside the EMS-mapped area. Detections outside it are shown in slate grey and are not scored.*

<p align="center"><img src="outputs/figures/fig04_validation_metrics.png" width="850"></p>

*Figure 4: Threshold sweep (left) and metrics against each EMS product at the selected threshold (right).*

| Reference | IoU | Precision | Recall | F1 |
|---|---|---|---|---|
| DEL, 17 May | 0.083 | 0.203 | 0.123 | 0.153 |
| MONIT01, 18 May | 0.140 | 0.392 | 0.179 | 0.246 |
| **MONIT03, 21 May** | **0.323** | **0.702** | **0.374** | **0.488** |
| MONIT03, Otsu threshold (6.77 dB, no reference) | 0.322 | 0.650 | 0.389 | 0.487 |

All products are scored inside the MONIT03 mapped area. The Otsu threshold reaches the same IoU as the calibrated one, so the result is not an artefact of tuning against the reference.

**Remaining error.** Precision is good (0.70), but recall is limited (0.37). Missed flood (orange in Figure 3) sits inside and around the larger flooded patches. Likely causes are shallow water through crops or settlements, where the backscatter decrease is weak or offset by double-bounce, and a further 12.5 hours of recession between the EMS image and the Sentinel-1 pass.

---

## Running

```bash
cd emilia_romagna/
python scripts/check_scenes.py     # confirm scene availability (no login needed)
python scripts/run_processing.py   # CDSE download + SNAP RTC (CDSE_USER / CDSE_PASSWORD in config/.env)
python scripts/download_jrc.py     # JRC permanent-water tile
python scripts/run_analysis.py     # composites → slope mask → change detection → validation
python scripts/make_figures.py
```

Configuration: [`config/pipeline_config.yaml`](config/pipeline_config.yaml)

## Data sources

| Dataset | Source |
|---|---|
| Sentinel-1 IW GRD | [Copernicus Data Space Ecosystem](https://dataspace.copernicus.eu/) |
| EMSR664 delineations | [Copernicus EMS Rapid Mapping](https://rapidmapping.emergency.copernicus.eu/EMSR664) |
| SRTM 1-arc-second DEM | NASA/USGS via SNAP auxdata |
| JRC Global Surface Water v1.4 | [EC JRC](https://global-surface-water.appspot.com/) |
