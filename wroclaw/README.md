# SAR Flood Mapping — Wroclaw / Lower Silesia, Poland (Storm Boris, September 2024)

Sentinel-1 change-detection flood mapping of the Oder (Odra) flood after Storm Boris, validated against Copernicus EMS (EMSR756) delineations. Part of [SARFloodAnalysis](../README.md).

**Result:** IoU **0.55** (precision 0.79, recall 0.64, F1 0.71) against the EMS delineation from the same day as the Sentinel-1 pass. The same pipeline applied to an image taken three days earlier scores 0.04–0.08. In this case, acquisition timing is the dominant control.

---

## Event and data

Storm Boris brought extreme rainfall to the Sudetes on 12–15 September 2024. The flood wave then travelled down the Oder through Lower Silesia over the following days. EMS activated EMSR756 on 13 September; AOI06 covers the Oder valley around Wroclaw.

| Role | Acquisition (UTC) | Scene |
|---|---|---|
| Pre-event | 6 Sep 2024 16:35 | `S1A_IW_GRDH_1SDV_20240906T163539`, ascending, relative orbit 175 |
| Post-event | 18 Sep 2024 16:35 | `S1A_IW_GRDH_1SDV_20240918T163540`, ascending, relative orbit 175 |

EMSR756 AOI06 delineations used as references:

| Product | Source image | Offset from post-event S1 | Flooded area in product |
|---|---|---|---|
| **DEL (first delineation)** | Sentinel-2, 18 Sep 09:56 | **6.7 h earlier** | 15,880 ha |
| MONIT01 | Sentinel-2, 21 Sep 10:51 | 2.8 days later | 19,214 ha |
| Maximum flood extent | cumulative over DEL + MONIT01 | — | 20,161 ha |

<p align="center"><img src="outputs/figures/fig05_timeline.png" width="850"></p>

*Figure 5: Acquisition timeline, including the descending track-124 pair (3 / 15 Sep) that was evaluated and not used.*

**Image selection.** The nearest earlier post-event scene, 15 Sep 05:01 (descending track 124), was acquired before the flood reached this reach of the Oder and only partly covers the AOI. The ascending track-175 pair provides a single frame over the whole AOI on the same day as the EMS delineation image.

---

## Method

- **Pre-processing**: pyroSAR/SNAP gamma-naught RTC (SRTM 1″), 20 m, UTM 33N, dB.
- **Grid alignment**: the post-event scene is resampled onto the pre-event grid by map coordinates.
- **Change metric**: `directional_decrease` = √(min(ΔVV,0)² + min(ΔVH,0)²).
- **Masks**: JRC occurrence ≥ 75 %; slope > 5°.
- **Minimum mapping unit**: 0.5 ha.
- **Validation domain**: the EMS area of interest, minus areas EMS marked as not analysed.
- **Threshold**: IoU-maximising sweep against the DEL product (nearest in time). An Otsu threshold is reported as the reference-free figure.

| Detection mode | Threshold (dB) | IoU vs DEL 18 Sep |
|---|---|---|
| **directional_decrease** | 3.18 | **0.546** |
| vv_only | 2.15 | 0.538 |
| combined_magnitude | 9.35 | 0.302 |
| pol_ratio | 2.67 | 0.142 |

A combined-magnitude metric (any large change, including increases from flooded vegetation) performs much worse than the decrease-only metrics. In this event the open-water decrease is the usable flood signal.

---

## Backscatter and change

<p align="center"><img src="outputs/figures/fig01_backscatter_comparison.png" width="850"></p>

*Figure 1: VV γ⁰ on 6 and 18 Sep 2024; dashed outline = EMS area of interest.*

<p align="center"><img src="outputs/figures/fig02_change_map.png" width="700"></p>

*Figure 2: ΔVV (post − pre). Green outlines = DEL flood polygons.*

Most of the scene brightened by 1–5 dB between 6 and 18 September. This is the expected response of rain-wetted soils and harvested fields after several days of extreme rainfall: mean ΔVV outside the flood was +1.8 dB (σ 2.6 dB). Inside the DEL flood polygons VV fell by 4.9 dB on average (σ 5.6 dB), a separation of 6.7 dB.

---

## Detection vs reference

<p align="center"><img src="outputs/figures/fig03_flood_detection.png" width="760"></p>

*Figure 3: Classification vs the 18 Sep DEL product inside the EMS area of interest. Slate grey = detections outside it (other flooded rivers), not scored.*

<p align="center"><img src="outputs/figures/fig04_validation_metrics.png" width="850"></p>

*Figure 4: Threshold sweep (left) and metrics against each EMS product at the selected threshold (right).*

| Reference | IoU | Precision | Recall | F1 |
|---|---|---|---|---|
| **DEL, 18 Sep (calibration)** | **0.546** | **0.794** | **0.636** | **0.707** |
| MONIT01, 21 Sep | 0.525 | 0.837 | 0.585 | 0.689 |
| Maximum extent | 0.506 | 0.842 | 0.559 | 0.672 |
| DEL, Otsu threshold (6.65 dB, no reference) | 0.456 | 0.922 | 0.475 | 0.627 |

Detected area at the calibrated threshold is 12,730 ha, against 15,884 ha in the reference.

**Same pipeline, earlier image.** With the 3 / 15 Sep descending pair, scored identically against the same reference and domain, IoU is 0.043 (`directional_decrease`) and 0.083 (`combined_magnitude`).

**Remaining error.** Missed flood (orange) is concentrated in the wide floodplain upstream (south-east) of Wroclaw, around Jelcz-Laskowice and Oława. Vegetation and floodplain woodland there likely weaken the open-water response.

---

## Running

```bash
cd wroclaw/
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
| EMSR756 delineations | [Copernicus EMS Rapid Mapping](https://rapidmapping.emergency.copernicus.eu/EMSR756) |
| SRTM 1-arc-second DEM | NASA/USGS via SNAP auxdata |
| JRC Global Surface Water v1.4 | [EC JRC](https://global-surface-water.appspot.com/) |
