"""
02_prep_road.py
Prepare road centerline: remove bridges/tunnels, densify to 30m points,
generate 30m analysis buffers and 6m road-surface mask.

Inputs:  data/raw/brp_centerline.gpkg  (or .shp)
         data/processed/dem_brp_6m.tif  (to read target CRS)
Outputs: data/processed/road_points_30m.gpkg
         data/processed/buffers_30m.gpkg
         data/processed/road_mask_6m.gpkg
"""

import sys
from pathlib import Path
import numpy as np
import geopandas as gpd
import rasterio
from shapely.geometry import Point, MultiLineString, LineString
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parent.parent

CENTERLINE_CANDIDATES = [
    ROOT / "data" / "raw" / "brp_centerline.gpkg",
    ROOT / "data" / "raw" / "brp_centerline.shp",
]
DEM_6M          = ROOT / "data" / "processed" / "dem_brp_6m.tif"
ROAD_POINTS_OUT = ROOT / "data" / "processed" / "road_points_30m.gpkg"
BUFFERS_OUT     = ROOT / "data" / "processed" / "buffers_30m.gpkg"
ROAD_MASK_OUT   = ROOT / "data" / "processed" / "road_mask_6m.gpkg"

POINT_SPACING  = 30.0   # metres along road
BUFFER_RADIUS  = 30.0   # metres — fill embankment prism
ROAD_MASK_RADIUS = 6.0  # metres — paved road surface width

# BRP mileposts 310–370 ≈ 96 km; flag anything well outside that range
EXPECTED_KM_MIN = 50
EXPECTED_KM_MAX = 150

# OSM or shapefile attribute names that flag bridges/tunnels.
# Add field names as found in your specific centerline dataset.
BRIDGE_FIELDS  = ["bridge", "tunnel"]
BRIDGE_VALUES  = {"yes", "true", "1", "movable", "viaduct", "aqueduct", "covered"}


def find_centerline():
    for p in CENTERLINE_CANDIDATES:
        if p.exists():
            return p
    sys.exit(
        "ERROR: Road centerline not found. Expected one of:\n"
        + "\n".join(f"  {p}" for p in CENTERLINE_CANDIDATES)
        + "\nDownload from OSM or USDOT and place it at one of those paths."
    )


def get_dem_crs():
    if not DEM_6M.exists():
        sys.exit(f"ERROR: {DEM_6M} not found. Run 01_prep_dem.py first.")
    with rasterio.open(DEM_6M) as src:
        return src.crs


def remove_bridges_tunnels(gdf):
    """Drop rows flagged as bridges or tunnels."""
    mask = np.zeros(len(gdf), dtype=bool)
    for field in BRIDGE_FIELDS:
        if field in gdf.columns:
            vals = gdf[field].astype(str).str.strip().str.lower()
            mask |= vals.isin(BRIDGE_VALUES)
    n_removed = mask.sum()
    if n_removed:
        print(f"  Removed {n_removed} bridge/tunnel segment(s).")
    return gdf[~mask].copy()


def collect_linestring(gdf):
    """Merge all linestring geometries into a single LineString or MultiLineString."""
    geoms = list(gdf.geometry)
    merged = unary_union(geoms)
    return merged


def densify_to_points(line_geom, spacing):
    """Generate points at `spacing` metre intervals along line_geom."""
    points = []
    ids = []
    site_id = 0

    def sample_line(line):
        nonlocal site_id
        length = line.length
        d = 0.0
        while d <= length:
            pt = line.interpolate(d)
            points.append(pt)
            ids.append(site_id)
            site_id += 1
            d += spacing

    if isinstance(line_geom, LineString):
        sample_line(line_geom)
    elif isinstance(line_geom, MultiLineString):
        for part in line_geom.geoms:
            sample_line(part)
    else:
        for geom in line_geom.geoms:
            sample_line(geom)

    return ids, points


def main():
    centerline_path = find_centerline()
    print(f"Reading {centerline_path} ...")
    road = gpd.read_file(centerline_path)
    print(f"  {len(road)} feature(s), CRS: {road.crs}")

    dem_crs = get_dem_crs()
    if road.crs != dem_crs:
        print(f"  Reprojecting from {road.crs} to {dem_crs} ...")
        road = road.to_crs(dem_crs)

    road = remove_bridges_tunnels(road)

    line_geom = collect_linestring(road)
    total_len_km = line_geom.length / 1000
    print(f"  Total road length after exclusions: {total_len_km:.1f} km")
    if total_len_km > EXPECTED_KM_MAX:
        print(f"  WARNING: Road is {total_len_km:.1f} km — likely not clipped to the study area.")
        print(f"  Use brp_centerline_clipped.gpkg (mileposts 310–370) to avoid empty buffers.")
    elif total_len_km < EXPECTED_KM_MIN:
        print(f"  WARNING: Road is only {total_len_km:.1f} km — check that the centerline covers mileposts 310–370.")

    print(f"Densifying to points at {POINT_SPACING}m intervals ...")
    ids, pts = densify_to_points(line_geom, POINT_SPACING)
    print(f"  {len(pts)} road sites generated")

    pts_gdf = gpd.GeoDataFrame(
        {"site_id": ids, "geometry": pts},
        crs=dem_crs,
    )

    print(f"Generating {BUFFER_RADIUS}m analysis buffers ...")
    buffers_gdf = pts_gdf.copy()
    buffers_gdf["geometry"] = pts_gdf.buffer(BUFFER_RADIUS)

    print(f"Generating {ROAD_MASK_RADIUS}m road surface mask ...")
    road_mask_poly = line_geom.buffer(ROAD_MASK_RADIUS)
    road_mask_gdf = gpd.GeoDataFrame(
        {"geometry": [road_mask_poly]},
        crs=dem_crs,
    )

    ROOT_PROC = ROOT / "data" / "processed"
    ROOT_PROC.mkdir(parents=True, exist_ok=True)

    pts_gdf.to_file(ROAD_POINTS_OUT, driver="GPKG")
    print(f"  → {ROAD_POINTS_OUT}")
    buffers_gdf.to_file(BUFFERS_OUT, driver="GPKG")
    print(f"  → {BUFFERS_OUT}")
    road_mask_gdf.to_file(ROAD_MASK_OUT, driver="GPKG")
    print(f"  → {ROAD_MASK_OUT}")
    print("Done.")


if __name__ == "__main__":
    main()
