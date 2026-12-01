# src/pipeline/validate.py
import os
import re
import json
import numpy as np
from rasterio.features import rasterize
import geopandas as gpd
from shapely.geometry import box
from src.utils.config import load_config
from src.pipeline.change import (
    apply_flood_mask, remove_small_patches, load_aligned_composites,
    clip_to_bbox, load_jrc_water_mask, compute_log_ratio,
    vectorise_mask, write_mask,
)

# EMS "notation" values that are not standing flood water
NON_WATER_NOTATIONS = {"Flood trace"}


def load_reference(path, target_crs):
    """
    Load an EMS flood delineation (observedEventA / maximumFloodExtentA).
    Keeps flood polygons only and drops 'Flood trace' features (debris and
    sediment lines left by receded water, not inundation). Some EMS products
    carry geometry only, with no attributes.
    """
    gdf = gpd.read_file(path)
    if "event_type" in gdf.columns:
        gdf = gdf[gdf["event_type"].astype(str).str.contains("Flood", na=False)]
    if "notation" in gdf.columns:
        gdf = gdf[~gdf["notation"].isin(NON_WATER_NOTATIONS)]
    return gdf.to_crs(target_crs).copy()


def rasterise_geoms(geoms, target_profile):
    """Burn geometries into a uint8 raster on the target grid (1 = inside)."""
    geoms = [g for g in geoms if g is not None and not g.is_empty]
    if not geoms:
        return np.zeros((target_profile["height"], target_profile["width"]), dtype=np.uint8)
    return rasterize(
        [(g, 1) for g in geoms],
        out_shape=(target_profile["height"], target_profile["width"]),
        transform=target_profile["transform"],
        fill=0,
        dtype=np.uint8,
    )


def rasterise_reference(ref_gdf, target_profile):
    """Binary raster of reference flood polygons: 1 = reference flood."""
    if len(ref_gdf) == 0:
        print("  WARNING: No reference flood polygons found")
    return rasterise_geoms(ref_gdf.geometry, target_profile)


def build_evaluation_mask(config, target_profile, ref_gdfs, target_crs):
    """
    Boolean mask of pixels where the reference is meaningful.

    A pixel outside the area that Copernicus EMS actually mapped cannot be a
    true or false positive: EMS simply did not look there. Scoring the whole
    processing bbox therefore counts genuine detections outside the mapped
    area as false positives.

    Priority:
      1. validation.aoi             — official EMS areaOfInterestA polygon
      2. validation.aoi_from_reference_bounds — bounding rectangle of the
         reference polygons (used where the AOI file is unavailable)
      3. otherwise the full processing bbox (legacy behaviour)
    Polygons in validation.footprint whose obj_type starts with
    'Not Analysed' (no data / cloud) are removed from the mask.
    Returns (mask or None, description).
    """
    vcfg = config.get("validation", {})
    aoi_path = vcfg.get("aoi")
    if aoi_path and os.path.exists(aoi_path):
        aoi = gpd.read_file(aoi_path).to_crs(target_crs)
        mask = rasterise_geoms(aoi.geometry, target_profile).astype(bool)
        desc = f"EMS area of interest ({os.path.basename(aoi_path)})"
    elif vcfg.get("aoi_from_reference_bounds"):
        minx = min(g.total_bounds[0] for g in ref_gdfs.values())
        miny = min(g.total_bounds[1] for g in ref_gdfs.values())
        maxx = max(g.total_bounds[2] for g in ref_gdfs.values())
        maxy = max(g.total_bounds[3] for g in ref_gdfs.values())
        mask = rasterise_geoms([box(minx, miny, maxx, maxy)], target_profile).astype(bool)
        desc = "bounding rectangle of the reference delineation (EMS AOI file unavailable)"
    else:
        return None, "full processing bbox"

    fp_path = vcfg.get("footprint")
    if fp_path and os.path.exists(fp_path):
        fp = gpd.read_file(fp_path).to_crs(target_crs)
        if "obj_type" in fp.columns:
            na = fp[fp["obj_type"].astype(str).str.startswith("Not Analysed")]
            if len(na):
                mask &= ~rasterise_geoms(na.geometry, target_profile).astype(bool)
                desc += " minus 'Not Analysed' areas"
    return mask, desc


