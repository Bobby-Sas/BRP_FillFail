"""
03_extract_slopes.py
Extract median slope within each 30m analysis buffer, excluding road surface cells.

Road surface cells are masked to NaN in the slope raster before running zonal_stats,
so rasterstats.zonal_stats automatically excludes them from all statistics.

Inputs:  data/processed/slope_6m.tif
         data/processed/buffers_30m.gpkg
         data/processed/road_mask_6m.gpkg
Outputs: data/processed/site_slopes.csv
"""

import sys
import tempfile
from pathlib import Path
import numpy as np
import geopandas as gpd
import rasterio
from rasterio.features import rasterize
from rasterio.transform import from_bounds
import rasterstats

ROOT = Path(__file__).resolve().parent.parent

SLOPE_TIF   = ROOT / "data" / "processed" / "slope_6m.tif"
BUFFERS     = ROOT / "data" / "processed" / "buffers_30m.gpkg"
ROAD_MASK   = ROOT / "data" / "processed" / "road_mask_6m.gpkg"
SLOPES_CSV  = ROOT / "data" / "processed" / "site_slopes.csv"


def check_inputs():
    missing = [p for p in [SLOPE_TIF, BUFFERS, ROAD_MASK] if not p.exists()]
    if missing:
        sys.exit(
            "ERROR: Missing inputs:\n" + "\n".join(f"  {p}" for p in missing)
            + "\nRun 01_prep_dem.py and 02_prep_road.py first."
        )


def build_road_masked_slope(slope_tif_path, road_mask_gdf, tmp_path):
    """
    Write a copy of the slope raster with road-surface cells set to nodata,
    save to tmp_path. Returns the nodata value used.
    """
    with rasterio.open(slope_tif_path) as src:
        profile = src.profile.copy()
        slope_arr = src.read(1).astype(np.float32)
        transform = src.transform
        height, width = slope_arr.shape
        nodata = src.nodata if src.nodata is not None else -9999.0

    road_mask_reprojected = road_mask_gdf.to_crs(profile["crs"])
    road_geoms = [geom for geom in road_mask_reprojected.geometry if geom is not None]

    road_raster = rasterize(
        [(geom, 1) for geom in road_geoms],
        out_shape=(height, width),
        transform=transform,
        fill=0,
        dtype=np.uint8,
        all_touched=True,
    )

    n_masked = int((road_raster == 1).sum())
    print(f"  Road surface cells masked: {n_masked}")

    slope_masked = slope_arr.copy()
    slope_masked[road_raster == 1] = nodata

    profile.update(nodata=nodata, dtype="float32", compress="lzw")
    with rasterio.open(tmp_path, "w", **profile) as dst:
        dst.write(slope_masked[np.newaxis, :, :])

    return nodata


def extract_zonal_stats(buffers_gdf, masked_slope_path, nodata):
    print(f"  Running zonal_stats on {len(buffers_gdf)} buffers ...")
    stats = rasterstats.zonal_stats(
        vectors=buffers_gdf,
        raster=str(masked_slope_path),
        stats=["median", "mean", "std", "count"],
        all_touched=True,
        nodata=nodata,
    )
    return stats


def main():
    check_inputs()

    print("Loading buffers and road mask ...")
    buffers_gdf   = gpd.read_file(BUFFERS)
    road_mask_gdf = gpd.read_file(ROAD_MASK)
    print(f"  {len(buffers_gdf)} buffers loaded")

    with tempfile.NamedTemporaryFile(suffix=".tif", delete=False) as tf:
        tmp_path = Path(tf.name)

    try:
        print("Masking road surface cells in slope raster ...")
        nodata = build_road_masked_slope(SLOPE_TIF, road_mask_gdf, tmp_path)

        stats = extract_zonal_stats(buffers_gdf, tmp_path, nodata)
    finally:
        tmp_path.unlink(missing_ok=True)

    import pandas as pd
    results = []
    for i, (row, stat) in enumerate(zip(buffers_gdf.itertuples(), stats)):
        results.append({
            "site_id":          row.site_id,
            "median_slope_deg": stat.get("median"),
            "mean_slope_deg":   stat.get("mean"),
            "std_slope_deg":    stat.get("std"),
            "cell_count":       stat.get("count"),
        })

    df = pd.DataFrame(results)
    n_null = df["median_slope_deg"].isna().sum()
    if n_null:
        print(f"  WARNING: {n_null} sites have no valid slope cells — check buffer extent vs. DEM coverage.")

    SLOPES_CSV.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(SLOPES_CSV, index=False)
    print(f"  → {SLOPES_CSV}  ({len(df)} sites)")
    print(f"  Median slope range: {df['median_slope_deg'].min():.1f}° – {df['median_slope_deg'].max():.1f}°")
    print("Done.")


if __name__ == "__main__":
    main()
