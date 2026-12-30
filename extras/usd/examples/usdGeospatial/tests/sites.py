# Copyright 2026 NVIDIA Corporation
# Licensed under the terms in LICENSE.txt at https://openusd.org/license.

"""Check provider pairs by ID. Count US survey feet in the Colorado norm."""

import csv
import hashlib
import numpy as np
from pyproj import CRS
from author import project
from reader import convert, resolve, operation
from city import errors


def data(path, number):
    name = f"{number:02}_*"
    wkt = next(path.glob(name + "WKT2.txt")).read_text(encoding="utf-8-sig")
    with next(path.glob(name + "Coordinates.csv")).open(encoding="utf-8-sig") as f:
        rows = list(csv.reader(f))[1:]
    values = {}
    for row in rows:
        if not row:
            continue
        if number == 1 and path.name == "Colorado":
            values[row[0]] = [float(row[i]) for i in [3, 2, 4]]
        elif number == 4:
            values[row[0]] = [float(row[i]) for i in [2, 1, 3]]
        else:
            values[row[0]] = list(map(float, row[1:4]))
    return wkt, values


def run(path, table):
    cases = {}
    for region, source, targets in [("France", 4, [1, 2, 3]), ("Colorado", 1, [2, 3])]:
        wkt, values = data(path / region, source)
        for target in targets:
            key = region + str(target)
            dest, answers = data(path / region, target)
            assert values.keys() == answers.keys()
            raw = np.array(list(values.values()))
            gold = np.array([answers[k] for k in values])
            native = table(wkt, dest, raw, key)
            py = convert(wkt, dest, raw)
            op = operation(wkt, dest).get_last_used_operation()
            factor = 1200 / 3937 if region == "Colorado" else 1
            cases[key] = dict(
                count=len(gold),
                native=errors(native * factor, gold * factor),
                query=errors(py * factor, gold * factor),
                operation=op.definition,
                accuracy_m=op.accuracy if op.accuracy >= 0 else None,
                source_sha256=hashlib.sha256(wkt.encode()).hexdigest(),
            )
    wkt, _ = data(path / "France", 1)
    stage, anchor = project((1661117.993, 8180047.224, 37.270), CRS(wkt))
    anchor.GetAttribute("crs:orientation").Set((161.7777, 0, 0))
    result = resolve(anchor, [[9.914, 6.381, 0.150], [-10.343, -6.308, 0.150]])
    cases["Joinville"] = errors(
        result,
        np.array(
            [[1661110.508, 8180038.115, 37.420], [1661125.909, 8180056.395, 37.420]]
        ),
    )
    return cases