def compute_metrics(pred, ref, eval_mask=None, pixel_area_ha=0.04):
    """
    Pixel-level agreement between predicted and reference binary flood masks.

    If eval_mask is given, only pixels where it is True are scored.
    Returns IoU (primary metric), precision, recall, F1, the TP/FP/FN/TN
    counts and detected / reference areas in hectares.
    """
    if eval_mask is not None:
        pred = pred[eval_mask]
        ref = ref[eval_mask]
    tp = int(np.sum((pred == 1) & (ref == 1)))
    fp = int(np.sum((pred == 1) & (ref == 0)))
    fn = int(np.sum((pred == 0) & (ref == 1)))
    tn = int(np.sum((pred == 0) & (ref == 0)))

    iou = tp / (tp + fp + fn) if (tp + fp + fn) > 0 else 0.0
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2 * precision * recall / (precision + recall)
          if (precision + recall) > 0 else 0.0)

    return {
        "iou": round(iou, 3),
        "precision": round(precision, 3),
        "recall": round(recall, 3),
        "f1": round(f1, 3),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "detected_area_ha": round((tp + fp) * pixel_area_ha, 1),
        "reference_area_ha": round((tp + fn) * pixel_area_ha, 1),
    }


def calibrate_threshold(
    change_vv, change_vh, ref_raster, permanent_water,
    min_pixels, threshold_range=(0.1, 15.0), steps=30,
    steep_mask=None, mode="directional_decrease",
    eval_mask=None, pixel_area_ha=0.04,
):
    """
    Sweep thresholds and pick the IoU-maximising value against a reference.

    Note: this tunes the threshold on the same reference it is scored
    against, so the resulting metrics are a best case (upper bound), not an
    independent accuracy estimate.

    Returns (optimal_threshold, best_metrics, sweep_results, best_mask).
    """
    thresholds = np.linspace(threshold_range[0], threshold_range[1], steps)

    sweep_results = []
    for t in thresholds:
        mask = apply_flood_mask(change_vv, change_vh, t,
                                permanent_water, steep_mask, mode)
        mask = remove_small_patches(mask, min_pixels)
        metrics = compute_metrics(mask, ref_raster, eval_mask, pixel_area_ha)
        sweep_results.append({
            "threshold": round(float(t), 3),
            "iou": metrics["iou"],
            "precision": metrics["precision"],
            "recall": metrics["recall"],
            "detected_area_ha": metrics["detected_area_ha"],
        })

    best = max(sweep_results, key=lambda x: x["iou"])
    optimal_threshold = best["threshold"]

    best_mask = apply_flood_mask(change_vv, change_vh, optimal_threshold,
                                 permanent_water, steep_mask, mode)
    best_mask = remove_small_patches(best_mask, min_pixels)
    best_metrics = compute_metrics(best_mask, ref_raster, eval_mask, pixel_area_ha)

    return optimal_threshold, best_metrics, sweep_results, best_mask


def otsu_threshold(values, bins=512, max_value=30.0):
    """
    Otsu's threshold on a 1-D sample: the value maximising between-class
    variance. Uses no reference data, so it reflects what an analyst could
    set operationally before any validation product exists.
    """
    values = values[np.isfinite(values) & (values < max_value)]
    hist, edges = np.histogram(values, bins=bins)
    centres = (edges[:-1] + edges[1:]) / 2
    w = np.cumsum(hist)
    mu = np.cumsum(hist * centres)
    between = (mu[-1] * w / w[-1] - mu) ** 2 / (w * (w[-1] - w) + 1e-12)
    return float(centres[np.nanargmax(between)])


def detection_metric(change_vv, change_vh, mode):
    """The per-pixel change metric that apply_flood_mask thresholds."""
    if mode == "directional_decrease":
        return np.sqrt(np.minimum(change_vv, 0) ** 2 + np.minimum(change_vh, 0) ** 2)
    if mode == "pol_ratio":
        return change_vh - change_vv
    if mode == "vv_only":
        return np.maximum(-change_vv, 0)
    return np.sqrt(change_vv ** 2 + change_vh ** 2)


def update_config_threshold(threshold, config_path="config/pipeline_config.yaml"):
    """
    Write the calibrated threshold back to the pipeline config, changing only
    the threshold_db line so comments and formatting are preserved.
    """
    with open(config_path, "r", encoding="utf-8") as f:
        text = f.read()
    new_text, n = re.subn(
        r"(^\s*threshold_db:\s*)[-0-9.eE]+",
        lambda m: f"{m.group(1)}{round(float(threshold), 3)}",
        text, count=1, flags=re.MULTILINE,
    )
    if n == 0:
        print("  WARNING: threshold_db not found in config — not updated")
        return
    with open(config_path, "w", encoding="utf-8") as f:
        f.write(new_text)
    print(f"  Calibrated threshold written to config: {threshold} dB")


def get_reference_specs(config):
    """
    Return the list of reference products as dicts {name, path, label, image_time}.
    Supports validation.references (list) and the legacy emsr_peak /
    emsr_recession / emsr_maximum keys.
    """
    vcfg = config["validation"]
    if "references" in vcfg:
        return [dict(r) for r in vcfg["references"]]
    legacy = [("peak", "emsr_peak"), ("recession", "emsr_recession"), ("maximum", "emsr_maximum")]
    return [{"name": n, "path": vcfg[k], "label": n} for n, k in legacy if vcfg.get(k)]


