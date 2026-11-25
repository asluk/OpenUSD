# Copyright 2026 NVIDIA CORPORATION & AFFILIATES
# Licensed under the terms of the OpenUSD LICENSE.txt file.
"""Explicit Cartesian export of a selected mesh over requested sample times."""
from pxr import Gf, Sdf, Usd, UsdGeom, UsdProfiles
from reader.metadata import normalize, PROFILE
from reader.placement import ECEF
from reader.queries import affine_chart


def export_mesh(prim, destination, origin, times):
    source = prim.GetStage()
    if (
        UsdGeom.GetStageUpAxis(source) != "Z"
        or UsdGeom.GetStageMetersPerUnit(source) != 1
    ):
        raise ValueError("Exporter currently requires a Z-up metre stage")
    out = Usd.Stage.CreateNew(str(destination))
    UsdGeom.SetStageMetersPerUnit(out, 1)
    UsdGeom.SetStageUpAxis(out, "Z")
    out.SetTimeCodesPerSecond(source.GetTimeCodesPerSecond())
    if times:
        out.SetStartTimeCode(min(times))
        out.SetEndTimeCode(max(times))
    context = out.DefinePrim("/Cartesian", "CoordinateReferenceSystem")
    context.GetAttribute("crs:wkt").Set(normalize(ECEF.to_wkt()))
    out.SetDefaultPrim(context)
    claims = UsdProfiles.ClaimsAPI.Apply(context)
    claims.SetCapabilityUsages({})
    claims.SetProfileCompatible(PROFILE)
    base = UsdGeom.Xform.Define(out, "/Cartesian/Origin")
    base.AddTranslateOp(UsdGeom.XformOp.PrecisionDouble).Set(origin)
    path = base.GetPath().AppendChild("Model")
    Sdf.CopySpec(source.Flatten(), prim.GetPath(), out.GetRootLayer(), path)
    mesh = out.GetPrimAtPath(path)
    if not mesh.IsA(UsdGeom.Mesh) or mesh.GetChildren():
        raise ValueError("Exporter accepts one leaf mesh")
    for prop in list(mesh.GetProperties()):
        if prop.GetName().startswith(("crs:", "xformOp:")):
            mesh.RemoveProperty(prop.GetName())
    mesh.RemoveAPI("GeospatialCRSBindingAPI")
    xf = UsdGeom.Xformable(mesh)
    xf.ClearXformOpOrder()
    op = xf.AddTransformOp()
    for t in [Usd.TimeCode.Default(), *map(Usd.TimeCode, times)]:
        transform = affine_chart(prim, t)
        transform.SetTranslateOnly(transform.ExtractTranslation() - origin)
        op.Set(transform, t)
    out.GetRootLayer().Save()
    return path
