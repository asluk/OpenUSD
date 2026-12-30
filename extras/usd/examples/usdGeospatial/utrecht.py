# Copyright 2026 NVIDIA Corporation
# Licensed under the terms in LICENSE.txt at https://openusd.org/license.

"""Import 3DBAG solids. CityJSON is an application input, not a USD domain."""

import hashlib
import json

import mapbox_earcut
import numpy as np
from pyproj import Transformer

from author import project, camera, mesh
from reader import convert, basis, operation

QUERY = "https://api.3dbag.nl/latest/features/collections/pand/items?bbox=135790,455590,136170,455890&limit=100"
SNAPSHOT = "4c8cdc66d581e88479cfad91ddcc5e5e75d0c415800f8a88a294455f09d5a5f0"
# Consumer's display centre. No height is inferred from map pixels.
CENTER = (5.10975, 52.0896, 45.0)
GRIDS = ("nl_nsgi_rdtrans2018.tif", "nl_nsgi_nlgeo2018.tif")
SURFACE = {
    "RoofSurface": [0.96, 0.38, 0.075],
    "WallSurface": [0.04, 0.44, 0.59],
    "GroundSurface": [0.06, 0.09, 0.12],
    "OuterCeilingSurface": [0.08, 0.14, 0.19],
}


def dutch(points, grids):
    for name in GRIDS:
        if not (grids / name).is_file():
            raise FileNotFoundError(name)
    converted = convert(7415, 4979, points)
    actual = operation(7415, 4979).get_last_used_operation()
    if not all(name in actual.definition for name in GRIDS):
        raise ValueError("Requested Dutch transformation unavailable")
    return converted, actual


def triangles(obj, world):
    """Project each planar face along its dominant normal, keeping its holes."""
    for shell, semantic_ids in zip(
        obj["boundaries"], obj["semantics"]["values"], strict=True
    ):
        for rings, sid in zip(shell, semantic_ids, strict=True):
            edge = world[rings[0]] - world[rings[0][0]]
            normal = np.cross(edge, np.roll(edge, -1, axis=0)).sum(axis=0)
            indices = np.array(sum(rings, []))
            planar = np.delete(world[indices], np.abs(normal).argmax(), axis=1)
            ends = np.cumsum(list(map(len, rings)), dtype=np.uint32)
            ids = mapbox_earcut.triangulate_float64(planar, ends)
            if not len(ids):
                raise ValueError("Degenerate face")
            faces = indices[ids.reshape(-1, 3)]
            a, b, c = world[faces[0]]
            if np.cross(b - a, c - a) @ normal < 0:
                faces = faces[:, ::-1]
            yield faces, SURFACE[obj["semantics"]["surfaces"][sid]["type"]]


def import_city(path, grids):
    source = path.read_bytes()
    doc = json.loads(source)
    tr = doc["metadata"]["transform"]
    assert doc["metadata"]["metadata"]["referenceSystem"].endswith("/7415")
    assert len(doc["features"]) == doc["numberMatched"]
    vertices, topology, colors, ids = [], [], [], []
    offset = 0
    for item in doc["features"]:
        xyz = np.asarray(item["vertices"]) * tr["scale"] + tr["translate"]
        vertices.append(xyz)
        for key, part in item["CityObjects"].items():
            for obj in part.get("geometry", []):
                if obj["lod"] != "2.2":
                    continue
                ids.append(key)
                for faces, rgb in triangles(obj, xyz):
                    topology.append(faces + offset)
                    colors.extend([rgb] * len(faces))
        offset += len(xyz)
    topo = np.vstack(topology)
    used, inverse = np.unique(topo.ravel(), return_inverse=True)
    raw = np.vstack(vertices)
    llh, op = dutch(raw, grids)
    # PROJ topocentric import is independent of the readers' basis code.
    xyz = convert(4979, 4978, llh)
    to_local = Transformer.from_pipeline(
        f"+proj=topocentric +ellps=WGS84 +lon_0={CENTER[0]} +lat_0={CENTER[1]} +h_0={CENTER[2]}"
    )
    local = np.column_stack(to_local.transform(*xyz[used].T))
    stage, anchor = project(CENTER)
    shape = mesh(stage, "/Site/Buildings", local, inverse.reshape(-1, 3), colors)
    camera(stage, basis(*CENTER[:2]))
    facts = dict(
        buildings=len(doc["features"]),
        solids=len(ids),
        faces=len(topology),
        triangles=len(topo),
        input_vertices=len(raw),
        used_vertices=len(used),
        operation=op.definition,
        accuracy_m=op.accuracy if op.accuracy >= 0 else None,
        sha256=hashlib.sha256(source).hexdigest(),
        raw_first=raw[0].tolist(),
        wgs_first=llh[0].tolist(),
    )
    return stage, shape, raw, used, facts


def map_buffer(path, downstream, shape):
    """Use the Hydra readback, undo only the numeric origin before calling."""
    import math

    center = convert(4326, 3857, [CENTER[:2]])[0]
    wgs = convert(4978, 4979, downstream)
    xy = convert(4326, 3857, wgs[:, :2])
    heights = convert(4979, 7415, wgs)[:, 2]
    positions = np.column_stack(
        ((xy - center) * math.cos(math.radians(CENTER[1])), heights)
    )
    ids = np.array(shape.GetFaceVertexIndicesAttr().Get()).reshape(-1, 3)
    tri = positions[ids]
    normals = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    normals /= np.maximum(1e-12, np.linalg.norm(normals, axis=1))[:, None]
    light = 0.69 + 0.31 * (normals @ [-0.5, -0.5, 0.707])
    rgb = np.sqrt(np.asarray(shape.GetDisplayColorAttr().Get())) * light[:, None]
    np.column_stack((tri.reshape(-1, 3), np.repeat(rgb, 3, axis=0))).astype(
        "<f4"
    ).tofile(path)
