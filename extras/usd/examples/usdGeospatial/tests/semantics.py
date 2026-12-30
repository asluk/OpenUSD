# Copyright 2026 NVIDIA Corporation
# Licensed under the terms in LICENSE.txt at https://openusd.org/license.

import numpy as np
from pxr import Usd, UsdGeom, UsdProfiles
from author import project, publish, model, mesh
from reader import BIND, CAP, PROFILE, resolve, dependency, normal, apply, convert
from city import errors


def checks(out, native):
    assert (
        normal('PARAMETER [ "a  ""B""" , +1.20E-2 ]') == 'PARAMETER["a  ""B""",0.012]'
    )
    r = UsdProfiles.ProfileRegistry
    assert PROFILE in r.GetAllProfiles()
    for key in (BIND, "GeospatialDataSource"):
        assert CAP in r.GetSchemaImpliedCapabilities(
            Usd.SchemaRegistry.GetTypeFromSchemaTypeName(key)
        )
    assembly = Usd.Stage.CreateInMemory(load=Usd.Stage.LoadNone)
    entry = UsdGeom.Xform.Define(assembly, "/Assembly").GetPrim()
    assembly.SetDefaultPrim(entry)
    payload = assembly.DefinePrim("/Assembly/Asset")
    payload.GetPayloads().AddPayload("./control.usda")
    assert dependency(entry) == "unknown"
    publish(entry, True)
    file = out / "assembly.usda"
    assembly.GetRootLayer().Export(str(file))
    cold = Usd.Stage.Open(str(file), load=Usd.Stage.LoadNone)
    assert dependency(cold.GetDefaultPrim()) == "required"
    assert not cold.GetPrimAtPath("/Assembly/Asset").IsLoaded()
    cold.Load()
    assert cold.GetPrimAtPath("/Assembly/Asset/Needle").IsValid()
    empty = Usd.Stage.CreateInMemory()
    root = UsdGeom.Xform.Define(empty, "/Empty").GetPrim()
    publish(root, False)
    assert dependency(root) == "none"

    s, a = project((0.0, 0.0, 0.0))
    a.GetAttribute("crs:orientation").Set((90, 0, 0))
    a.GetAttribute("xformOp:translate").Set((20, 0, 0))
    pts = [[0, 0, 0], [1, 0, 0], [0, 1, 0]]
    for name, reset in [("Inherit", False), ("Reset", True)]:
        x = mesh(s, "/Site/" + name, pts, [[0, 1, 2]])
        x.AddTranslateOp().Set((0, 3, 0))
        x.SetResetXformStack(reset)
    model(s, "/Site/Independent", (0.0, 0.0, 5.0), s.GetPrimAtPath("/Library"))
    mesh(s, "/Site/Independent/Shape", pts, [[0, 1, 2]])
    origin = np.array([6378137.0, 0, 0])
    file = out / "nested.usda"
    s.GetRootLayer().Export(str(file))
    downstream = native(file, origin)[0][0]
    for name, expected in [
        ("Inherit", [0, 23, 0]),
        ("Reset", [0, 3, 0]),
        ("Independent/Shape", [5, 0, 0]),
    ]:
        path = "/Site/" + name
        answer = resolve(s.GetPrimAtPath(path), pts, 4978)[0] - origin
        assert np.linalg.norm(answer - expected) < 0.001
        assert np.linalg.norm(np.array(downstream[path][0]) - expected) < 0.001, (
            downstream
        )
    # Core composes the prototype's product before the per-instance offset.
    pi = UsdGeom.PointInstancer.Define(s, "/Site/Trees")
    proto = UsdGeom.Xform.Define(s, "/Site/Trees/Tree")
    proto.AddTranslateOp().Set((0, 1, 0))
    pi.CreatePrototypesRel().SetTargets([proto.GetPath()])
    pi.CreatePositionsAttr([(0, 2, 0), (0, 8, 0)])
    pi.CreateProtoIndicesAttr([0, 0])
    pi.CreateIdsAttr([10, 11])
    pi.CreateInvisibleIdsAttr([11])
    t = Usd.TimeCode.Default()
    mats = pi.ComputeInstanceTransformsAtTime(t, t)
    assert len(mats) == 1
    local = apply(np.zeros((1, 3)), np.array(mats[0]))
    assert (
        np.linalg.norm(resolve(pi.GetPrim(), local, 4978)[0] - origin - [0, 23, 0])
        < 0.001
    )
    a.GetAttribute("crs:position").Block()
    try:
        resolve(a, pts, 4978)
    except ValueError:
        pass
    else:
        raise AssertionError("Blocked position")
    return dict(
        profiles=["required while unloaded", "unknown", "none"],
        child_east_m=23,
        reset_east_m=3,
        independent_up_m=5,
        visible_instances=1,
    )


def heights():
    import warnings
    from reader import height_info

    stage, anchor = project((5.0, 52.0, 4.0), 4326)
    before = stage.GetRootLayer().ExportToString()
    with warnings.catch_warnings(record=True) as notes:
        warnings.simplefilter("always")
        answer = resolve(anchor, [[0, 0, 0]], 4979)
    assert any("3855" in str(n.message) for n in notes)
    assert 35 < answer[0, 2] < 60
    assert before == stage.GetRootLayer().ExportToString()
    cases = {str(c): height_info(c) for c in (4326, 4979, 7415, 4978)}
    assert cases["4326"]["heightReferenceSource"] == "assumed"
    assert cases["7415"]["heightReferenceSource"] == "declared"
    assert cases["4978"]["heightModel"] == "none"
    assert cases["4978"]["heightUnit"] == "metre"
    assert cases["4978"]["heightReference"] is None
    return cases


def tower(config, native):
    from reader import basis

    # Illustrative location and ellipsoidal height selected by this author.
    llh = (2.2945, 48.8584, 80.0)
    origin = convert(4979, 4978, llh)[0]
    s, a = project(llh)
    asset = UsdGeom.Xform.Define(s, "/Site/Tower")
    asset.GetPrim().GetReferences().AddReference(str(config.tower.resolve()))
    asset.AddRotateXOp(opSuffix="conform").Set(90)
    asset.AddScaleOp(opSuffix="conform").Set((0.01, 0.01, 0.01))
    counts = []
    base = None
    for shift in (0.0, 20.0):
        a.GetAttribute("xformOp:translate").Set((shift, 0, 0))
        file = config.out / f"tower{int(shift)}.usda"
        s.GetRootLayer().Export(str(file))
        meshes = native(file, origin)[0][0]
        actual, expected = [], []
        for path, points in sorted(meshes.items()):
            prim = s.GetPrimAtPath(path)
            data = UsdGeom.Mesh(prim).GetPointsAttr().Get()
            actual.extend(points)
            expected.extend(resolve(prim, data, 4978) - origin)
        actual = np.array(actual)
        if shift:
            errors(actual, base + 20 * basis(*llh[:2])[0])
        else:
            base = actual
        counts.append(errors(actual, np.array(expected)))
    return dict(meshes=len(meshes), points=len(actual), cases=counts)
