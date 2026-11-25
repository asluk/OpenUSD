# Copyright 2026 NVIDIA CORPORATION & AFFILIATES
# Licensed under the terms of the OpenUSD LICENSE.txt file.
from pathlib import Path
import hashlib, json, re
from contribution import ROOT, check, files


def main():
    check()
    readme = (ROOT / "README.md").read_bytes()
    slides = json.loads((ROOT / "evidence/deck-source.json").read_text())
    assert slides["readme_sha256"] == hashlib.sha256(readme).hexdigest()
    assert len(slides["sections"]) == 8
    for relative in files():
        if relative.suffix != ".md":
            continue
        doc = (ROOT / relative).read_text(encoding="utf-8-sig")
        for target in re.findall(r"\[[^\]]*\]\(([^)]+)\)", doc):
            assert "/pull/" not in target and "/issues/" not in target, target
            if target.startswith(("http://", "https://", "#")):
                continue
            assert ((ROOT / relative).parent / target.split("#")[0]).exists(), (
                str(relative),
                target,
            )
    result = json.loads((ROOT / "evidence/assessment.json").read_text())
    assert all(
        c["status"] == "pass"
        for c in result["evaluation"]["providers"] + result["native_provider_queries"]
    )
    assert all(
        result[k]["fixed_camera_control"]["displacement_error_m"] < 0.001
        for k in ["authored_tank", "eiffel"]
    )
    assert all(len(result[k]["analytic"]) == 5 for k in ["authored_tank", "eiffel"])
    assert result["ordinary_export"]["pixels_different"] == 0
    print(
        "Verified README links, deck derivation, current evidence and publication inventory."
    )


if __name__ == "__main__":
    main()
