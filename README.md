# BRP_FillFail

Probabilistic road fill-slope failure hazard model for the Blue Ridge Parkway, North Carolina (mileposts 310–370). Open-source Python 3 modernization of the original ArcGIS/Python 2 model.

## Citation

Sas, R.J. Jr., Sklar, L., Eaton, L.S., & Davis, R.E. (2008). Probabilistic hazard assessment of road fill-slope failure along the Blue Ridge Parkway, North Carolina. *Environmental & Engineering Geoscience*, XIV(3), 221–229.

Sas, R.J. Jr. (2008). *Probabilistic hazard assessment of road fill-slope failure along the Blue Ridge Parkway, North Carolina* [MS Thesis]. San Francisco State University.

## Overview

The model identifies road segments at elevated risk of fill-slope failure and debris flow initiation using only a DEM and a road centerline. No soil parameters are required. Statistical thresholds are empirically calibrated from 21 field sites mapped during/after Hurricane Frances (2004).

## Pipeline

```
01_prep_dem.py         Resample 0.5m LiDAR → 6m DEM; generate slope raster
02_prep_road.py        Densify road to 30m points; generate 30m and 6m buffers
03_extract_slopes.py   Zonal stats (slope within each buffer, road surface masked)
04_probability_model.py  Gaussian odds ratio Oc; hazard classification
05_visualize.py        Hazard map output
```

## Data Requirements

- **DEM:** 0.5m LiDAR GeoTIFF for BRP corridor + 500m buffer → `data/raw/dem_brp_05m.tif`
  - Source: USGS 3DEP National Map or NC OneMap
- **Road centerline:** BRP polyline (mileposts 310–370) → `data/raw/brp_centerline.gpkg`
  - Source: OpenStreetMap or USDOT

## Hazard Classes

| Class | Oc | Interpretation |
|---|---|---|
| Potentially Unstable | > 0.8 | ≥80% confidence fill slope belongs to failed/cracked population |
| Elevated Risk | 0.5–0.8 | Transitional — monitor |
| Stable | ≤ 0.5 | Below crossover slope (~29°) |

## Data Preparation

Before running the pipeline, two preparation steps are required:

**1. Clip the road centerline to the study area.**
The centerline must cover only mileposts 310–370 (≈ 96 km). An unclipped full-parkway file produces a ~770 km road, causing 89% of analysis buffers to fall outside the DEM and return no slope data. Script 02 will warn if the road length falls outside 50–150 km.

Save the clipped file as `data/raw/brp_centerline.gpkg` (or `brp_centerline_clipped.gpkg` — either candidate path is checked).

**2. Place the calibration sites CSV.**
`brp_fillfail_calibration_sites.csv` can be placed in either `data/raw/` or the project root. Both locations are checked automatically.

## Setup

```bash
pip install -r requirements.txt
```

Run scripts in order after placing input data in `data/raw/`.

## Phase Context

Phase 1 (this repository): Hazard initiation layer only.
Phase 2: LISEM debris flow runout simulation from Potentially Unstable initiation points.
Phase 3: Oasis LMF financial loss modeling.
