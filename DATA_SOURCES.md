# Data Sources

## Digital Elevation Model (DEM)

**Source:** USGS National Map 3D Elevation Program (3DEP)  
**URL:** https://apps.nationalmap.gov/downloader/  
**Product:** 1-meter resolution LiDAR-derived DEM (GeoTIFF)  
**Coverage:** Blue Ridge Parkway corridor, North Carolina  
**Notes:** Download 1m DEM tiles covering the study area and merge into a single GeoTIFF. Place the merged file at `data/raw/dem_brp_05m.tif`. The pipeline resamples to 6m working resolution.

---

## Road Centerline

**Source:** National Park Service / Data.gov  
**URL:** https://catalog.data.gov/dataset/blue-ridge-parkway-small-scale-base-gis-data  
**Product:** Blue Ridge Parkway small-scale base GIS data  
**Notes:** Extract the road centerline layer and reproject to EPSG:26917 (NAD83 / UTM Zone 17N) before use. Clip to the DEM extent before running the pipeline. Place at `data/raw/brp_centerline.gpkg` or `data/raw/brp_centerline.shp`.

---

## Notes on Data Preparation

Both datasets are publicly available at no cost. Before running the pipeline:

1. Download and merge DEM tiles covering your study area
2. Clip the road centerline to match the DEM extent — the pipeline will warn if road length exceeds expected bounds
3. Ensure both datasets are in the same projected CRS (EPSG:26917 recommended)

See README.md for full pipeline instructions.
