"""
05_visualize.py
Generate a hazard map of Oc values and hazard classes along the BRP corridor.

Inputs:  outputs/brp_fillfail_results.gpkg
         data/raw/brp_centerline.gpkg  (optional background)
         data/raw/brp_fillfail_calibration_sites.csv  (for overlay)
Outputs: outputs/hazard_map.png
"""

import sys
import datetime
from pathlib import Path
import numpy as np
import pandas as pd
import geopandas as gpd
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.colors import Normalize
from matplotlib.cm import ScalarMappable

ROOT = Path(__file__).resolve().parent.parent

RESULTS_GPKG = ROOT / "outputs" / "brp_fillfail_results.gpkg"
CENTERLINE_CANDIDATES = [
    ROOT / "data" / "raw" / "brp_centerline.gpkg",
    ROOT / "data" / "raw" / "brp_centerline.shp",
]
CALIB_CSV_CANDIDATES = [
    ROOT / "data" / "raw" / "brp_fillfail_calibration_sites.csv",
    ROOT / "brp_fillfail_calibration_sites.csv",
]
MAP_PNG      = ROOT / "outputs" / "hazard_map.png"
SUMMARY_TXT  = ROOT / "outputs" / "hazard_map_summary.txt"

HAZARD_COLORS = {
    "Potentially Unstable": "#d62728",   # red
    "Elevated Risk":        "#ff7f0e",   # orange
    "Stable":               "#2ca02c",   # green
}


def find_centerline():
    for p in CENTERLINE_CANDIDATES:
        if p.exists():
            return p
    return None


def main():
    if not RESULTS_GPKG.exists():
        sys.exit(f"ERROR: {RESULTS_GPKG} not found. Run 04_probability_model.py first.")

    print("Loading results ...")
    results = gpd.read_file(RESULTS_GPKG)
    print(f"  {len(results)} sites")

    fig, axes = plt.subplots(1, 2, figsize=(18, 8))

    # --- Panel 1: Hazard class map ---
    ax1 = axes[0]
    centerline_path = find_centerline()
    if centerline_path:
        road = gpd.read_file(centerline_path).to_crs(results.crs)
        road.plot(ax=ax1, color="#aaaaaa", linewidth=1.5, zorder=1)

    for cls, color in HAZARD_COLORS.items():
        subset = results[results["hazard_class"] == cls]
        if not subset.empty:
            subset.plot(ax=ax1, color=color, markersize=6, zorder=2, label=cls)

    calib_csv = next((p for p in CALIB_CSV_CANDIDATES if p.exists()), None)
    if calib_csv is not None:
        calib = pd.read_csv(calib_csv)
        calib_gdf = gpd.GeoDataFrame(
            calib,
            geometry=gpd.points_from_xy(calib["LONG"], calib["LAT"]),
            crs="EPSG:4326",
        ).to_crs(results.crs)
        failures = calib_gdf[calib_gdf["FAIL_2004"].str.strip() == "Yes"]
        others   = calib_gdf[calib_gdf["FAIL_2004"].str.strip() != "Yes"]
        if not others.empty:
            others.plot(ax=ax1, marker="^", color="black", markersize=60,
                        zorder=4, label="Calibration (cracked)")
        if not failures.empty:
            failures.plot(ax=ax1, marker="*", color="black", markersize=100,
                          zorder=5, label="Calibration (failed)")

    legend_patches = [
        mpatches.Patch(color=c, label=l) for l, c in HAZARD_COLORS.items()
    ]
    legend_patches += [
        plt.Line2D([0], [0], marker="^", color="w", markerfacecolor="black",
                   markersize=10, label="Calibration (cracked)"),
        plt.Line2D([0], [0], marker="*", color="w", markerfacecolor="black",
                   markersize=12, label="Calibration (failed)"),
    ]
    ax1.legend(handles=legend_patches, loc="upper left", fontsize=8)
    ax1.set_title("Hazard Classification", fontsize=12)
    ax1.set_xlabel("Easting (m)")
    ax1.set_ylabel("Northing (m)")
    ax1.tick_params(labelsize=7)

    # --- Panel 2: Oc value map (continuous) ---
    ax2 = axes[1]
    if centerline_path:
        road.plot(ax=ax2, color="#aaaaaa", linewidth=1.5, zorder=1)

    norm = Normalize(vmin=0, vmax=1)
    cmap = plt.cm.RdYlGn_r
    results_sorted = results.sort_values("Oc")
    sc = ax2.scatter(
        results_sorted.geometry.x,
        results_sorted.geometry.y,
        c=results_sorted["Oc"],
        cmap=cmap,
        norm=norm,
        s=8,
        zorder=2,
    )
    plt.colorbar(sc, ax=ax2, label="Odds Ratio Oc", fraction=0.03, pad=0.04)

    ax2.axhline(y=np.nan, color="none")   # spacer
    ax2.set_title("Odds Ratio Oc (0 = stable, 1 = unstable)", fontsize=12)
    ax2.set_xlabel("Easting (m)")
    ax2.set_ylabel("Northing (m)")
    ax2.tick_params(labelsize=7)

    fig.suptitle(
        "Blue Ridge Parkway Fill-Slope Failure Hazard\n"
        "Sas, Sklar, Eaton & Davis (2008) — Open-Source Python Rebuild",
        fontsize=13,
        y=1.01,
    )
    plt.tight_layout()

    MAP_PNG.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(MAP_PNG, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  → {MAP_PNG}")

    total = len(results)
    n_unstable = (results["hazard_class"] == "Potentially Unstable").sum()
    n_elevated = (results["hazard_class"] == "Elevated Risk").sum()
    n_stable   = (results["hazard_class"] == "Stable").sum()
    with open(SUMMARY_TXT, "w") as fh:
        fh.write("BRP FillFail Hazard Summary\n")
        fh.write(f"Generated: {datetime.date.today()}\n")
        fh.write(f"Total sites: {total}\n")
        fh.write(f"Potentially Unstable: {n_unstable} ({100 * n_unstable / total:.1f}%)\n")
        fh.write(f"Elevated Risk:        {n_elevated} ({100 * n_elevated / total:.1f}%)\n")
        fh.write(f"Stable:               {n_stable} ({100 * n_stable / total:.1f}%)\n")
    print(f"  → {SUMMARY_TXT}")
    print("Done.")


if __name__ == "__main__":
    main()
