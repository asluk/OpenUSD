# Copyright 2026 NVIDIA CORPORATION & AFFILIATES
# Licensed under the terms of the OpenUSD LICENSE.txt file.
import numpy as np
from pxr import Usd, UsdGeom, Sdf
from reader.placement import scene_point


def verify(folder):
    clip = Usd.Stage.CreateNew(str(folder / "attitude-clip.usda"))
    prim = clip.DefinePrim("/Pose", "Xform")
    angles = prim.CreateAttribute("crs:orientation", Sdf.ValueTypeNames.Double3)
    angles.Set((0, 0, 0), 0)
    angles.Set((90, 0, 0), 2)
    clip.GetRootLayer().Save()
    s = Usd.Stage.CreateNew(str(folder / "clip-publication.usda"))
    s.GetRootLayer().subLayerPaths = ["control.usda"]
    UsdGeom.SetStageMetersPerUnit(s, 1)
    UsdGeom.SetStageUpAxis(s, "Z")
    api = Usd.ClipsAPI(s.GetPrimAtPath("/Model"))
    api.SetClipAssetPaths([Sdf.AssetPath("attitude-clip.usda")])
    api.SetClipPrimPath("/Pose")
    api.SetClipActive([(0, 0)])
    api.SetClipTimes([(0, 0), (2, 2)])
    s.GetRootLayer().Save()
    assembly = Usd.Stage.CreateInMemory()
    UsdGeom.SetStageMetersPerUnit(assembly, 1)
    UsdGeom.SetStageUpAxis(assembly, "Z")
    copy = assembly.DefinePrim("/R", "Xform")
    copy.GetReferences().AddReference(
        str(folder / "clip-publication.usda"), "/Model", Sdf.LayerOffset(10, 2)
    )
    leaf = assembly.GetPrimAtPath("/R/Control")
    expected = np.array([0, np.sqrt(50), np.sqrt(50)])
    point = scene_point(leaf, (0, 10, 0), np.array([6378137, 0, 0]), Usd.TimeCode(12))
    assert np.linalg.norm(point - expected) < 1e-5
    return {"stage_time": 12, "clip_time": 1, "geocentric_offset_m": point.tolist()}
