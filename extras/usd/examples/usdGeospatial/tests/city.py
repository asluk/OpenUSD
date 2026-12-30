# Copyright 2026 NVIDIA Corporation
# Licensed under the terms in LICENSE.txt at https://openusd.org/license.

"""Compare a single placement at every consumed vertex in both paths."""

import json
import os
import sys
from pathlib import Path
import subprocess
import hashlib
import numpy as np
from pxr import Usd, UsdGeom, Gf, Sdf
from pyproj import CRS

from author import publish, definition
from reader import convert, resolve, basis
from utrecht import CENTER, GRIDS, SNAPSHOT, import_city, dutch, map_buffer


def errors(actual, expected, tolerance=0.02):
    delta = actual - expected
    distance = np.linalg.norm(delta, axis=1)
    worst = distance.argmax()
    if not np.isfinite(distance).all() or distance[worst] > tolerance:
        raise AssertionError((worst, distance[worst], delta[worst]))
    return dict(
        max_m=float(distance[worst]),
        components_m=delta[worst].tolist(),
        at_xyz_m=expected[worst].tolist(),
    )


def bake(stage, origin, points, path):
    # This fixture has one polygon mesh with uniform display colors.
    layer = Sdf.Layer.CreateAnonymous()
    with Sdf.ChangeBlock():
        Sdf.CopySpec(stage.GetRootLayer(), "/Site/Buildings", layer, "/Buildings")
    dest = Usd.Stage.CreateInMemory()
    UsdGeom.SetStageUpAxis(dest, "Z")
    UsdGeom.SetStageMetersPerUnit(dest, 1.0)
    context = definition(dest, "/Earth", 4978)
    dest.SetDefaultPrim(context)
    publish(context, False)
    UsdGeom.Xform.Define(dest, "/Earth/Origin").AddTranslateOp().Set(Gf.Vec3d(*origin))
    Sdf.CopySpec(layer, "/Buildings", dest.GetRootLayer(), "/Earth/Origin/Buildings")
    shape = UsdGeom.Mesh.Get(dest, "/Earth/Origin/Buildings")
    shape.GetPointsAttr().Set(points.astype(np.float32))
    dest.GetRootLayer().Export(str(path))


def verify_edges(config, used, actual, wgs):
    """Independently walk every source ring, before triangulation."""
    from domains import carrier
    from measurements import geometry

    doc = json.loads(config.city.read_bytes())
    offset = 0
    source = []
    features = []
    for item in doc["features"]:
        for identifier, part in item["CityObjects"].items():
            for obj in part.get("geometry", []):
                if obj["lod"] != "2.2":
                    continue
                rings = []
                for shell in obj["boundaries"]:
                    for face in shell:
                        for ring in face:
                            indices = [offset + i for i in ring + [ring[0]]]
                            source.extend(indices)
                            if not config.edges:
                                rings.append(wgs[indices].tolist())
                if not config.edges:
                    features.append(
                        dict(
                            type="Feature",
                            id=identifier,
                            properties=dict(building=item["id"]),
                            geometry=dict(type="MultiLineString", coordinates=rings),
                        )
                    )
        offset += len(item["vertices"])
    path = config.edges or config.out / "boundary.geojson"
    if not config.edges:
        path.write_text(json.dumps(dict(type="FeatureCollection", features=features)))
    s = Usd.Stage.CreateInMemory()
    p = carrier(s, path, "GeoJSON", "building", "geometry", 4979)
    s.GetRootLayer().Export(str(config.out / "association.usda"))
    observed = convert(4979, 4978, [xyz for _, xyz, _ in geometry(p)])
    # Degenerate edges may have points that did not survive triangulation.
    lookup = np.full(len(wgs), -1, dtype=int)
    lookup[used] = np.arange(len(used))
    indices = lookup[source]
    match = indices >= 0
    assert len(indices) == len(observed) and len(np.unique(indices[match])) == len(used)
    return dict(
        total=len(indices),
        matched=int(match.sum()),
        delta=errors(actual[indices[match]], observed[match]),
    )


