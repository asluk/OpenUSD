#
# Copyright 2026 NVIDIA CORPORATION & AFFILIATES
#
# Licensed under the terms set forth in the LICENSE.txt file available at
# https://openusd.org/license.
#
"""Pixel-faithful PDF from inspected renders of the finalized editable PowerPoint."""

from pathlib import Path
import json
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.utils import ImageReader
from pypdf import PdfReader

root = Path(__file__).resolve().parents[1]
target = root / "delivery/output/Geospatial-USD-proposal-assessment.pdf"
receipt = json.loads(
    (root / "delivery/deck-build/readme-deck-source.json").read_text(encoding="utf-8")
)
pages = [
    root / f"delivery/deck-build/final-render/slide-{s['slide']}.png"
    for s in receipt["sections"]
]
assert pages
assert all(p.is_file() for p in pages)
c = Canvas(str(target), pagesize=(960, 540))
c.setTitle("Geospatial USD: proposal quality and working evidence")
c.setAuthor("Aaron Luk / fresh build-loop assessment")
for page in pages:
    c.drawImage(ImageReader(str(page)), 0, 0, width=960, height=540)
    c.showPage()
c.save()
assert len(PdfReader(target).pages) == len(pages)
print(target)
