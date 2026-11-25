# Copyright 2026 NVIDIA CORPORATION & AFFILIATES
# Licensed under the terms of the OpenUSD LICENSE.txt file.
from pxr import Usd, UsdGeom, Sdf
from pyproj import CRS
import numpy as np
from reader.metadata import normalize
from reader.placement import resolve


def joinville(data):
    src = next((data / "France").glob("01*WKT2.txt")).read_text(encoding="utf-8-sig")
    s = Usd.Stage.CreateInMemory()
    UsdGeom.SetStageUpAxis(s, "Z")
    UsdGeom.SetStageMetersPerUnit(s, 1)
    p = s.DefinePrim("/Envelope", "Xform")
    p.ApplyAPI("GeospatialCRSBindingAPI")
    p.CreateAttribute(
        "crs:wkt", Sdf.ValueTypeNames.Token, False, Sdf.VariabilityUniform
    ).Set(normalize(src))
    p.GetAttribute("crs:position").Set((1661117.993, 8180047.224, 37.270))
    p.GetAttribute("crs:orientation").Set((161.7777, 0, 0))
    controls = [
        ((9.914, 6.381, 0.150), (1661110.508, 8180038.115, 37.420)),
        ((-10.343, -6.308, 0.150), (1661125.909, 8180056.395, 37.420)),
    ]
    residuals = [
        float(np.linalg.norm(resolve(p, pt, CRS.from_wkt(src)) - ref))
        for pt, ref in controls
    ]
    return {
        "physical_residuals_m": residuals,
        "scope": "two provider model offsets; IFC geometry not parsed",
    }
