# Copyright 2026 NVIDIA Corporation
# Licensed under the terms in LICENSE.txt at https://openusd.org/license.

"""Fresh process, no geospatial plugin path or coordinate engine."""

import sys
import numpy as np
from pxr import Usd, UsdGeom

stage = Usd.Stage.Open(sys.argv[1])
root = stage.GetDefaultPrim()
assert root.GetTypeName() == "CoordinateReferenceSystem"
assert not any(
    "GeospatialCRSBindingAPI" in p.GetAppliedSchemas() for p in stage.Traverse()
)
mesh = UsdGeom.Mesh.Get(stage, "/Earth/Origin/Buildings")
points = np.asarray(mesh.GetPointsAttr().Get(), float)
matrix = np.array(mesh.ComputeLocalToWorldTransform(Usd.TimeCode.Default()))
np.save(sys.argv[2], points @ matrix[:3, :3] + matrix[3, :3])
