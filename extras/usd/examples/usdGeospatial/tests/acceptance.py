# Copyright 2026 NVIDIA CORPORATION & AFFILIATES
# Licensed under the terms of the OpenUSD LICENSE.txt file.
"""Evaluate public analytic cases and optional original provider datasets."""
import argparse, hashlib, json, os, sys
from pathlib import Path
import numpy as np
from netCDF4 import Dataset
from pyproj import CRS, __proj_version__
from pxr import Gf, Sdf, Usd, UsdGeom, UsdProfiles, Vt
from fixtures import PARIS, WKT, make_stage, mesh
from native import run
from providers import compare
from reader.export import export_mesh
from reader.measurements import cf_samples, railway_vertices
from reader.metadata import CAPABILITY, PROFILE, dependency, normalize
from reader.placement import ECEF, GEO, convert, resolve, scene_point
from reader.queries import independent_instance, relative_origins

ZERO = np.array([6378137.0, 0, 0])


def expect_failure(fn, fragment):
    try:
        fn()
    except (ValueError, RuntimeError) as exc:
        if fragment not in str(exc):
            raise
        return str(exc)
    raise AssertionError("Expected failure: " + fragment)


def near(actual, want, tol=1e-5):
    err = float(np.linalg.norm(np.array(actual) - want))
    if err > tol or not np.isfinite(err):
        raise AssertionError(f"{actual} differs from {want} by {err}, tolerance {tol}")
    return err


def compare_plugin(folder, binary, case, path, origin):
    file = folder / (case + ".usda")
    checksum = lambda: hashlib.sha256(file.read_bytes()).hexdigest()
    before = checksum()
    stage = Usd.Stage.Open(str(file))
    stage.SetEditTarget(stage.GetSessionLayer())
    prim = stage.GetPrimAtPath(path)
    point = UsdGeom.Mesh(prim).GetPointsAttr().Get()[0]
    anchor = stage.GetPrimAtPath("/Model")
    source = anchor.GetAttribute("crs:position").Get()
    values = [scene_point(prim, point, origin)]
    anchor.GetAttribute("crs:orientation").Set((90, 0, 0))
    values.append(scene_point(prim, point, origin))
    UsdGeom.Xformable(anchor).AddTranslateOp().Set((20, 0, 0))
    values.append(scene_point(prim, point, origin))
    if case == "control":
        attr = anchor.GetAttribute("crs:orientation")
        attr.Set((350, 0, 0), 0)
        attr.Set((10, 0, 0), 2)
        values.append(scene_point(prim, point, origin, Usd.TimeCode(1)))
        UsdGeom.Xformable(prim).SetResetXformStack(True)
        values.append(scene_point(prim, point, origin, Usd.TimeCode(1)))
    result = run(
        [str(binary), str(file), "/Model", path],
        env={**os.environ, "USD_GEOSPATIAL_ECEF_ORIGIN": " ".join(map(str, origin))},
    )
    rows = []
    for idx, line in enumerate(result.stdout.splitlines()):
        if "," not in line:
            continue
        label, x, y, z, dirty = line.split(",")
        hydra = list(map(float, (x, y, z)))
        err = near(hydra, values[idx], 1e-5 if case == "control" else 1e-3)
        if case == "control":
            near(
                hydra,
                [(0, 0, 10), (0, 10, 0), (0, 30, 0), (0, 20, 10), (0, 0, 10)][idx],
            )
        if idx:
            assert int(dirty) > 0
        rows.append(
            dict(
                state=label,
                python=values[idx].tolist(),
                hydra=hydra,
                residual_m=err,
                xform_notices=int(dirty),
            )
        )
    assert (
        len(rows) == len(values)
        and checksum() == before
        and source == anchor.GetAttribute("crs:position").Get()
    )
    assert point == UsdGeom.Mesh(prim).GetPointsAttr().Get()[0]
    return rows


