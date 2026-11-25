# Copyright 2026 NVIDIA CORPORATION & AFFILIATES
# Licensed under the terms of the OpenUSD LICENSE.txt file.
"""Render the authored-stage pair in one fixed camera and also render a bake."""
import os
from pathlib import Path
from pxr import Usd, UsdGeom, Sdf, Gf
from native import run


def render(folder, recorder, plugin):
    env = {
        **os.environ,
        "USD_GEOSPATIAL_ECEF_ORIGIN": (folder / "origin.txt").read_text(),
    }
    for name in ("paris", "paris-east"):
        out = run(
            [
                str(recorder),
                str(folder / (name + ".usda")),
                str(folder / (name + ".png")),
                str(plugin),
            ],
            env=env,
        )
        print(name, out.stdout.strip())
    # An explicit bake of the published synthetic tank leaves mesh detail in local coordinates.
    # This view shares the authored site's camera and ground; the model is a separate Cartesian copy.
    from reader.export import export_mesh
    from reader.placement import ECEF
    import numpy as np

    source = Usd.Stage.Open(str(folder / "paris.usda"))
    p = source.GetPrimAtPath((folder / "mesh.txt").read_text())
    base = Gf.Vec3d(*np.fromstring(env["USD_GEOSPATIAL_ECEF_ORIGIN"], sep=" "))
    export_mesh(p, folder / "one-mesh-bake.usda", base, [])
    result = Usd.Stage.Open(str(folder / "one-mesh-bake.usda"))
    xf = UsdGeom.XformCache().GetLocalToWorldTransform(
        result.GetPrimAtPath("/Cartesian/Origin/Model")
    )
    assert np.isfinite(xf).all()
    return str(p.GetPath())
