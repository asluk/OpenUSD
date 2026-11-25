# Copyright 2026 NVIDIA CORPORATION & AFFILIATES
# Licensed under the terms of the OpenUSD LICENSE.txt file.
"""Optional headless application sink. Run inside Kit using --exec."""
import json, os, traceback
from pathlib import Path
import omni.kit.app
import omni.usd
from pxr import Gf, Usd, UsdGeom


def readback():
    ctx = omni.usd.get_context()
    if not ctx.open_stage(os.environ["GEOSPATIAL_BAKED_STAGE"]):
        raise RuntimeError("Application could not open the ordinary stage")
    stage = ctx.get_stage()
    prim = stage.GetPrimAtPath("/Cartesian/Origin/Model")
    mesh = UsdGeom.Mesh(prim)
    point = mesh.GetPointsAttr().Get()[0]
    observed = []
    for t in (0, 2):
        xform = UsdGeom.XformCache(Usd.TimeCode(t)).GetLocalToWorldTransform(prim)
        observed.append(list(xform.Transform(Gf.Vec3d(point))))
    return {
        "prim": str(prim.GetPath()),
        "times": [0, 2],
        "geocentric_m": observed,
        "application": "Ordinary Cartesian export read through omni.usd stage context",
    }


try:
    data = readback()
except Exception:
    data = {"error": traceback.format_exc()}
Path(os.environ["GEOSPATIAL_READBACK_JSON"]).write_text(json.dumps(data))
omni.kit.app.get_app().post_quit(1 if "error" in data else 0)