def temporal_and_composition(folder):
    s = Usd.Stage.Open(str(folder / "control.usda"))
    s.SetEditTarget(s.GetSessionLayer())
    anchor = s.GetDefaultPrim()
    leaf = s.GetPrimAtPath("/Model/Control")
    pose = anchor.GetAttribute("crs:orientation")
    pose.Set((350, 0, 0), 0)
    pose.Set((10, 0, 0), 2)
    near(scene_point(leaf, (0, 10, 0), ZERO, Usd.TimeCode(1)), (0, 0, 10))
    pose.Set((0, 0, 0), 0)
    pose.Set((180, 0, 0), 2)
    ambiguous = expect_failure(
        lambda: resolve(leaf, (0, 10, 0), ECEF, Usd.TimeCode(1)),
        "Ambiguous orientation",
    )
    s.SetInterpolationType(Usd.InterpolationTypeHeld)
    near(scene_point(leaf, (0, 10, 0), ZERO, Usd.TimeCode(1)), (0, 0, 10))
    pose.Set((90, 0, 0))
    UsdGeom.Xformable(leaf).AddTranslateOp().Set((0, 5, 0))
    UsdGeom.Xformable(anchor).AddTranslateOp().Set((20, 0, 0))
    near(scene_point(leaf, (0, 10, 0), ZERO), (0, 35, 0))
    UsdGeom.Xformable(leaf).SetResetXformStack(True)
    near(scene_point(leaf, (0, 10, 0), ZERO), (0, 15, 0))
    # Same geographic binding on child introduces a second absolute origin.
    leaf.ApplyAPI("GeospatialCRSBindingAPI")
    leaf.GetReferences().AddInternalReference("/Library/WGS84")
    leaf.GetAttribute("crs:position").Set((0, 0, 0))
    near(scene_point(leaf, (0, 0, 0), ZERO), (0, 0, 5))
    leaf.GetAttribute("crs:position").Block()
    missing = expect_failure(lambda: resolve(leaf, (0, 0, 0)), "Unavailable placement")
    # Recompose the original stage as a native instance.
    ns = Usd.Stage.CreateInMemory()
    UsdGeom.SetStageMetersPerUnit(ns, 1)
    UsdGeom.SetStageUpAxis(ns, "Z")
    ref = ns.DefinePrim("/Placed", "Xform")
    ref.GetReferences().AddReference(str(folder / "control.usda"), "/Model")
    ref.SetInstanceable(True)
    proxy = ns.GetPrimAtPath("/Placed/Control")
    assert proxy.IsInstanceProxy()
    near(scene_point(proxy, (0, 10, 0), ZERO), (0, 0, 10))
    return dict(
        shortest_arc=True,
        held=True,
        ambiguous=ambiguous,
        blocked=missing,
        native_instance=True,
        reset=True,
        nested_same_crs=True,
    )


def instances(folder):
    stage = Usd.Stage.Open(str(folder / "control.usda"))
    stage.SetEditTarget(stage.GetSessionLayer())
    proto = UsdGeom.Xform.Define(stage, "/Library/Prototype").GetPrim()
    proto.GetReferences().AddInternalReference("/Library/WGS84")
    proto.ApplyAPI("GeospatialCRSBindingAPI")
    proto.GetAttribute("crs:position").Set((0, 0, 10))
    inst = UsdGeom.PointInstancer.Define(stage, "/Model/Particles")
    inst.GetPrototypesRel().SetTargets([proto.GetPath()])
    inst.CreateProtoIndicesAttr([0, 0])
    inst.CreatePositionsAttr([(0, 0, 0), (0, 5, 0)])
    for idx, expected in enumerate([(10, 0, 0), (10, 0, 5)]):
        near(
            np.array(
                independent_instance(
                    inst, idx, proto, (0, 0, 0), Usd.TimeCode.Default()
                )
            )
            - ZERO,
            expected,
        )
    return {"identity_preserves_independent_origin": True, "local_instance_offset_m": 5}


def profiles(folder):
    file = folder / "publication.usda"
    s = Usd.Stage.CreateNew(str(file))
    root = s.DefinePrim("/Published", "Xform")
    s.SetDefaultPrim(root)
    attrs = UsdProfiles.ClaimsAPI.Apply(root)
    assert dependency(root) == "unknown"
    attrs.SetCapabilityUsages({})
    attrs.SetProfileCompatible(PROFILE)
    assert dependency(root) == "known-none"
    attrs.SetCapabilityUsage(CAPABILITY, "hard")
    s.DefinePrim("/Published/Content").GetPayloads().AddPayload(
        str(folder / "control.usda"), "/Model"
    )
    s.GetRootLayer().Save()
    cold = Usd.Stage.Open(str(file), load=Usd.Stage.LoadNone)
    assert not cold.GetPrimAtPath("/Published/Content").IsLoaded()
    claims = UsdProfiles.ClaimsAPI(cold.GetDefaultPrim())
    assert (
        claims.GetCapabilityUsage(CAPABILITY) == "hard"
        and dependency(cold.GetDefaultPrim()) == "required"
    )
    registry = UsdProfiles.ProfileRegistry
    assert registry.HasCapability(CAPABILITY) and registry.IsProfile(PROFILE)
    return dict(
        required_through_unloaded_payload=True,
        known_none=True,
        unqualified_absence="unknown",
        schema_capabilities=list(
            registry.GetSchemaImpliedCapabilities(
                Usd.SchemaRegistry.GetTypeFromSchemaTypeName("GeospatialCRSBindingAPI")
            )
        ),
    )


