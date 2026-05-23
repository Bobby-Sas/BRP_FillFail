"""
04_probability_model.py
Apply the BRP_FillFail odds-ratio model to assign Oc (probability of failure)
and hazard class to each road site.

Statistical parameters are empirically calibrated from Sas et al. (2008)
and MUST NOT be changed without explicit recalibration against new field data.

Inputs:  data/processed/site_slopes.csv
         data/processed/road_points_30m.gpkg
         data/raw/brp_fillfail_calibration_sites.csv  (for validation)
Outputs: outputs/brp_fillfail_results.gpkg
"""

import sys
from pathlib import Path
import numpy as np
import pandas as pd
import geopandas as gpd
from scipy.stats import norm

ROOT = Path(__file__).resolve().parent.parent

SLOPES_CSV   = ROOT / "data" / "processed" / "site_slopes.csv"
POINTS_GPKG  = ROOT / "data" / "processed" / "road_points_30m.gpkg"
CALIB_CSV_CANDIDATES = [
    ROOT / "data" / "raw" / "brp_fillfail_calibration_sites.csv",
    ROOT / "brp_fillfail_calibration_sites.csv",
]
RESULTS_GPKG = ROOT / "outputs" / "brp_fillfail_results.gpkg"

# --- Calibration constants (Sas et al. 2008) — do not modify ---
CRACKED_MEAN  = 32.6   # degrees
CRACKED_STD   =  6.16
UNCRACKED_MEAN = 22.9
UNCRACKED_STD  =  9.2

cracked_dist   = norm(loc=CRACKED_MEAN,   scale=CRACKED_STD)
uncracked_dist = norm(loc=UNCRACKED_MEAN, scale=UNCRACKED_STD)

# Oc thresholds
OC_CROSSOVER  = 0.5   # ~29° — crossover from uncracked to cracked population
OC_UNSTABLE   = 0.8   # ~33° — 80% confidence threshold

CONFIRMED_FAILURE_IDS = {5, 10, 15, 16, 17, 18}   # FAIL_2004 = Yes
MAX_VALIDATION_DIST = 200.0   # metres — beyond this a calibration site is outside model coverage


def compute_oc(slope_deg):
    """
    Oc = Pc(S) / (Pc(S) + Pu*(S))
    Pc(S)  = P(cracked site has median slope <= S)
    Pu*(S) = P(uncracked site has median slope >= S)
    """
    pc   = cracked_dist.cdf(slope_deg)
    pu_s = 1.0 - uncracked_dist.cdf(slope_deg)
    denom = pc + pu_s
    # Avoid division by zero at extreme slopes (both CDFs at 0 or 1)
    return np.where(denom > 0, pc / denom, np.nan)


def classify(oc):
    conditions = [oc > OC_UNSTABLE, oc > OC_CROSSOVER]
    choices = ["Potentially Unstable", "Elevated Risk"]
    return np.select(conditions, choices, default="Stable")


def find_calib_csv():
    for p in CALIB_CSV_CANDIDATES:
        if p.exists():
            return p
    return None


def validate_calibration_sites(results_gdf):
    """
    Check that the 6 confirmed failure sites (FAIL_2004 = Yes) receive Oc > 0.5.
    Sites further than MAX_VALIDATION_DIST from any road point are flagged as
    outside model coverage rather than FAIL (they need a clipped centerline).
    """
    calib_path = find_calib_csv()
    if calib_path is None:
        print("  Calibration CSV not found — skipping validation.")
        print(f"  Expected at one of: {[str(p) for p in CALIB_CSV_CANDIDATES]}")
        return

    calib = pd.read_csv(calib_path)
    calib_gdf = gpd.GeoDataFrame(
        calib,
        geometry=gpd.points_from_xy(calib["LONG"], calib["LAT"]),
        crs="EPSG:4326",
    ).to_crs(results_gdf.crs)

    failure_sites = calib_gdf[calib_gdf["FAIL_2004"].str.strip() == "Yes"].copy()

    print(f"\nValidation — {len(failure_sites)} confirmed failure sites (FAIL_2004=Yes):")
    all_pass = True
    outside_coverage = []
    for _, site in failure_sites.iterrows():
        dists = results_gdf.geometry.distance(site.geometry)
        dist_m = dists.min()
        if dist_m > MAX_VALIDATION_DIST:
            outside_coverage.append(int(site["ID"]))
            print(
                f"  Site ID {site['ID']:>3}  dist={dist_m:.0f}m  "
                f"[OUTSIDE COVERAGE — nearest model site {dist_m:.0f}m away]"
            )
            continue
        nearest = results_gdf.loc[dists.idxmin()]
        oc_val = nearest["Oc"]
        passed = oc_val > OC_CROSSOVER
        status = "PASS" if passed else "FAIL"
        if not passed:
            all_pass = False
        print(
            f"  Site ID {site['ID']:>3}  dist={dist_m:.0f}m  "
            f"slope={nearest['median_slope_deg']:.1f}°  Oc={oc_val:.3f}  [{status}]"
        )

    if outside_coverage:
        print(
            f"  Sites {outside_coverage} are outside model coverage "
            f"(>{MAX_VALIDATION_DIST:.0f}m from any road point). "
            f"Re-run with a centerline clipped to the study area to validate these sites."
        )
    if all_pass:
        print("  All in-coverage failure sites correctly classified (Oc > 0.5).")
    else:
        print("  WARNING: One or more in-coverage failure sites not correctly classified.")
        print("  Check DEM coverage, road centerline alignment, and buffer geometry.")


def main():
    for p in [SLOPES_CSV, POINTS_GPKG]:
        if not p.exists():
            sys.exit(f"ERROR: {p} not found. Run earlier pipeline steps first.")

    print("Loading slope statistics ...")
    slopes = pd.read_csv(SLOPES_CSV)
    print(f"  {len(slopes)} sites loaded")

    null_count = slopes["median_slope_deg"].isna().sum()
    if null_count:
        print(f"  Dropping {null_count} sites with no valid slope data.")
        slopes = slopes.dropna(subset=["median_slope_deg"])

    print("Computing odds ratio Oc ...")
    slopes["Oc"] = compute_oc(slopes["median_slope_deg"].values)
    slopes["hazard_class"] = classify(slopes["Oc"].values)

    print("Loading road point geometries ...")
    points_gdf = gpd.read_file(POINTS_GPKG)

    results_gdf = points_gdf.merge(
        slopes[["site_id", "median_slope_deg", "mean_slope_deg",
                "std_slope_deg", "cell_count", "Oc", "hazard_class"]],
        on="site_id",
        how="inner",
    )

    RESULTS_GPKG.parent.mkdir(parents=True, exist_ok=True)
    results_gdf.to_file(RESULTS_GPKG, driver="GPKG")
    print(f"\n  → {RESULTS_GPKG}  ({len(results_gdf)} sites)")

    print("\n--- Hazard Classification Summary ---")
    total = len(results_gdf)
    for cls in ["Potentially Unstable", "Elevated Risk", "Stable"]:
        n = (results_gdf["hazard_class"] == cls).sum()
        print(f"  {cls:<22}: {n:>5}  ({100*n/total:.1f}%)")

    validate_calibration_sites(results_gdf)
    print("\nDone.")


if __name__ == "__main__":
    main()
