# BRP_FillFail Modernization — Claude Code Handoff Document
**Project:** BRP_FillFail (Blue Ridge Parkway Fill-Slope Failure Hazard Model)  
**Version:** 2.0 — Open Source Python Rebuild  
**Source:** Sas, R.J. Jr. (2008) MS Thesis, San Francisco State University  
**Published paper:** Sas, Sklar, Eaton & Davis (2008), *Environmental & Engineering Geoscience*, Vol. XIV, No. 3, pp. 221–229  

---

## 1. Project Purpose

This project modernizes a 2008 ArcGIS/Python 2 probabilistic road-fill failure hazard model into a fully open-source Python 3 pipeline. The model identifies road segments at elevated risk of fill-slope failure and debris flow initiation using only a DEM and a road centerline — no soil parameters required.

The modernized pipeline will ultimately feed into a larger Nat Cat modeling workflow (LISEM debris flow simulation → Oasis LMF financial loss modeling). This first phase is the hazard initiation layer only.

**Do not deviate from the scientific methodology described in this document.** The statistical parameters are empirically calibrated and must be preserved exactly.

---

## 2. Study Area

- **Location:** Blue Ridge Parkway, North Carolina
- **Extent:** Mileposts 310 to 370 (Linville Falls to Craggy Gardens)
- **Length:** ~97 km (60 miles)
- **Center:** Mount Mitchell (2,037 m, highest peak east of the Mississippi)
- **Geology:** Ashe Metamorphic Suite and Tallulah Falls Formation — mica-schist, gneiss, metagraywacke
- **Soils:** Loose stone with Porters loam admixture
- **CRS:** NAD83 / NC State Plane (EPSG:32119) or UTM Zone 17N (EPSG:26917) — confirm against input data

---

## 3. Input Data Required

