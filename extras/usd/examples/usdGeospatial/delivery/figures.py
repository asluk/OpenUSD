# Copyright 2026 NVIDIA Corporation
# Licensed under the terms in LICENSE.txt at https://openusd.org/license.

"""Refresh the model render and spatial field from a completed full run."""

import argparse
import ctypes
import json
import os
from pathlib import Path
import subprocess
import sys

if os.name == "nt":
    ctypes.windll.kernel32.SetErrorMode(3)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
from pxr import Gf, Usd, UsdGeom, Vt
from reader import basis, convert
from measurements import temperature
from author import definition
from reader import BIND


def tower(results, build, output, report):
    """Preserve authored scale and add only camera and background geometry."""
    stage = Usd.Stage.Open(str(results / "tower0.usda"))
    anchor = stage.GetDefaultPrim()
    llh = tuple(anchor.GetAttribute("crs:position").Get())
    origin = convert(4979, 4978, llh)[0]
    frame = basis(*llh[:2])

    def downstream(shift):
        return (
            np.loadtxt(results / f"tower{shift}.csv", delimiter=",", usecols=(2, 3, 4))
            @ frame.T
        )

    before, after = downstream(0), downstream(20)
    assert len(before) == report["tower"]["points"]
    error = np.linalg.norm(after - before - [20, 0, 0], axis=1)
    assert error.max() < 0.001
    source = next(
        p
        for p in stage.GetPrimAtPath("/Site/Tower").GetPrimStack()
        if p.layer != stage.GetRootLayer()
    )
    asset = Usd.Stage.Open(source.layer)
    metres = UsdGeom.GetStageMetersPerUnit(asset)
    up = UsdGeom.GetStageUpAxis(asset)
    box = (
        UsdGeom.BBoxCache(Usd.TimeCode.Default(), ["default"])
        .ComputeWorldBound(asset.GetDefaultPrim())
        .ComputeAlignedBox()
    )
    height = np.ptp(before[:, 2])
    assert up == "Y" and metres == 0.01
    assert abs(height - box.GetSize()[1] * metres) < 0.001

    # Stage conventions live on the root. A new root with just a
    # sublayer would silently change the unit and up-axis defaults.
    stage.SetEditTarget(stage.GetSessionLayer())
    UsdGeom.SetStageUpAxis(stage, "Z")
    UsdGeom.SetStageMetersPerUnit(stage, 1.0)

    def world(x, y, z):
        return Gf.Vec3d(*(np.array([x, y, z]) @ frame))

    camera = UsdGeom.Camera.Define(stage, "/Camera")
    camera.CreateProjectionAttr("orthographic")
    camera.CreateHorizontalApertureAttr(37.0)
    camera.CreateVerticalApertureAttr(36.0)
    camera.CreateClippingRangeAttr(Gf.Vec2f(0.1, 50.0))
    camera.MakeMatrixXform().Set(
        Gf.Matrix4d()
        .SetLookAt(world(4, -8, 3.3), world(0, 0, 1.47), world(0, 0, 1))
        .GetInverse()
    )
    grid = UsdGeom.BasisCurves.Define(stage, "/Grid")
    grid.CreateTypeAttr("linear")
    points = [
        world(x, y, -0.001)
        for a in np.arange(-3, 3.1, 0.5)
        for x, y in [(a, -3), (a, 3), (-3, a), (3, a)]
    ]
    grid.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(np.asarray(points, np.float32)))
    grid.CreateCurveVertexCountsAttr([2] * (len(points) // 2))
    grid.CreateWidthsAttr([0.012])
    grid.SetWidthsInterpolation("constant")
    grid.CreateDisplayColorAttr([(0.18, 0.55, 0.64)])
    # Keep source paths and intermediate USD local.
    path = results / "tower-view.usda"
    stage.GetSessionLayer().subLayerPaths.append(stage.GetRootLayer().identifier)
    stage.GetSessionLayer().Export(str(path))
    view = Usd.Stage.Open(str(path))
    assert (
        UsdGeom.GetStageUpAxis(view) == "Z"
        and UsdGeom.GetStageMetersPerUnit(view) == 1.0
    )
    subprocess.run(
        [build / "renderScene", path, output / "tower.png"],
        check=True,
        env=dict(os.environ, USD_GEOSPATIAL_ORIGIN=" ".join(map(str, origin))),
        timeout=120,
    )
    return dict(
        height_m=float(height),
        source_up=up,
        source_metres_per_unit=metres,
        shift_max_error_m=float(error.max()),
    )


def field(results, output, report):
    """Plot actual values on the geographic grid recovered by the reader."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from pxr import Sdf

    stage = Usd.Stage.CreateInMemory()
    p = stage.DefinePrim("/Field", "GeospatialDataSource")
    p.ApplyAPI(BIND)
    p.GetReferences().AddInternalReference(definition(stage, "/CRS", 4326).GetPath())
    for key, value in dict(
        asset=Sdf.AssetPath(str(results / "declared.nc")),
        format="CF",
        field="t2m",
        coordinateDomain="reference",
    ).items():
        p.GetAttribute("data:" + key).Set(value)
    x, y, values = temperature(p)
    assert values.size == report["measurements"]["declared_cf_values"]
    f, ax = plt.subplots(figsize=(10, 5.6), layout="constrained")
    plt.rcParams.update({"font.family": "Arial"})
    image = ax.pcolormesh(x, y, values, cmap="inferno", shading="nearest")
    ax.set_xlabel("Longitude (degrees)", fontsize=17)
    ax.set_ylabel("Latitude (degrees)", fontsize=17)
    ax.set_yticks([-90, -45, 0, 45, 90])
    ax.tick_params(labelsize=15)
    cb = f.colorbar(image, ax=ax)
    cb.set_label("Synthetic value", fontsize=17)
    cb.ax.tick_params(labelsize=15)
    f.savefig(output / "temperature.png", dpi=145)
    plt.close(f)
    return dict(
        samples=int(values.size),
        minimum=float(values.min()),
        maximum=float(values.max()),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for key in ("results", "build", "output"):
        parser.add_argument("--" + key, required=True, type=Path)
    config = parser.parse_args()
    results, build, output = [
        path.resolve() for path in (config.results, config.build, config.output)
    ]
    output.mkdir(parents=True, exist_ok=True)
    report = json.loads((results / "results.json").read_text())
    facts = dict(
        tower=tower(results, build, output, report),
        temperature=field(results, output, report),
    )
    (output / "figures.json").write_bytes((json.dumps(facts, indent=2) + "\n").encode())
    print(facts)
