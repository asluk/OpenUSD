# Copyright 2026 NVIDIA CORPORATION & AFFILIATES
# Licensed under the terms of the OpenUSD LICENSE.txt file.
import json, os
from pathlib import Path
import numpy as np
from native import run


def verify(kit, folder):
    receipt = folder / "application-result.json"
    if receipt.exists():
        receipt.unlink()
    script = Path(__file__).with_name("application_readback.py").resolve()
    env = {
        k: v
        for k, v in os.environ.items()
        if k
        not in (
            "PYTHONPATH",
            "PXR_PLUGINPATH_NAME",
            "PROJ_DATA",
            "USD_GEOSPATIAL_ECEF_ORIGIN",
        )
    }
    env.update(
        GEOSPATIAL_BAKED_STAGE=str(folder / "baked.usda"),
        GEOSPATIAL_READBACK_JSON=str(receipt),
    )
    run(
        [
            str(kit),
            str(kit.parent / "apps/omni.app.console.kit"),
            "--no-window",
            "--enable",
            "omni.usd",
            "--/app/window/enabled=false",
            "--/app/extensions/registryEnabled=false",
            "--/app/telemetry/enable=false",
            "--exec",
            str(script),
        ],
        env=env,
    )
    data = json.loads(receipt.read_text())
    expected = np.array([[6378137, 0, 10], [0, 6378137, 10]])
    assert (
        data["times"] == [0, 2]
        and np.linalg.norm(np.array(data["geocentric_m"]) - expected) < 1e-5
    )
    return data
