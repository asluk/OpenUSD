# Copyright 2026 NVIDIA Corporation
# Licensed under the terms in LICENSE.txt at https://openusd.org/license.

"""Package the checked slide renders for a fixed-layout offline copy."""

from pathlib import Path
import sys
import fitz

folder = Path(sys.argv[1])
with fitz.open() as document:
    for i in range(1, int(sys.argv[2]) + 1):
        page = document.new_page(width=960, height=540)
        page.insert_image(page.rect, filename=str(folder / f"slide-{i}.png"))
    document.save(folder / "Geospatial-assessment.pdf", deflate=True)
