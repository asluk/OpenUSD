# Copyright 2026 NVIDIA CORPORATION & AFFILIATES
# Licensed under the terms of the OpenUSD LICENSE.txt file.
"""Reread a static Cartesian export using an ordinary Storm process."""
import os
from pathlib import Path
import numpy as np
from PIL import Image
from pxr import Gf, Sdf, Usd, UsdGeom, UsdProfiles
from reader.placement import ECEF
from reader.queries import affine_chart
from reader.metadata import normalize, PROFILE
from native import run


def verify(folder, recorder, empty_plugins):
    source = Usd.Stage.Open(str(folder / "paris.usda"))
    flat = source.Flatten()
    base = Gf.Vec3d(*np.fromstring((folder / "origin.txt").read_text(), sep=" "))
    baked = Usd.Stage.CreateNew(str(folder / "cartesian-tank.usda"))
    UsdGeom.SetStageUpAxis(baked, "Z")
    UsdGeom.SetStageMetersPerUnit(baked, 1)
    context = baked.DefinePrim("/Cartesian", "CoordinateReferenceSystem")
    context.GetAttribute("crs:wkt").Set(normalize(ECEF.to_wkt()))
    baked.SetDefaultPrim(context)
    claim = UsdProfiles.ClaimsAPI.Apply(context)
    claim.SetCapabilityUsages({})
    claim.SetProfileCompatible(PROFILE)
    zero = UsdGeom.Xform.Define(baked, "/Cartesian/Origin")
    zero.AddTranslateOp(UsdGeom.XformOp.PrecisionDouble).Set(base)
    count = 0
    for prim in source.Traverse():
        if not prim.IsA(UsdGeom.Mesh) or not prim.GetPath().HasPrefix("/Model"):
            continue
        # This public fixture has unique named leaf meshes and no material network.
        path = zero.GetPath().AppendChild(prim.GetName())
        if baked.GetPrimAtPath(path):
            raise ValueError("Duplicate mesh name")
        Sdf.CopySpec(flat, prim.GetPath(), baked.GetRootLayer(), path)
        out = UsdGeom.Xformable(baked.GetPrimAtPath(path))
        out.ClearXformOpOrder()
        m = affine_chart(prim, Usd.TimeCode.Default())
        m.SetTranslateOnly(m.ExtractTranslation() - base)
        out.AddTransformOp(opSuffix="cartesian").Set(m)
        count += 1
    baked.GetRootLayer().Save()
    view = Usd.Stage.CreateNew(str(folder / "ordinary-view.usda"))
    UsdGeom.SetStageUpAxis(view, "Z")
    UsdGeom.SetStageMetersPerUnit(view, 1)
    outer = UsdGeom.Xform.Define(view, "/ReviewChart")
    outer.AddTranslateOp(UsdGeom.XformOp.PrecisionDouble).Set(-base)
    view.DefinePrim("/ReviewChart/Tank").GetReferences().AddReference(
        "cartesian-tank.usda"
    )
    for path in ("/View", "/Site"):
        Sdf.CopySpec(flat, path, view.GetRootLayer(), path)
    view.GetRootLayer().Save()
    empty_plugins.mkdir(exist_ok=True)
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in ("PXR_PLUGINPATH_NAME", "USD_GEOSPATIAL_ECEF_ORIGIN")
    }
    run(
        [
            str(recorder),
            str(folder / "ordinary-view.usda"),
            str(folder / "ordinary.png"),
            str(empty_plugins),
        ],
        env=env,
    )
    a, b = [
        np.asarray(Image.open(folder / name).convert("RGB"), dtype=float)
        for name in ("paris.png", "ordinary.png")
    ]
    err = np.abs(a - b)
    return {
        "exported_meshes": count,
        "mean_channel_difference_8bit": float(err.mean()),
        "pixels_different": int(np.any(err != 0, axis=2).sum()),
        "total_pixels": a.shape[0] * a.shape[1],
    }