def run(config, native, table):
    out = config.out
    try:
        dutch([[136092.616, 455820.4941, 3.126]], out / "missing")
    except FileNotFoundError:
        pass
    else:
        raise AssertionError("Missing resource silently accepted")
    s, shape, raw, used, facts = import_city(config.city, config.grids)
    facts["grids"] = {
        g: hashlib.sha256((config.grids / g).read_bytes()).hexdigest() for g in GRIDS
    }
    # Separate native conversion from the original Dutch source.
    reference = table(CRS(7415).to_wkt(), CRS(4979).to_wkt(), raw, "dutch")
    llh, _ = dutch(raw, config.grids)
    facts["conversion"] = errors(
        convert(4979, 4978, reference), convert(4979, 4978, llh)
    )
    if facts["sha256"] == SNAPSHOT:
        assert (
            np.linalg.norm(reference[0] - [5.1113175994, 52.0903204213, 46.477776])
            < 0.0001
        )
        assert np.allclose(raw[0], [136092.616, 455820.4941, 3.126], rtol=0, atol=1e-6)
    # Deliberately mislabel a national height as ellipsoidal.
    wrong = reference[:1].copy()
    wrong[0, 2] = raw[0, 2]
    distance = np.linalg.norm(
        convert(4979, 4978, wrong) - convert(4979, 4978, reference[:1])
    )
    if facts["sha256"] == SNAPSHOT:
        assert 43.35 < distance < 43.36
    facts["wrong_height_distance_m"] = float(distance)
    origin = convert(4979, 4978, CENTER)[0]
    facts["origin_m"] = origin.tolist()
    ecef = convert(4979, 4978, reference[used])
    cases = {}
    stationary = None
    original_local = baseline = live = None
    for name, east in [("original", 0.0), ("shifted", 20.0)]:
        s.GetDefaultPrim().GetAttribute("xformOp:translate").Set((east, 0, 0))
        case = out / (name + ".usdc")
        s.GetRootLayer().Export(str(case))
        before = case.read_bytes()
        read = Usd.Stage.Open(str(case))
        assert UsdGeom.GetStageMetersPerUnit(read) == 1.0
        assert UsdGeom.GetStageUpAxis(read) == "Z"
        assert tuple(read.GetDefaultPrim().GetAttribute("crs:position").Get()) == CENTER
        landmarks = [
            read.GetPrimAtPath(p).GetAttribute(a).Get()
            for p, a in [("/Camera", "xformOp:transform"), ("/Survey", "points")]
        ]
        assert all(value is not None for value in landmarks)
        if east:
            assert landmarks == stationary
        else:
            stationary = landmarks
        mesh = UsdGeom.Mesh.Get(read, "/Site/Buildings")
        local = np.asarray(mesh.GetPointsAttr().Get())
        query = resolve(mesh.GetPrim(), local, 4978)
        answer = ecef + east * basis(*CENTER[:2])[0]
        if not east:
            states, changes = native(case, origin, "/Site", "east")
            live = np.array(states[1]["/Site/Buildings"])
            facts["mesh_notifications"] = changes
        else:
            states, _ = native(case, origin)
            facts["edited_vs_reopened"] = errors(
                live, np.asarray(states[0]["/Site/Buildings"]), 0.001
            )
        points = np.asarray(states[0]["/Site/Buildings"])
        assert len(points) == len(used)
        actual = points + origin
        cases[name] = dict(
            hydra=errors(actual, answer),
            python=errors(query, answer),
            between=errors(actual, query),
        )
        map_buffer(out / (name + ".bin"), actual, mesh)
        if not east:
            facts["edges"] = verify_edges(config, used, actual, llh)
            baseline = points
            original_local = local.copy()
            facts["mesh_extent_m"] = [
                local.min(axis=0).tolist(),
                local.max(axis=0).tolist(),
            ]
            bake(read, origin, points, out / "cartesian.usdc")
            env = os.environ.copy()
            env.pop("PXR_PLUGINPATH_NAME", None)

            subprocess.run(
                [
                    sys.executable,
                    str(Path(__file__).with_name("ordinary.py")),
                    out / "cartesian.usdc",
                    out / "ordinary.npy",
                ],
                check=True,
                env=env,
            )
            facts["fresh_export"] = errors(np.load(out / "ordinary.npy"), actual)
        else:
            assert np.array_equal(original_local, local)
            diff = (points - baseline) @ basis(*CENTER[:2]).T
            facts["mean_edit_enu_m"] = diff.mean(axis=0).tolist()
            assert np.max(np.abs(diff - [20, 0, 0])) < 0.001
        env = dict(os.environ, USD_GEOSPATIAL_ORIGIN=" ".join(map(str, origin)))
        subprocess.run(
            [config.build / "renderScene", case, out / (name + ".png")],
            env=env,
            check=True,
            timeout=120,
        )
        assert case.read_bytes() == before and not read.GetRootLayer().dirty
    facts["comparisons"] = cases
    return facts