def measurements(folder, inputs):
    original = inputs / "gfs_t2m.nc"
    cf = folder / "declared-temperature.nc"
    s = Usd.Stage.CreateInMemory()
    p = s.DefinePrim("/Weather", "GeospatialDataSource")
    p.ApplyAPI("GeospatialCRSBindingAPI")
    p.CreateAttribute("crs:wkt", Sdf.ValueTypeNames.Token).Set(
        normalize(CRS.from_epsg(4326).to_wkt())
    )

    def attrs(path, fmt, field, domain):
        for key, val in [
            ("asset", Sdf.AssetPath(str(path))),
            ("format", fmt),
            ("field", field),
            ("coordinateDomain", domain),
        ]:
            p.GetAttribute("data:" + key).Set(val)

    attrs(original, "CF", "t2m", "earth")
    raw = expect_failure(lambda: list(cf_samples(p)), "grid mapping")
    with Dataset(original) as src, Dataset(cf, "w") as dst:
        # Explicitly synthetic fixture declarations; use the original numeric array.
        for dim in ("lat", "lon"):
            dst.createDimension(dim, len(src.dimensions[dim]))
            c = dst.createVariable(dim, "f8", (dim,))
            c[:] = src[dim][:]
            c.standard_name = {"lat": "latitude", "lon": "longitude"}[dim]
            c.units = {"lat": "degrees_north", "lon": "degrees_east"}[dim]
        earth = dst.createVariable("earth", "i1")
        earth.setncatts(CRS.from_epsg(4326).to_cf())
        value = dst.createVariable("t2m", "f4", ("lon", "lat"), fill_value=-9999.0)
        original_values = src["t2m"][:]
        value[:] = original_values.T
        value.grid_mapping = "earth"
    attrs(cf, "CF", "t2m", "earth")
    rows = list(cf_samples(p))
    for (col, row), coords, v in rows:
        near(v, float(original_values[row, col]), 1e-4)
    attrs(inputs / "railway.geojson", "GeoJSON", "", "geometry")
    legacy = expect_failure(lambda: list(railway_vertices(p)), "Legacy GeoJSON")
    doc = json.loads((inputs / "railway.geojson").read_text(encoding="utf-8-sig"))
    assert doc["crs"]["properties"]["name"] == "EPSG:4326"
    del doc["crs"]
    derived = folder / "railway-rfc7946.geojson"
    derived.write_text(json.dumps(doc))
    attrs(derived, "GeoJSON", "", "geometry")
    points = list(railway_vertices(p))
    return dict(
        raw_cf=raw,
        declared_cf_samples=len(rows),
        field_range=[float(original_values.min()), float(original_values.max())],
        transposed_named_dimensions=True,
        railway_original=legacy,
        railway_features=len(doc["features"]),
        railway_vertices=len(points),
        first_sample=list(rows[0]),
    )


def bake(folder):
    s = Usd.Stage.Open(str(folder / "control.usda"))
    s.SetEditTarget(s.GetSessionLayer())
    anchor = s.GetDefaultPrim()
    leaf = s.GetPrimAtPath("/Model/Control")
    leaf.SetCustomDataByKey("reviewLabel", "survey control")
    for t, lon in [(0, 0), (2, 90)]:
        anchor.GetAttribute("crs:position").Set((lon, 0, 0), t)
    path = export_mesh(leaf, folder / "baked.usda", Gf.Vec3d(*ZERO), [0, 2])
    read = Usd.Stage.Open(str(folder / "baked.usda"))
    out = read.GetPrimAtPath(path)
    assert out.GetCustomDataByKey("reviewLabel") == "survey control"
    assert dependency(read.GetDefaultPrim()) == "known-none"
    points = UsdGeom.Mesh(out).GetPointsAttr().Get()
    errors = []
    for t in [Usd.TimeCode.Default(), Usd.TimeCode(0), Usd.TimeCode(2)]:
        xf = UsdGeom.XformCache(t).GetLocalToWorldTransform(out)
        for point in points:
            errors.append(
                near(xf.Transform(Gf.Vec3d(point)), resolve(leaf, point, ECEF, t))
            )
    return dict(
        checked_vertices=len(errors),
        largest_error_m=max(errors),
        claims_between_samples=False,
    )


def evaluate(args):
    f = args.folder
    orig = args.inputs
    from site_model import joinville
    from pyproj import datadir

    datadir.append_data_dir(str(args.grids))
    return dict(
        joinville=joinville(orig),
        python_proj=__proj_version__,
        usd=Usd.GetVersion(),
        analytic=compare_plugin(f, args.probe, "control", "/Model/Control", ZERO),
        paris=compare_plugin(
            f,
            args.probe,
            "paris",
            (f / "mesh.txt").read_text(),
            np.fromstring((f / "origin.txt").read_text(), sep=" "),
        ),
        composition=temporal_and_composition(f),
        instances=instances(f),
        profiles=profiles(f),
        measurement=measurements(f, orig),
        bake=bake(f),
        providers=compare(orig, args.grids),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for arg in ("folder", "inputs", "grids", "probe", "output"):
        p.add_argument(arg, type=Path)
    args = p.parse_args()
    args.output.write_text(json.dumps(evaluate(args), indent=2) + "\n")
