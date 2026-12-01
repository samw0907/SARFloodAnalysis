"""
scripts/make_figures.py
Generate the case-study figures from the analysis and validation outputs.
Event-specific titles, colour limits and timeline come from the `figures`
section of config/pipeline_config.yaml.

Run from the case-study root:  python scripts/make_figures.py
Outputs: outputs/figures/fig0[1-5]_*.png (200 DPI)
"""
import os
import sys
import json
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import matplotlib.dates as mdates
from matplotlib.colors import ListedColormap, TwoSlopeNorm
from matplotlib.ticker import FuncFormatter
import rasterio
from rasterio.windows import from_bounds
from rasterio.warp import transform_bounds
from rasterio.crs import CRS
import geopandas as gpd

from src.utils.config import load_config
from src.pipeline.validate import (
    load_reference, rasterise_reference, build_evaluation_mask, get_reference_specs,
)

DPI = 200
KM = FuncFormatter(lambda v, _: f"{v / 1000:.0f}")
DET_COLOURS = ["#f2f2f2", "#1f6fb4", "#d7301f", "#fdae61"]
DET_LABELS = ["Correct background", "True positive", "False positive", "False negative"]


# ───────────────────────────── helpers ─────────────────────────────

def read_window(path, bounds):
    """Read a raster clipped to bounds (left, bottom, right, top) in its CRS."""
    with rasterio.open(path) as src:
        window = from_bounds(*bounds, transform=src.transform).round_offsets().round_lengths()
        data = src.read(1, window=window, boundless=True, fill_value=np.nan).astype(np.float32)
        t = src.window_transform(window)
    data[data == 0] = np.nan  # SNAP nodata in linear/dB products
    return data, (t.c, t.c + data.shape[1] * t.a, t.f + data.shape[0] * t.e, t.f)


def style_axes(ax, utm_zone, ylabel=True):
    ax.xaxis.set_major_formatter(KM)
    ax.yaxis.set_major_formatter(KM)
    ax.tick_params(labelsize=7)
    ax.set_xlabel(f"Easting (km, UTM {utm_zone})", fontsize=8)
    if ylabel:
        ax.set_ylabel(f"Northing (km, UTM {utm_zone})", fontsize=8)


def add_scalebar(ax, length_km):
    """Scale bar in map units (metres), lower right."""
    x0, x1 = ax.get_xlim()
    y0, y1 = ax.get_ylim()
    length_m = length_km * 1000
    xs = x1 - 0.05 * (x1 - x0) - length_m
    ys = y0 + 0.05 * (y1 - y0)
    ax.plot([xs, xs + length_m], [ys, ys], color="k", lw=3, solid_capstyle="butt", zorder=5)
    ax.text(xs + length_m / 2, ys + 0.015 * (y1 - y0), f"{length_km} km",
            ha="center", va="bottom", fontsize=7, zorder=5,
            bbox=dict(facecolor="white", edgecolor="none", alpha=0.7, pad=1))


def outline(ax, geoms, **kw):
    gpd.GeoSeries(geoms).boundary.plot(ax=ax, **kw)


def save(fig, name, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, name)
    fig.savefig(path, dpi=DPI, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"  Saved: {path}")


def metrics_text(m):
    return (f"IoU = {m['iou']:.3f}\nPrecision = {m['precision']:.3f}\n"
            f"Recall = {m['recall']:.3f}\nF1 = {m['f1']:.3f}\n"
            f"Detected = {m['detected_area_ha']:,.0f} ha\n"
            f"Reference = {m['reference_area_ha']:,.0f} ha")


def parse_time(s):
    return datetime.fromisoformat(s) if "T" in s else datetime.fromisoformat(s + "T12:00")


# ───────────────────────────── main ─────────────────────────────