def run_validation(config=None):
    """
    Validate the detected flood extent against Copernicus EMS delineations.

    - Calibrates the detection threshold against the configured calibration
      reference (the product whose source image is closest in time to the
      post-event SAR acquisition), scoring only inside the EMS-mapped area.
    - Reports metrics for every reference both inside the mapped area and
      over the full processing bbox (the latter for comparison with earlier
      versions).
    - Writes the calibrated threshold back to config and a summary JSON.
    """
    if config is None:
        config = load_config()

    analysis_dir = os.path.join("data", "analysis")
    validation_dir = os.path.join("data", "validation")
    os.makedirs(validation_dir, exist_ok=True)

    target_crs = f"EPSG:{config['processing']['crs']}"
    jrc_path = config["paths"]["jrc_water"]
    jrc_threshold = config["permanent_water"]["jrc_occurrence_threshold"]
    pixel_area_ha = (config["processing"]["spacing"] ** 2) / 10000
    min_pixels = int(0.5 / pixel_area_ha)
    mode = config["change_detection"].get("mode", "directional_decrease")

    print("Loading composites (post-event resampled onto pre-event grid)...")
    pre_vv, post_vv, pre_vh, post_vh, profile = load_aligned_composites(analysis_dir)
    change_vv = compute_log_ratio(pre_vv, post_vv)
    change_vh = compute_log_ratio(pre_vh, post_vh)
    del pre_vv, post_vv, pre_vh, post_vh

    processing_bbox = config["study_area"].get(
        "processing_bbox", config["study_area"]["combined_bbox"]
    )
    change_vv_clipped, clipped_profile = clip_to_bbox(change_vv, profile, processing_bbox)
    change_vh_clipped, _ = clip_to_bbox(change_vh, profile, processing_bbox)
    del change_vv, change_vh

    permanent_water = load_jrc_water_mask(jrc_path, clipped_profile, jrc_threshold)

    steep_mask = None
    slope_path = config.get("terrain", {}).get("slope_mask")
    if slope_path and os.path.exists(slope_path):
        from src.pipeline.terrain import load_slope_mask
        print("  Loading terrain slope mask...")
        steep_mask = load_slope_mask(
            config, clipped_profile["transform"],
            (clipped_profile["height"], clipped_profile["width"])
        )

    print("\nLoading EMS reference products...")
    specs = get_reference_specs(config)
    ref_gdfs, ref_rasters, ref_meta = {}, {}, {}
    for spec in specs:
        name, path = spec["name"], spec["path"]
        if not os.path.exists(path):
            print(f"  WARNING: {name} reference not found: {path} — skipping")
            continue
        gdf = load_reference(path, target_crs)
        ref_gdfs[name] = gdf
        ref_rasters[name] = rasterise_reference(gdf, clipped_profile)
        ref_meta[name] = {
            "label": spec.get("label", name),
            "image_time": spec.get("image_time"),
            "polygon_area_ha": round(float(gdf.geometry.area.sum()) / 10000, 1),
        }
        print(f"  {name}: {len(gdf)} polygons, {ref_meta[name]['polygon_area_ha']:.0f} ha"
              f"  ({ref_meta[name]['label']})")
    if not ref_rasters:
        raise RuntimeError("No EMS reference products could be loaded — check config validation paths")

    eval_mask, eval_desc = build_evaluation_mask(config, clipped_profile, ref_gdfs, target_crs)
    if eval_mask is not None:
        print(f"\nValidation domain: {eval_desc} "
              f"({eval_mask.mean():.1%} of processing bbox)")

    calib_target = config["validation"].get("calibration_reference") \
        or config["change_detection"].get("calibration_reference")
    if calib_target not in ref_rasters:
        calib_target = next(iter(ref_rasters))
    print(f"\nCalibrating {mode} threshold against '{calib_target}' "
          f"(0.1–15.0 dB, 30 steps)...")

    optimal_threshold, best_metrics, sweep_results, best_mask = calibrate_threshold(
        change_vv_clipped, change_vh_clipped,
        ref_rasters[calib_target], permanent_water, min_pixels,
        threshold_range=(0.1, 15.0), steps=30,
        steep_mask=steep_mask, mode=mode,
        eval_mask=eval_mask, pixel_area_ha=pixel_area_ha,
    )
    print(f"Optimal threshold: {optimal_threshold} dB  "
          f"IoU={best_metrics['iou']}  P={best_metrics['precision']}  R={best_metrics['recall']}")

    write_mask(best_mask, clipped_profile,
               os.path.join(analysis_dir, "flood_mask_calibrated.tif"))
    flood_gdf = vectorise_mask(best_mask, clipped_profile)
    vectors_dir = os.path.join("data", "vectors")
    os.makedirs(vectors_dir, exist_ok=True)
    flood_gdf.to_file(os.path.join(vectors_dir, "flood_extent_calibrated.geojson"), driver="GeoJSON")

    print("\nMetrics at calibrated threshold:")
    metrics_aoi, metrics_bbox = {}, {}
    for name, ref_raster in ref_rasters.items():
        m_bbox = compute_metrics(best_mask, ref_raster, None, pixel_area_ha)
        m_aoi = (compute_metrics(best_mask, ref_raster, eval_mask, pixel_area_ha)
                 if eval_mask is not None else dict(m_bbox))
        for m in (m_aoi, m_bbox):
            m.update(reference_name=name, threshold_db=optimal_threshold, **ref_meta[name])
        metrics_aoi[name], metrics_bbox[name] = m_aoi, m_bbox
        print(f"  {name:14s} mapped area: IoU={m_aoi['iou']:.3f} P={m_aoi['precision']:.3f} "
              f"R={m_aoi['recall']:.3f}  |  full bbox: IoU={m_bbox['iou']:.3f}")

    if optimal_threshold != config["change_detection"]["threshold_db"]:
        update_config_threshold(optimal_threshold)

    # Pixels that are classifiable and inside the validation domain
    valid = np.isfinite(change_vv_clipped)
    if permanent_water is not None:
        valid &= permanent_water == 0
    if steep_mask is not None:
        valid &= ~steep_mask
    if eval_mask is not None:
        valid &= eval_mask

    # Operational threshold: Otsu on the detection metric, no reference used
    metric = detection_metric(change_vv_clipped, change_vh_clipped, mode)
    otsu_t = round(otsu_threshold(metric[valid]), 3)
    del metric
    otsu_mask = remove_small_patches(
        apply_flood_mask(change_vv_clipped, change_vh_clipped, otsu_t,
                         permanent_water, steep_mask, mode), min_pixels)
    metrics_otsu = {}
    for name, ref_raster in ref_rasters.items():
        m = compute_metrics(otsu_mask, ref_raster, eval_mask, pixel_area_ha)
        m.update(reference_name=name, threshold_db=otsu_t, **ref_meta[name])
        metrics_otsu[name] = m
    del otsu_mask
    mo = metrics_otsu[calib_target]
    print(f"\nOperational (Otsu, no reference) threshold: {otsu_t} dB  "
          f"IoU={mo['iou']:.3f}  P={mo['precision']:.3f}  R={mo['recall']:.3f}")

    # Signal separation inside vs outside the calibration reference
    ref_c = ref_rasters[calib_target] == 1
    inside, outside = change_vv_clipped[valid & ref_c], change_vv_clipped[valid & ~ref_c]
    separation = {
        "mean_dvv_inside_db": round(float(inside.mean()), 2),
        "std_dvv_inside_db": round(float(inside.std()), 2),
        "mean_dvv_outside_db": round(float(outside.mean()), 2),
        "std_dvv_outside_db": round(float(outside.std()), 2),
    }

    summary = {
        "calibrated_threshold_db": optimal_threshold,
        "calibration_reference": calib_target,
        "detection_mode": mode,
        "scenes": {"pre": config["scenes"]["pre"], "post": config["scenes"]["post"],
                   "orbit_direction": config["scenes"].get("orbit_direction")},
        "validation_domain": eval_desc,
        "validation_domain_fraction_of_bbox": (round(float(eval_mask.mean()), 4)
                                               if eval_mask is not None else 1.0),
        "references": ref_meta,
        "metrics": metrics_aoi,
        "metrics_full_bbox": metrics_bbox,
        "otsu_threshold_db": otsu_t,
        "metrics_otsu": metrics_otsu,
        "threshold_sweep": sweep_results,
        "signal_separation": separation,
        "permanent_water_ha": round(int(permanent_water.sum()) * pixel_area_ha, 1)
        if permanent_water is not None else 0,
        "terrain_excluded_ha": round(int(steep_mask.sum()) * pixel_area_ha, 1)
        if steep_mask is not None else 0,
    }

    summary_path = os.path.join(validation_dir, "validation_summary.json")
    with open(summary_path, "w") as f:
        json.dump(summary, f, indent=2)
    print(f"\nValidation summary written: {summary_path}")

    return summary, flood_gdf


if __name__ == "__main__":
    summary, _ = run_validation()
    print(f"\nCalibrated threshold: {summary['calibrated_threshold_db']} dB")
