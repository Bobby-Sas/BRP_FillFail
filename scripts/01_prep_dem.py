"""
01_prep_dem.py
Resample 0.5m source LiDAR DEM to 6m working resolution,
then generate a slope raster in degrees.

Inputs:  data/raw/dem_brp_05m.tif
Outputs: data/processed/dem_brp_6m.tif
         data/processed/slope_6m.tif
"""

import sys
from pathlib import Path
import numpy as np
import rasterio
from rasterio.warp import reproject, Resampling
from rasterio.transform import from_bounds

ROOT = Path(__file__).resolve().parent.parent
DEM_05M = ROOT / "data" / "raw" / "dem_brp_05m.tif"
DEM_6M  = ROOT / "data" / "processed" / "dem_brp_6m.tif"
SLOPE   = ROOT / "data" / "processed" / "slope_6m.tif"

TARGET_RES = 6.0   # metres


def resample_dem():
    print(f"Reading {DEM_05M} ...")
    with rasterio.open(DEM_05M) as src:
        src_crs = src.crs
        src_transform = src.transform
        src_nodata = src.nodata if src.nodata is not None else -9999

        # Compute output dimensions for 6m target resolution
        bounds = src.bounds
        dst_width  = int(round((bounds.right - bounds.left) / TARGET_RES))
        dst_height = int(round((bounds.top - bounds.bottom) / TARGET_RES))
        dst_transform = from_bounds(
            bounds.left, bounds.bottom, bounds.right, bounds.top,
            dst_width, dst_height
        )

        dst_profile = src.profile.copy()
        dst_profile.update(
            width=dst_width,
            height=dst_height,
            transform=dst_transform,
            nodata=src_nodata,
            compress="lzw",
        )

        dst_array = np.empty((1, dst_height, dst_width), dtype=np.float32)

        reproject(
            source=rasterio.band(src, 1),
            destination=dst_array,
            src_transform=src_transform,
            src_crs=src_crs,
            dst_transform=dst_transform,
            dst_crs=src_crs,
            resampling=Resampling.bilinear,
            src_nodata=src_nodata,
            dst_nodata=src_nodata,
        )

    DEM_6M.parent.mkdir(parents=True, exist_ok=True)
    dst_profile["dtype"] = "float32"
    with rasterio.open(DEM_6M, "w", **dst_profile) as dst:
        dst.write(dst_array)
    print(f"  → {DEM_6M}  ({dst_width} x {dst_height} px)")
    return dst_array[0], dst_transform, src_crs, src_nodata


def slope_richdem(dem_array, nodata):
    import richdem as rd
    rda = rd.rdarray(dem_array, no_data=nodata)
    slope = rd.TerrainAttribute(rda, attrib="slope_degrees")
    return np.array(slope, dtype=np.float32)


def slope_numpy(dem_array, cell_size, nodata):
    """Fallback: compute slope in degrees from numpy gradient."""
    elev = dem_array.copy().astype(np.float64)
    elev[elev == nodata] = np.nan
    dy, dx = np.gradient(elev, cell_size, cell_size)
    rise_run = np.sqrt(dx**2 + dy**2)
    slope_deg = np.degrees(np.arctan(rise_run))
    slope_deg = np.where(np.isnan(slope_deg), nodata, slope_deg).astype(np.float32)
    return slope_deg


def generate_slope(dem_array, transform, crs, nodata):
    cell_size = transform.a   # pixel width in CRS units (metres for projected CRS)
    try:
        print("  Computing slope with richdem ...")
        slope_arr = slope_richdem(dem_array, nodata)
    except Exception as exc:
        print(f"  richdem unavailable ({exc}); falling back to numpy gradient.")
        slope_arr = slope_numpy(dem_array, cell_size, nodata)

    # nodata mask passthrough
    slope_arr[dem_array == nodata] = nodata

    with rasterio.open(DEM_6M) as ref:
        profile = ref.profile.copy()
    profile.update(dtype="float32", nodata=nodata, compress="lzw")

    with rasterio.open(SLOPE, "w", **profile) as dst:
        dst.write(slope_arr[np.newaxis, :, :])
    print(f"  → {SLOPE}")


def main():
    if not DEM_05M.exists():
        sys.exit(
            f"ERROR: {DEM_05M} not found.\n"
            "Download 0.5m LiDAR from USGS 3DEP or NC OneMap and place it at that path."
        )
    dem_arr, transform, crs, nodata = resample_dem()
    generate_slope(dem_arr, transform, crs, nodata)
    print("Done.")


if __name__ == "__main__":
    main()