def main():
    config = load_config()
    fcfg = config.get("figures", {})
    title = fcfg.get("title", config["study_area"]["name"])
    clim = fcfg.get("change_clim", [-10, 10])
    sb_km = fcfg.get("scalebar_km", 10)
    out = os.path.join("outputs", "figures")

    epsg = config["processing"]["crs"]
    crs = CRS.from_epsg(epsg)
    utm_zone = f"{epsg % 100}{'N' if epsg // 100 == 326 else 'S'}"
    bbox = config["study_area"]["processing_bbox"]
    bounds = transform_bounds("EPSG:4326", crs, *bbox)

    with open("data/validation/validation_summary.json") as f:
        val = json.load(f)
    calib = val["calibration_reference"]
    m_calib = val["metrics"][calib]

    print("Loading rasters...")
    pre_vv, pre_ext = read_window("data/analysis/pre_composite_VV.tif", bounds)
    post_vv, post_ext = read_window("data/analysis/post_composite_VV.tif", bounds)
    chg_vv, chg_ext = read_window("data/analysis/change_vv.tif", bounds)
    with rasterio.open("data/analysis/flood_mask_calibrated.tif") as src:
        flood = src.read(1)
        fprof = src.profile.copy()
        fb = src.bounds
    flood_ext = (fb.left, fb.right, fb.bottom, fb.top)

    print("Loading references and validation domain...")
    refs = {s["name"]: s for s in get_reference_specs(config) if os.path.exists(s["path"])}
    ref_gdfs = {n: load_reference(s["path"], crs) for n, s in refs.items()}
    calib_gdf = ref_gdfs[calib]
    domain, domain_desc = build_evaluation_mask(config, fprof, ref_gdfs, crs)
    aoi_geoms = None
    if config["validation"].get("aoi") and os.path.exists(config["validation"]["aoi"]):
        aoi_geoms = gpd.read_file(config["validation"]["aoi"]).to_crs(crs).geometry
    elif config["validation"].get("aoi_from_reference_bounds"):
        from shapely.geometry import box
        aoi_geoms = gpd.GeoSeries([box(*calib_gdf.total_bounds)], crs=crs)

    pre_label = f"{config['scenes']['pre'][0]}"
    post_label = f"{config['scenes']['post'][0]}"

    # ── Figure 1: pre / post backscatter ─────────────────────────────
    print("Figure 1: backscatter comparison...")
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.8), sharex=True, sharey=True)
    vals = np.concatenate([pre_vv[np.isfinite(pre_vv)], post_vv[np.isfinite(post_vv)]])
    vmin, vmax = np.percentile(vals, 2), np.percentile(vals, 98)
    for ax, data, ext, lab in [(axes[0], pre_vv, pre_ext, f"Pre-event  {pre_label}"),
                               (axes[1], post_vv, post_ext, f"Post-event  {post_label}")]:
        im = ax.imshow(data, cmap="gray", vmin=vmin, vmax=vmax, extent=ext, interpolation="nearest")
        if aoi_geoms is not None:
            outline(ax, aoi_geoms, color="#ffd400", lw=1.0, ls="--")
        ax.set_xlim(bounds[0], bounds[2])
        ax.set_ylim(bounds[1], bounds[3])
        ax.set_title(lab, fontsize=10)
        style_axes(ax, utm_zone, ylabel=(ax is axes[0]))
    add_scalebar(axes[1], sb_km)
    fig.suptitle(f"Sentinel-1 VV backscatter (γ⁰, dB) — {title}", fontsize=12, fontweight="bold")
    cbar = fig.colorbar(im, ax=axes, shrink=0.85, pad=0.02)
    cbar.set_label("VV γ⁰ (dB)", fontsize=8)
    axes[1].legend(handles=[plt.Line2D([], [], color="#ffd400", ls="--", label="EMS mapped area")],
                   loc="upper right", fontsize=7, framealpha=0.85)
    save(fig, "fig01_backscatter_comparison.png", out)

    # ── Figure 2: change map ─────────────────────────────────────────
    print("Figure 2: change map...")
    fig, ax = plt.subplots(figsize=(9.5, 7.5))
    norm = TwoSlopeNorm(vmin=clim[0], vcenter=0.0, vmax=clim[1])  # white = no change
    im = ax.imshow(chg_vv, cmap="RdBu_r", norm=norm, extent=chg_ext, interpolation="nearest")
    dense = len(calib_gdf) > 2000
    outline(ax, calib_gdf.geometry, color="#00a65a", lw=0.2 if dense else 0.4,
            alpha=0.6 if dense else 1.0)
    if aoi_geoms is not None:
        outline(ax, aoi_geoms, color="k", lw=0.9, ls="--")
    ax.set_xlim(bounds[0], bounds[2])
    ax.set_ylim(bounds[1], bounds[3])
    style_axes(ax, utm_zone)
    add_scalebar(ax, sb_km)
    ax.set_title(f"VV backscatter change, post − pre (dB) — {title}", fontsize=11, fontweight="bold")
    cbar = fig.colorbar(im, ax=ax, shrink=0.85)
    cbar.set_label("ΔVV (dB)   ← decrease  |  increase →", fontsize=8)
    ax.legend(handles=[plt.Line2D([], [], color="#00a65a", label=refs[calib].get("label", calib)),
                       plt.Line2D([], [], color="k", ls="--", label="EMS mapped area")],
              loc="upper left", fontsize=7, framealpha=0.85)
    save(fig, "fig02_change_map.png", out)

    # ── Figure 3: detection vs calibration reference ─────────────────
    print("Figure 3: detection vs reference...")
    ref_r = rasterise_reference(calib_gdf, fprof)
    comp = np.zeros(flood.shape, dtype=np.uint8)
    comp[ref_r == 1] = 3
    comp[(flood == 1) & (ref_r == 0)] = 2
    comp[(flood == 1) & (ref_r == 1)] = 1
    comp_masked = np.ma.masked_where(~domain, comp) if domain is not None else comp
    fig, ax = plt.subplots(figsize=(10, 8))
    if domain is not None:
        outside = np.ma.masked_where(domain | (flood == 0), np.ones_like(flood))
        ax.imshow(np.ones_like(flood), cmap=ListedColormap(["#d9d9d9"]), extent=flood_ext,
                  interpolation="nearest")
        ax.imshow(outside, cmap=ListedColormap(["#8c96a8"]), extent=flood_ext, interpolation="nearest")
    ax.imshow(comp_masked, cmap=ListedColormap(DET_COLOURS), vmin=0, vmax=3, extent=flood_ext,
              interpolation="nearest")
    if aoi_geoms is not None:
        outline(ax, aoi_geoms, color="k", lw=0.9, ls="--")
        zb = aoi_geoms.total_bounds
        pad = 0.03 * max(zb[2] - zb[0], zb[3] - zb[1])
        ax.set_xlim(max(zb[0] - pad, flood_ext[0]), min(zb[2] + pad, flood_ext[1]))
        ax.set_ylim(max(zb[1] - pad, flood_ext[2]), min(zb[3] + pad, flood_ext[3]))
    style_axes(ax, utm_zone)
    add_scalebar(ax, sb_km)
    ax.set_title(f"Detected flood vs {refs[calib].get('label', calib)}\n{title}",
                 fontsize=11, fontweight="bold")
    ax.text(0.015, 0.985, metrics_text(m_calib) + "\n(scored inside EMS mapped area)",
            transform=ax.transAxes, va="top", fontsize=7.5,
            bbox=dict(boxstyle="round,pad=0.3", facecolor="white", alpha=0.9))
    handles = [mpatches.Patch(color=c, label=l) for c, l in zip(DET_COLOURS, DET_LABELS)]
    if domain is not None:
        handles += [mpatches.Patch(color="#8c96a8", label="Detected, outside EMS mapped area"),
                    mpatches.Patch(color="#d9d9d9", label="Not mapped by EMS (not scored)")]
    ax.legend(handles=handles, loc="lower left", fontsize=7, framealpha=0.9)
    save(fig, "fig03_flood_detection.png", out)

    # ── Figure 4: threshold sweep + metrics per reference ───────────
    print("Figure 4: calibration and metrics...")
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.5, 4.6))
    sweep = val["threshold_sweep"]
    th = [s["threshold"] for s in sweep]
    ax1.plot(th, [s["iou"] for s in sweep], "-o", color="#1f6fb4", ms=3.5, lw=1.6, label="IoU")
    ax1.plot(th, [s["precision"] for s in sweep], "--s", color="#2ca25f", ms=3, lw=1.1, label="Precision")
    ax1.plot(th, [s["recall"] for s in sweep], "--^", color="#d7301f", ms=3, lw=1.1, label="Recall")
    ax1.axvline(val["calibrated_threshold_db"], color="#6a3d9a", ls=":", lw=1.4,
                label=f"Calibrated = {val['calibrated_threshold_db']} dB")
    if "otsu_threshold_db" in val:
        mo = val["metrics_otsu"][calib]
        ax1.axvline(val["otsu_threshold_db"], color="#ff7f00", ls="-.", lw=1.4,
                    label=f"Otsu (no reference) = {val['otsu_threshold_db']} dB, IoU {mo['iou']:.2f}")
    ax1.set_xlabel(f"Threshold (dB), {val['detection_mode']}", fontsize=9)
    ax1.set_ylabel("Score", fontsize=9)
    ax1.set_ylim(0, 1)
    ax1.grid(alpha=0.3)
    ax1.legend(fontsize=7.5)
    ax1.set_title(f"Threshold sweep vs {calib} (EMS mapped area)", fontsize=10)

    names = list(val["metrics"].keys())
    keys = ["iou", "precision", "recall", "f1"]
    x = np.arange(len(keys))
    w = 0.8 / len(names)
    palette = ["#9ecae1", "#4292c6", "#08519c", "#6a51a3"]
    for i, n in enumerate(names):
        mv = [val["metrics"][n][k] for k in keys]
        bars = ax2.bar(x + (i - (len(names) - 1) / 2) * w, mv, w * 0.92,
                       color=palette[i % len(palette)],
                       label=val["references"][n]["label"] + ("  [calibration]" if n == calib else ""))
        for b, v in zip(bars, mv):
            ax2.text(b.get_x() + b.get_width() / 2, v + 0.01, f"{v:.2f}", ha="center", fontsize=6.5)
    ax2.set_xticks(x)
    ax2.set_xticklabels([k.upper() for k in keys], fontsize=8)
    ax2.set_ylim(0, 1)
    ax2.grid(axis="y", alpha=0.3)
    ax2.legend(fontsize=6.5, loc="upper left")
    ax2.set_title("Metrics at selected threshold, by EMS product", fontsize=10)
    fig.suptitle(f"Calibration and validation — {title}", fontsize=12, fontweight="bold")
    plt.tight_layout()
    save(fig, "fig04_validation_metrics.png", out)

    # ── Figure 5: acquisition timeline ───────────────────────────────
    tl = fcfg.get("timeline")
    if tl:
        print("Figure 5: timeline...")
        colours = {"sar": "#1f6fb4", "reference": "#00a65a", "event": "#d7301f"}
        rows = {"event": 2, "reference": 1, "sar": 0}
        fig, ax = plt.subplots(figsize=(11, 2.8))
        for i, (t, lab, kind) in enumerate(tl):
            d = parse_time(t)
            y = rows[kind]
            ax.plot(d, y, "o", color=colours[kind], ms=8, zorder=3)
            ax.annotate(lab, (d, y), xytext=(0, 9 if i % 2 == 0 else -14), textcoords="offset points",
                        ha="center", fontsize=7.5)
        ax.set_yticks([0, 1, 2])
        ax.set_yticklabels(["Sentinel-1", "EMS reference\nimage", "Event"], fontsize=8)
        ax.set_ylim(-0.7, 2.7)
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
        ax.grid(axis="x", alpha=0.3)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        ax.set_title(f"Acquisition timeline — {title}", fontsize=11, fontweight="bold")
        plt.tight_layout()
        save(fig, "fig05_timeline.png", out)

    print(f"\nFigures written to {os.path.abspath(out)}")
    print(f"Validation domain: {domain_desc}")


if __name__ == "__main__":
    main()