### 3.1 Digital Elevation Model
- **Original:** 6m resolution LiDAR, NCDOT (2007)
- **Modern source:** NC Floodplain Mapping Program / USGS 3DEP — current LiDAR for this corridor is available at **0.5m horizontal resolution**. Download from [https://apps.nationalmap.gov/downloader/](https://apps.nationalmap.gov/downloader/) or NC OneMap [https://www.nconemap.gov](https://www.nconemap.gov)
- **Coverage needed:** Full 97-km corridor plus ~500m buffer on all sides
- **Format:** GeoTIFF preferred
- **Resolution strategy:** Download at full 0.5m resolution, then **resample to 6m as the first processing step** in `01_prep_dem.py`. This preserves exact comparability with the original calibration dataset — the 29° and 33° thresholds were derived from 6m data and are valid without recalibration at this resolution. Retain the full 0.5m DEM in `/data/raw/dem_brp_05m.tif` for use in Phase 2 (LISEM runout modeling), where high-resolution flow path simulation benefits from the full detail.
- **Resampling method:** Use bilinear resampling (`rasterio.warp.reproject` with `Resampling.bilinear`). Do not use nearest-neighbor — it produces staircase artifacts in slope calculations.

### 3.2 Road Centerline
- **Original:** GPS-delineated polyline from VisiData ARAN truck
- **Modern replacement:** OpenStreetMap road data (extract BRP centerline) or USDOT BRP route shapefile
- **Format:** GeoPackage or Shapefile, linestring geometry
- **Critical:** Must be a single continuous polyline for the 97-km study corridor

### 3.3 Known Failure and Crack Locations
- **Original dataset:** 21 sites mapped June–September 2004 (6 failed, 15 cracked)
- **File:** `brp_fillfail_calibration_sites.csv` — provided, ready to import
- **CRS:** WGS84 (EPSG:4326) — reproject to match DEM CRS before use
- **Key columns:**
  - `LAT`, `LONG` — GPS coordinates
  - `FAIL_2004` — Yes/Partial/No — whether site failed during Hurricane Frances
  - `SEV` — High/Moderate — crack severity classification
  - `NOTES` — Debrisflw, Pulloff, Patch, WallFail, Severe — field observations
  - `pvalue` — per-site p-value from original statistical analysis
- **Key failure sites (FAIL_2004 = Yes):** IDs 5, 10, 15, 16, 17, 18 — these are the highest-priority validation targets
- **Use:** Load as GeoDataFrame, reproject, confirm model correctly assigns Oc > 0.5 to failure sites

### 3.4 Exclusion Features (Bridges and Tunnels)
- BRP bridges and tunnels must be excluded from analysis
- Their engineered stability is unrelated to fill-slope stability
- Source: OpenStreetMap bridge/tunnel tags on the road polyline, or manual digitization

---

## 4. The BRP_FillFail Algorithm — Step by Step

This is the exact scientific methodology. Implement precisely as described.

### Step 1 — Resample DEM and Generate Slope Raster
This step has two sub-steps, both in `01_prep_dem.py`.

**Step 1a — Resample to 6m:**
- Input: Full resolution 0.5m DEM (`dem_brp_05m.tif`)
- Process: Resample to 6m resolution using bilinear interpolation
- Tool: `rasterio.warp.reproject` with `Resampling.bilinear` and target resolution of 6m
- Output: `dem_brp_6m.tif` — working DEM for all BRP_FillFail processing
- **Do not delete the 0.5m source file** — it is needed for LISEM Phase 2

**Step 1b — Generate Slope Raster:**
- Input: `dem_brp_6m.tif`
- Process: Calculate slope in **degrees** (not percent) for every cell
- Tool: `richdem` (`rd.TerrainAttribute(dem, attrib='slope_degrees')`) or `numpy` gradient method
- Output: `slope_6m.tif` — slope raster in degrees, same resolution and extent as 6m DEM

### Step 2 — Prepare Road Centerline
- Input: Road polyline (full 97-km corridor)
- Remove bridge and tunnel segments from the polyline before any further processing
- Reproject to match DEM CRS if necessary

### Step 3 — Densify Road Polyline to Points at 30m Intervals
- Input: Road centerline polyline
- Process: Generate points at exactly 30m spacing along the polyline
- Tool: `geopandas` LineString `.interpolate(distance, normalized=False)` in a loop from 0 to total length step 30m
- Output: Point feature collection, each point representing a candidate analysis site
- **Why 30m:** The 30m radius buffer captures one full fill-embankment prism. Points at 30m spacing produce ~40% overlap between adjacent buffers, ensuring no fill extent falls outside all buffers.

### Step 4 — Generate 30m Radius Analysis Buffers
- Input: Road points from Step 3
- Process: Buffer each point by 30m radius (circular)
- Tool: `geopandas` `.buffer(30)`
- Output: Circular polygon for each road point
- Each buffer contains approximately 70 DEM cells at 6m resolution — matching the original calibration study exactly

### Step 5 — Generate 6m Radius Road Mask Buffers
- Input: Road centerline polyline
- Process: Buffer road centerline by 6m radius
- Tool: `geopandas` `.buffer(6)`
- Output: Single merged polygon representing the paved road surface
- **Purpose:** The paved road surface is nearly flat and would skew slope distributions toward low values. This mask is used to subtract road-surface cells from the analysis.

### Step 6 — Extract Slope Statistics Within Each 30m Buffer
- Input: Slope raster, 30m circular buffers, 6m road mask
- Process:
  1. For each 30m buffer, extract all slope values within it using `rasterstats.zonal_stats()`
  2. For each 30m buffer, also extract slope values within the intersecting portion of the 6m road mask
  3. Subtract road-surface slope values from the buffer slope distribution
  4. Calculate **median slope** of the remaining (non-road) cells within each buffer
- Tool: `rasterstats.zonal_stats(buffers, slope_raster, stats=['median', 'mean', 'std', 'count'], all_touched=True)`
- **Critical:** Use median, not mean. The slope distributions are slightly skewed. Median is more robust.
- Output: Table of site ID, geometry centroid, median slope, mean slope, std, cell count

### Step 7 — Fit Gaussian Distributions to Calibration Data
These parameters are empirically derived from the 2004 calibration dataset and must be used as constants in the model. Do not refit unless explicitly recalibrating with new failure data.

**Failed-or-cracked site-median slope distribution:**
- Mean (μ_c): **32.6°**
- Standard deviation (σ_c): **6.16°**
- N = 21 sites

**Uncracked site-median slope distribution:**
- Mean (μ_u): **22.9°**
- Standard deviation (σ_u): **9.2°**
- N = 21 randomly selected sites

Use `scipy.stats.norm` to instantiate both distributions:
```python
from scipy.stats import norm
cracked_dist = norm(loc=32.6, scale=6.16)
uncracked_dist = norm(loc=22.9, scale=9.2)
```

### Step 8 — Calculate Probability of Failure (Odds Ratio)
For each road point with a computed median slope S, calculate the odds ratio Oc:

```
Pc(S)  = cracked_dist.cdf(S)           # P that a cracked site has median slope ≤ S
Pu_star(S) = 1 - uncracked_dist.cdf(S) # P that an uncracked site has median slope ≥ S
Oc(S) = Pc(S) / (Pc(S) + Pu_star(S))  # Odds it belongs to cracked population
```

- Oc ranges from 0 to 1
- Oc = 0.5 at S ≈ 29° (50/50, the crossover point)
- Oc = 0.8 at S ≈ 33° (80% confidence threshold — recommended classification boundary)
- Oc > 0.8 → classify as **Potentially Unstable**
- Oc ≤ 0.5 → classify as **Stable**
- 0.5 < Oc ≤ 0.8 → classify as **Elevated Risk**

### Step 9 — Generate Output Table and Hazard Map
- Output table: GeoPackage point file with columns: site_id, milepost_approx, median_slope_deg, Oc, hazard_class
- Output raster (optional): Interpolate Oc values to a raster for visualization
- Hazard classes: Stable / Elevated Risk / Potentially Unstable
- Visualize with matplotlib or export for QGIS

---

## 5. Original Scripts Being Replaced

The original 2008 code used `arcgisscripting` (ArcGIS 9.x API, now defunct). The four original scripts and their modern replacements are:

| Original Script | What It Did | Modern Replacement |
|---|---|---|
| `DensifyArcs.py` | VBA geometry densification of road polyline | `geopandas` LineString `.interpolate()` at 30m intervals |
| `lines2pts.py` | Extracted vertices from densified line | Same `interpolate()` call generates points directly |
| `circlestats.py` | Loop: select each buffer → zonal stats → merge | `rasterstats.zonal_stats()` — single vectorized call |
| `BRPtoStats.py` | Master script calling all three above | Single orchestrating Python script |

The `circlestats.py` loop was the computational bottleneck — it processed one buffer at a time. `rasterstats.zonal_stats()` processes all buffers simultaneously and will be dramatically faster.

---

## 6. Required Python Libraries

```
geopandas       # vector operations, buffers, point generation
rasterio        # DEM read/write
rasterstats     # zonal statistics (slope extraction within buffers)
richdem         # slope calculation from DEM
numpy           # array math
scipy           # stats.norm for Gaussian distributions
matplotlib      # output visualization
pandas          # tabular data handling
shapely         # geometry operations (used by geopandas)
pyproj          # CRS transformations
```

Install all with:
```bash
pip install geopandas rasterio rasterstats richdem numpy scipy matplotlib pandas shapely pyproj
```

---

## 7. Project File Structure

```
brp_fillfail/
├── data/
│   ├── raw/
│   │   ├── dem_brp_05m.tif      # 0.5m source LiDAR — DO NOT DELETE (used by LISEM Phase 2)
│   │   ├── brp_centerline.gpkg  # Road centerline
│   │   └── failure_sites.gpkg   # 21 calibration failure/crack locations
│   └── processed/
│       ├── dem_brp_6m.tif       # 6m resampled DEM (working DEM for BRP_FillFail)
│       ├── slope_6m.tif         # Slope raster in degrees at 6m resolution
│       ├── road_points_30m.gpkg # Points at 30m intervals along road
│       ├── buffers_30m.gpkg     # 30m circular analysis buffers
│       └── road_mask_6m.gpkg    # 6m road surface mask
├── outputs/
│   ├── brp_fillfail_results.gpkg    # Final point file with Oc and hazard class
│   └── hazard_map.png           # Visualization
├── scripts/
│   ├── 01_prep_dem.py           # Resample 0.5m→6m, generate slope raster
│   ├── 02_prep_road.py          # Densify road to points, generate buffers
│   ├── 03_extract_slopes.py     # Zonal stats, subtract road mask, compute median
│   ├── 04_probability_model.py  # Gaussian fit, odds ratio, hazard classification
│   └── 05_visualize.py          # Map output
└── README.md
```

---

## 8. Key Scientific Constraints — Do Not Change

These are empirically calibrated values from the original study. They must not be altered without explicit recalibration against new field data.

| Parameter | Value | Basis |
|---|---|---|
| DEM resolution for BRP_FillFail | 6m | Resampled from 0.5m source; matches original calibration resolution exactly |
| Analysis buffer radius | 30m | Fill embankment prism dimensions measured in field |
| Road mask buffer radius | 6m | Width of paved road surface |
| Point spacing along road | 30m | Matches buffer radius; produces ~40% overlap |
| Failed/cracked mean slope | 32.6° | 21 calibration sites, 2004 Hurricane Frances failures |
| Failed/cracked std dev | 6.16° | Same dataset |
| Uncracked mean slope | 22.9° | 21 randomly selected stable sites |
| Uncracked std dev | 9.2° | Same dataset |
| Crossover slope (Oc=0.5) | ~29° | Where Pc(S) = Pu*(S) |
| Recommended threshold | 33° | Oc = 0.8 (80% confidence) |
| Statistical test | t-test, P < 0.01 | Difference between populations confirmed significant |

---

## 9. Exclusions and Edge Cases

- **Bridges and tunnels:** Remove from road centerline before generating points. Their slope signature reflects engineered structure, not fill slope.
- **Paved road surface:** Subtract using 6m mask. Pavement is nearly flat and biases distributions toward low slope values.
- **Buffer overlap:** ~40% overlap between adjacent buffers is intentional. Each site's median slope is calculated independently within its own buffer.
- **Resolution:** Source LiDAR is 0.5m but is resampled to 6m in Step 1a before any slope calculation. All BRP_FillFail processing uses the 6m DEM. Statistical thresholds are directly valid at this resolution with no recalibration required. The 0.5m source is retained for LISEM Phase 2.

---

## 10. Outputs Expected from This Phase

This phase (Phase 1) delivers the **hazard initiation layer** only. Outputs feed into Phase 2 (LISEM runout modeling).

1. **Point GeoPackage** — every 30m road site with: median slope, Oc value, hazard class (Stable / Elevated Risk / Potentially Unstable)
2. **Slope raster** — GeoTIFF of slope in degrees across the study corridor
3. **Hazard map** — visualization of Oc values along the BRP corridor
4. **Summary statistics** — count and percentage of sites in each hazard class

Phase 2 will use the Potentially Unstable sites as failure initiation points for LISEM debris flow runout simulation.

---

## 11. What This Phase Does NOT Do

- Does not model runout (that is LISEM, Phase 2)
- Does not model failure triggering rainfall thresholds
- Does not incorporate soil properties, pore pressure, or factor of safety
- Does not produce financial loss estimates (that is Oasis LMF, Phase 3)
- Does not recalibrate the Gaussian distributions — use the empirical values above

---

## 12. GitHub Repository Setup

Initialize with:
```
README.md        — project description referencing Sas et al. (2008)
.gitignore       — exclude /data/raw/ (large raster files), __pycache__
requirements.txt — all libraries listed in Section 6
LICENSE          — MIT
```

Commit after each numbered script is working. Tag the first complete working run as `v1.0-phase1`.

---

*Handoff document prepared from: Sas, R.J. Jr. (2008) MS Thesis SFSU; Sas, Sklar, Eaton & Davis (2008) Env. & Eng. Geoscience XIV(3):221–229. All statistical parameters are from the published calibration dataset.*
