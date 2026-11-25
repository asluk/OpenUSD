# Copyright 2026 NVIDIA CORPORATION & AFFILIATES
# Licensed under the terms of the OpenUSD LICENSE.txt file.
from pathlib import Path
import subprocess
import numpy as np
from pxr import Gf, Usd, UsdGeom, UsdProfiles
from pyproj import CRS
from fixtures import WKT
from native import run
from reader.metadata import normalize
from reader.placement import height_model, resolve, ECEF


def evaluate(folder, probe):
    stage = Usd.Stage.Open(str(folder / "control.usda"))
    stage.SetEditTarget(stage.GetSessionLayer())
    anchor = stage.GetDefaultPrim()
    mesh = stage.GetPrimAtPath("/Model/Control")
    quoted = WKT.replace('WGS 84"', 'WGS  84"', 1)
    spaced = WKT.replace("6378137", "+6378137.000000").replace("[", "[  ")
    assert (
        normalize(spaced) == WKT and normalize(WKT) == WKT and normalize(quoted) != WKT
    )
    assert height_model(CRS.from_epsg(4326))["heightReferenceSource"] == "assumed"
    assert height_model(CRS.from_epsg(4979))["heightModel"] == "ellipsoidal"
    assert height_model(ECEF)["heightModel"] == "none"
    default = resolve(mesh, (0, 0, 0))
    assert np.linalg.norm(default) < 1e-8
    # The render path must suppress an invalid model and make its failure observable.
    invalid = Usd.Stage.CreateNew(str(folder / "invalid.usda"))
    invalid.GetRootLayer().subLayerPaths = ["control.usda"]
    UsdGeom.SetStageUpAxis(invalid, "Z")
    UsdGeom.SetStageMetersPerUnit(invalid, 1)
    invalid.GetPrimAtPath("/Model").GetAttribute("crs:position").Block()
    invalid.GetRootLayer().Save()
    try:
        run(
            [
                str(probe),
                str(folder / "invalid.usda"),
                "/Model",
                "/Model/Control",
                "--read",
            ]
        )
    except subprocess.CalledProcessError as e:
        if e.returncode != 6 or "placement vector" not in e.stderr:
            raise
    else:
        raise AssertionError("A blocked placement was displayed as successful")
    return dict(
        wkt_fixed_point=True,
        quoted_whitespace_preserved=True,
        blocked_native_result="hidden with diagnostic; query failed",
        selected_default="geographic coordinate tuple",
        height_sources=["declared", "assumed"],
    )
