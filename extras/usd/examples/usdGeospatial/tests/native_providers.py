# Copyright 2026 NVIDIA CORPORATION & AFFILIATES
# Licensed under the terms of the OpenUSD LICENSE.txt file.
import os, subprocess
import numpy as np
from providers import targets
from native import run


def evaluate(suite, inputs, grids, binary):
    outcomes = []
    for case in suite:
        folder = inputs / case["site"]
        source = case["from"]
        target = case["to"]
        files = [str(next(folder.glob(n + "*WKT2.txt"))) for n in (source, target)]
        coordinates = targets(folder, source)
        expected = targets(folder, target)
        triples = "".join(
            f"{lon} {lat} {h}\n" for lat, lon, h, *_ in coordinates.values()
        )
        env = {
            **os.environ,
            "PROJ_DATA": os.pathsep.join([os.environ["PROJ_DATA"], str(grids)]),
        }
        record = {"site": case["site"], "from": source, "to": target}
        try:
            r = run([str(binary), *files], input=triples, env=env)
            actual = np.array(
                [list(map(float, l.split())) for l in r.stdout.splitlines()]
            )
            reference = np.array([expected[key][:3] for key in coordinates])
            units = 1200 / 3937 if case["site"] == "Colorado" else 1
            residual = float(np.linalg.norm((actual - reference) * units, axis=1).max())
            record.update(
                status="pass" if residual <= 0.02 else "mismatch",
                max_distance_m=residual,
                operation=r.stderr.strip().splitlines(),
                points=len(actual),
            )
        except subprocess.CalledProcessError as e:
            record.update(
                status="unsupported", diagnostic=e.stderr.strip().splitlines()[-3:]
            )
        outcomes.append(record)
    return outcomes
