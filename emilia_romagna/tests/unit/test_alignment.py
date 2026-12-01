import os
import tempfile
import numpy as np
import rasterio
from rasterio.transform import from_origin
from src.pipeline.change import load_aligned_composites, compute_log_ratio

CRS = "EPSG:32632"


def _ground_truth(x, y):
    """A smooth synthetic backscatter field (dB) defined in map coordinates."""
    return -12.0 + 3.0 * np.sin(x / 250.0) + 2.0 * np.cos(y / 180.0)


def _write_scene(path, x0, y0, width=60, height=50, res=20.0):
    xs = x0 + res * (np.arange(width) + 0.5)
    ys = y0 - res * (np.arange(height) + 0.5)
    data = _ground_truth(xs[None, :], ys[:, None]).astype(np.float32)
    profile = dict(driver="GTiff", width=width, height=height, count=1, dtype="float32",
                   crs=CRS, transform=from_origin(x0, y0, res, res), nodata=np.nan)
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(data, 1)


def test_offset_grids_give_zero_change_after_alignment():
    """Same ground, grids offset by 5 px / 2 px: change must be ~0 once aligned."""
    with tempfile.TemporaryDirectory() as d:
        for pol in ("VV", "VH"):
            _write_scene(os.path.join(d, f"pre_composite_{pol}.tif"), 600000.0, 5000000.0)
            _write_scene(os.path.join(d, f"post_composite_{pol}.tif"), 599900.0, 5000040.0,
                         width=70, height=56)
        pre_vv, post_vv, _, _, profile = load_aligned_composites(d)
        assert post_vv.shape == pre_vv.shape
        change = compute_log_ratio(pre_vv, post_vv)
        interior = change[5:-5, 5:-5]
        assert np.nanmax(np.abs(interior)) < 0.05


def test_index_based_differencing_would_be_wrong():
    """Differencing by array index on offset grids produces spurious change."""
    with tempfile.TemporaryDirectory() as d:
        _write_scene(os.path.join(d, "a.tif"), 600000.0, 5000000.0)
        _write_scene(os.path.join(d, "b.tif"), 599900.0, 5000040.0)
        with rasterio.open(os.path.join(d, "a.tif")) as a, rasterio.open(os.path.join(d, "b.tif")) as b:
            naive = b.read(1) - a.read(1)
        assert np.nanmax(np.abs(naive)) > 0.5
