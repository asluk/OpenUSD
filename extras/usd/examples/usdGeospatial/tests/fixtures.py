# Copyright 2026 NVIDIA CORPORATION & AFFILIATES
# Licensed under the terms of the OpenUSD LICENSE.txt file.
"""Generate authored stages afresh from a public model supplied by the caller."""
import argparse
from pathlib import Path
from pxr import Gf, Sdf, Usd, UsdGeom, Vt
import numpy as np
from pyproj import CRS, Transformer
from reader.metadata import normalize
from reader.placement import tangent

PARIS = (2.2945, 48.8584, 33)
WKT = normalize(CRS.from_epsg(4979).to_wkt())


def make_stage(file, position):
    stage = Usd.Stage.CreateNew(str(file))
    UsdGeom.SetStageMetersPerUnit(stage, 1)
    UsdGeom.SetStageUpAxis(stage, "Z")
    definition = stage.DefinePrim("/Library/WGS84", "CoordinateReferenceSystem")
    definition.CreateAttribute(
        "crs:wkt", Sdf.ValueTypeNames.Token, False, Sdf.VariabilityUniform
    ).Set(WKT)
    anchor = UsdGeom.Xform.Define(stage, "/Model").GetPrim()
    anchor.GetReferences().AddInternalReference(definition.GetPath())
    anchor.ApplyAPI("GeospatialCRSBindingAPI")
    anchor.GetAttribute("crs:position").Set(Gf.Vec3d(*position))
    stage.SetDefaultPrim(anchor)
    return stage, anchor


def mesh(stage, path, pts, faces):
    m = UsdGeom.Mesh.Define(stage, path)
    m.CreatePointsAttr(pts)
    m.CreateFaceVertexCountsAttr([len(f) for f in faces])
    m.CreateFaceVertexIndicesAttr([i for face in faces for i in face])
    m.CreateSubdivisionSchemeAttr("none")
    return m


def generate(folder, tower):
    folder.mkdir(parents=True, exist_ok=True)
    stage, anchor = make_stage(folder / "control.usda", (0, 0, 0))
    mesh(stage, "/Model/Control", [(0, 10, 0), (1, 10, 0), (0, 10, 1)], [[0, 1, 2]])
    stage.GetRootLayer().Save()
    stage, anchor = make_stage(folder / "paris.usda", PARIS)
    asset = UsdGeom.Xform.Define(stage, "/Model/Asset")
    asset.GetPrim().GetReferences().AddReference(
        str(tower.resolve()).replace("\\", "/")
    )
    # Writer explicitly sets a Y-to-Z conversion and a demonstration scale:
    # the 300 numeric units of tower height occupy 300 metres in this fixture.
    asset.AddRotateXOp(opSuffix="toZ").Set(90)
    basis = tangent(*PARIS[:2])

    def cart(e, n, u):
        return Gf.Vec3d(*(np.array([e, n, u]) @ basis))

    camera = UsdGeom.Camera.Define(stage, "/View/Camera")
    camera.CreateClippingRangeAttr((0.1, 5000))
    camera.CreateFocalLengthAttr(38)
    camera.CreateHorizontalApertureAttr(36)
    camera.CreateVerticalApertureAttr(23)
    camera.AddTransformOp().Set(
        Gf.Matrix4d()
        .SetLookAt(cart(285, -570, 265), cart(35, 0, 135), cart(0, 0, 1))
        .GetInverse()
    )
    # Static site context in the chosen output chart, visible to every renderer.
    ground = mesh(
        stage,
        "/Site/Ground",
        [
            cart(e, n, -2)
            for e, n in [(-500, -350), (500, -350), (500, 350), (-500, 350)]
        ],
        [[0, 1, 2, 3]],
    )
    ground.CreateDisplayColorAttr([(0.24, 0.33, 0.35)])
    for i, e in enumerate([-100, 0, 100, 200]):
        mark = mesh(
            stage,
            "/Site/Line" + str(i),
            [
                cart(x, y, -1)
                for x, y in [(e - 1, -200), (e + 1, -200), (e + 1, 250), (e - 1, 250)]
            ],
            [[0, 1, 2, 3]],
        )
        mark.CreateDisplayColorAttr([(0.88, 0.78, 0.50)])
    stage.GetRootLayer().Save()
    edit = Usd.Stage.CreateNew(str(folder / "paris-east.usda"))
    edit.GetRootLayer().subLayerPaths = ["paris.usda"]
    UsdGeom.SetStageMetersPerUnit(edit, UsdGeom.GetStageMetersPerUnit(stage))
    UsdGeom.SetStageUpAxis(edit, UsdGeom.GetStageUpAxis(stage))
    edit.SetDefaultPrim(edit.GetPrimAtPath("/Model"))
    UsdGeom.Xformable(edit.GetPrimAtPath("/Model")).AddTranslateOp().Set(
        Gf.Vec3d(80, 0, 0)
    )
    edit.GetRootLayer().Save()
    first = next(
        p.GetPath()
        for p in stage.Traverse()
        if p.IsA(UsdGeom.Mesh) and p.GetPath().HasPrefix(anchor.GetPath())
    )
    (folder / "mesh.txt").write_text(str(first))
    origin = Transformer.from_crs(4979, 4978, always_xy=True).transform(*PARIS)
    (folder / "origin.txt").write_text(" ".join(map(str, origin)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("tower", type=Path)
    generate(**vars(parser.parse_args()))
