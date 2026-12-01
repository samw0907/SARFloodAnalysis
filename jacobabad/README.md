# SAR Flood Mapping — Jacobabad District, Pakistan (2022 Monsoon Flood)

Sentinel-1 change-detection flood mapping of the 2022 Sindh monsoon flood, validated against the Copernicus EMS (EMSR629) delineation. Part of [SARFloodAnalysis](../README.md).

**Result:** IoU **0.69** (precision 0.76, recall 0.88, F1 0.82) inside the EMS-mapped area. With an Otsu threshold, which uses no reference, IoU is 0.59 (precision 0.88).

This is the best-conditioned of the three case studies:
- the pre-event baseline is dry;
- the floodwater is deep, open and persistent;
- the reference was produced on the same day as the post-event SAR scene.

---

## Event and data

Jacobabad district (annual rainfall < 150 mm) was inundated for weeks during the record monsoon of July–August 2022.

| Role | Acquisition (UTC) | Scene |
|---|---|---|
| Pre-event | 25 Jul 2022 01:25 | `S1A_IW_GRDH_1SDV_20220725T012549`, descending |
| Post-event | 30 Aug 2022 01:25 | `S1A_IW_GRDH_1SDV_20220830T012551`, descending |

**Reference:** EMSR629 AOI01 delineation (DEL_PRODUCT r1_v2, dated 30 Aug 2022), with 50,185 ha of mapped flood. The EMSR629 area-of-interest file is not available from the current EMS portal. The rectangle bounding the delineation, which is visible as a straight edge in the EMS mapping, is used as the validation domain.

<p align="center"><img src="outputs/figures/fig05_timeline.png" width="850"></p>

---

## Method

- **Pre-processing**: pyroSAR/SNAP gamma-naught RTC (SRTM 1″), 20 m, UTM 42N, dB.
- **Grid alignment**: the post-event scene is resampled onto the pre-event grid by map coordinates (the two SNAP outputs start ~34 m apart).
- **Change metric**: `directional_decrease` = √(min(ΔVV,0)² + min(ΔVH,0)²).
- **Masks**: JRC occurrence ≥ 75 % (235 ha); slope > 5° (51 ha, as the Sindh plain is almost flat).
- **Minimum mapping unit**: 0.5 ha.
- **Validation domain**: EMS-mapped rectangle (52 % of the processing bbox).
- **Threshold**: IoU-maximising sweep (0.1–15 dB), plus an Otsu threshold as the operational, reference-free figure.

| Detection mode | Threshold (dB) | IoU |
|---|---|---|
| **directional_decrease** | 5.75 | **0.688** |
| vv_only | 3.70 | 0.698 |
| combined_magnitude | 6.27 | 0.665 |
| pol_ratio | 0.10 | 0.287 |

`directional_decrease` is retained for consistency across case studies; `vv_only` is within 0.01.

---

## Backscatter and change

<p align="center"><img src="outputs/figures/fig01_backscatter_comparison.png" width="850"></p>

*Figure 1: VV γ⁰ on 25 Jul and 30 Aug 2022; dashed outline = EMS-mapped area.*

<p align="center"><img src="outputs/figures/fig02_change_map.png" width="700"></p>

*Figure 2: ΔVV (post − pre), asymmetric scale (−20 to +5 dB). Green outlines = EMSR629 flood polygons.*

Inside the EMS flood polygons VV fell by 9.5 dB on average (σ 5.1 dB). Outside them the mean change was −1.8 dB (σ 4.2 dB).

---

## Detection vs reference

<p align="center"><img src="outputs/figures/fig03_flood_detection.png" width="760"></p>

*Figure 3: Classification vs EMSR629 inside the mapped area. Slate grey = detections outside it, which are not scored.*

<p align="center"><img src="outputs/figures/fig04_validation_metrics.png" width="850"></p>

*Figure 4: Threshold sweep (left) and metrics at the selected threshold (right).*

| Threshold | IoU | Precision | Recall | F1 | Detected | Reference |
|---|---|---|---|---|---|---|
| Calibrated, 5.75 dB | **0.688** | 0.763 | 0.875 | 0.815 | 57,531 ha | 50,200 ha |
| Otsu, 11.16 dB (no reference) | 0.589 | 0.882 | 0.640 | 0.741 | 36,416 ha | 50,200 ha |

**Remaining error.**
- *False positives:* most are along the active Indus channel and its sand bars in the east of the scene. These are inundated in the SAR image, but EMS treats them as river rather than flood, and the JRC ≥ 75 % permanent-water mask does not cover a channel at exceptional stage.
- *False negatives:* these are scattered along flood-patch edges and narrow linear features (roads, embankments, canal margins), where 20 m pixels mix water and dry ground.
- *Outside the scored area:* widespread detections outside the EMS rectangle (slate grey) are consistent with the regional extent of the 2022 flood. They are not scored.

---

## Running

```bash
cd jacobabad/
python scripts/check_scenes.py
python scripts/run_processing.py   # CDSE download + SNAP RTC
python scripts/download_jrc.py
python scripts/run_analysis.py
python scripts/make_figures.py
```

Configuration: [`config/pipeline_config.yaml`](config/pipeline_config.yaml)

## Data sources

| Dataset | Source |
|---|---|
| Sentinel-1 IW GRD | [Copernicus Data Space Ecosystem](https://dataspace.copernicus.eu/) |
| EMSR629 delineation | [Copernicus EMS Rapid Mapping](https://emergency.copernicus.eu/mapping/list-of-components/EMSR629) |
| SRTM 1-arc-second DEM | NASA/USGS via SNAP auxdata |
| JRC Global Surface Water v1.4 | [EC JRC](https://global-surface-water.appspot.com/) |
