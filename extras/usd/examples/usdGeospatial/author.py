# Copyright 2026 NVIDIA Corporation
# Licensed under the terms in LICENSE.txt at https://openusd.org/license.

"""Fixture authoring. The importer supplies physical lengths and CRS inputs."""

import numpy as np
from pxr import Usd, UsdGeom, UsdProfiles, Gf, Vt
from pyproj import CRS
from reader import BIND, PROFILE, CAP, normal


def publish(root, required):
    claims = UsdProfiles.ClaimsAPI.Apply(root)
    claims.SetCapabilityUsages({CAP: "hard"} if required else {})
    claims.SetProfileCompatible(PROFILE)


def definition(stage, name, crs):
    root = stage.DefinePrim(name, "CoordinateReferenceSystem")
    root.GetAttribute("crs:wkt").Set(normal(CRS(crs).to_wkt()))
    return root


def model(stage, path, position, library):
    x = UsdGeom.Xform.Define(stage, path)
    p = x.GetPrim()
    p.GetReferences().AddInternalReference(library.GetPath())
    assert p.ApplyAPI(BIND)
    p.GetAttribute("crs:position").Set(Gf.Vec3d(*position))
    x.AddTranslateOp().Set(Gf.Vec3d(0))
    return p


def project(position, crs=4979):
    stage = Usd.Stage.CreateInMemory()
    UsdGeom.SetStageUpAxis(stage, "Z")
    UsdGeom.SetStageMetersPerUnit(stage, 1)
    anchor = model(stage, "/Site", position, definition(stage, "/Library", crs))
    stage.SetDefaultPrim(anchor)
    publish(anchor, True)
    return stage, anchor


def mesh(stage, path, points, triangles, colors=None):
    shape = UsdGeom.Mesh.Define(stage, path)
    shape.CreateSubdivisionSchemeAttr("none")
    shape.CreateDoubleSidedAttr(True)
    shape.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(np.asarray(points, np.float32)))
    shape.CreateFaceVertexCountsAttr([3] * len(triangles))
    shape.CreateFaceVertexIndicesAttr(
        Vt.IntArray.FromNumpy(np.asarray(triangles, np.int32).ravel())
    )
    if colors is not None:
        pv = shape.CreateDisplayColorPrimvar(UsdGeom.Tokens.uniform)
        pv.Set(Vt.Vec3fArray.FromNumpy(np.array(colors, np.float32)))
    return shape


def camera(stage, axes):
    cam = UsdGeom.Camera.Define(stage, "/Camera")
    cam.CreateProjectionAttr("orthographic")
    cam.CreateHorizontalApertureAttr(7600.0)
    cam.CreateVerticalApertureAttr(4600.0)
    cam.CreateClippingRangeAttr(Gf.Vec2f(1, 3000))
    eye = Gf.Vec3d(*(np.array([0, -640, 680]) @ axes))
    cam.MakeMatrixXform().Set(
        Gf.Matrix4d()
        .SetLookAt(
            eye + 35.0 * Gf.Vec3d(*axes[2]),
            35.0 * Gf.Vec3d(*axes[2]),
            Gf.Vec3d(*axes[2]),
        )
        .GetInverse()
    )
    # Stationary survey marks at 50 metre intervals give the edit scale.
    grid = UsdGeom.BasisCurves.Define(stage, "/Survey")
    grid.CreateTypeAttr("linear")
    pts = [
        [a, b, -8]
        for offset in range(-300, 301, 50)
        for a, b in [(offset, -300), (offset, 300), (-300, offset), (300, offset)]
    ]
    grid.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(np.array(pts @ axes, np.float32)))
    grid.CreateCurveVertexCountsAttr([2] * (len(pts) // 2))
    grid.CreateWidthsAttr([0.65])
    grid.SetWidthsInterpolation("constant")
    grid.CreateDisplayColorAttr([(0.4, 0.53, 0.65)])
