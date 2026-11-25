# Copyright 2026 NVIDIA CORPORATION & AFFILIATES
# Licensed under the terms of the OpenUSD LICENSE.txt file.
"""Create review figures from measured outputs. No rendering or geodetic simulation here."""
import argparse
from pathlib import Path
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image
import numpy as np
from netCDF4 import Dataset


def pair(folder, out, title):
    fig, axes = plt.subplots(1, 2, figsize=(13.2, 4.7), facecolor="white")
    for ax, file, label in zip(
        axes,
        ("paris.png", "paris-east.png"),
        ("Original placement", "After 80 m east adjustment"),
    ):
        im = Image.open(folder / file).convert("RGBA")
        bg = Image.new("RGBA", im.size, (37, 54, 64, 255))
        bg.alpha_composite(im)
        ax.imshow(bg)
        ax.set_title(label, color="#214452", fontweight="bold", fontsize=15)
        ax.set_axis_off()
    fig.subplots_adjust(left=0.005, right=0.995, bottom=0.02, top=0.92, wspace=0.025)
    fig.savefig(out, dpi=135, bbox_inches="tight", pad_inches=0.03)
    plt.close(fig)


def field(src, out):
    with Dataset(src) as d:
        lon = d.variables["lon"][:]
        lat = d.variables["lat"][:]
        v = d.variables["t2m"]
        values = np.transpose(
            v[:], [v.dimensions.index("lat"), v.dimensions.index("lon")]
        )
    fig, ax = plt.subplots(figsize=(10.8, 3.8), layout="constrained")
    mapped = ((lon + 180) % 360) - 180
    sort = np.argsort(mapped)
    img = ax.pcolormesh(
        mapped[sort],
        lat,
        values[:, sort],
        cmap="magma",
        shading="nearest",
        rasterized=True,
    )
    ax.set_xlabel("Longitude (degrees)")
    ax.set_ylabel("Latitude (degrees)")
    ax.set_xlim(-180, 180)
    ax.set_ylim(-90, 90)
    ax.set_yticks([-90, -45, 0, 45, 90])
    cb = fig.colorbar(img, ax=ax, pad=0.02)
    cb.set_label("Synthetic field value")
    fig.savefig(out, dpi=140)
    plt.close(fig)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("work", type=Path)
    p.add_argument("figures", type=Path)
    args = p.parse_args()
    args.figures.mkdir(exist_ok=True, parents=True)
    pair(args.work / "public", args.figures / "tank-placement.png", "Tank")
    if (args.work / "paris.png").exists():
        pair(args.work, args.work / "eiffel-placement.png", "Eiffel")
        field(args.work / "declared-temperature.nc", args.figures / "measurement.png")
