# Copyright 2026 NVIDIA CORPORATION & AFFILIATES
# Licensed under the terms of the OpenUSD LICENSE.txt file.
import csv
from pathlib import Path
import numpy as np
from pyproj import CRS, Transformer, datadir
from pyproj.exceptions import ProjError


def targets(folder, prefix):
    with next(folder.glob(prefix + "*Coordinates.csv")).open(
        encoding="utf-8-sig"
    ) as stream:
        return {
            row[0]: list(
                map(float, row[1 + (prefix == "01" and folder.name == "Colorado") :])
            )
            for row in list(csv.reader(stream))[1:]
            if row and row[0]
        }


def compare(data, grid_dir):
    datadir.append_data_dir(grid_dir)
    cases = []
    for site, source_id, target_id in [
        ("France", "04", "03"),
        ("France", "04", "01"),
        ("France", "04", "02"),
        ("Colorado", "01", "02"),
        ("Colorado", "01", "03"),
    ]:
        folder = data / site
        src, dst = [
            CRS.from_wkt(
                next(folder.glob(p + "*WKT2.txt")).read_text(encoding="utf-8-sig")
            )
            for p in (source_id, target_id)
        ]
        src_rows, ref = targets(folder, source_id), targets(folder, target_id)
        case = {
            "site": site,
            "from": source_id,
            "to": target_id,
            "points": len(src_rows),
            "target_tolerance_m": 0.02,
        }
        try:
            trans = Transformer.from_crs(
                src, dst, always_xy=True, allow_ballpark=False, only_best=True
            )
            residual = []
            assert set(src_rows) == set(ref)
            for key, (lat, lon, height, *_) in src_rows.items():
                out = np.array(trans.transform(lon, lat, height, errcheck=True))
                residual.append(out - np.array(ref[key][:3]))
            unit = dst.axis_info[0].unit_conversion_factor
            case["max_component_residual_target_units"] = (
                np.abs(residual).max(axis=0).tolist()
            )
            case["max_distance_m"] = float(
                np.linalg.norm(np.array(residual) * unit, axis=1).max()
            )
            case["status"] = "pass" if case["max_distance_m"] <= 0.02 else "mismatch"
            case["operation"] = trans.definition
            case["attributed_accuracy_m"] = (
                trans.accuracy if trans.accuracy >= 0 else None
            )
        except (ValueError, ProjError) as error:
            case.update(status="unsupported", reason=str(error))
        cases.append(case)
    return cases
