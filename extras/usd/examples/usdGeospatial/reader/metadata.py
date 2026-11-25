# Copyright 2026 NVIDIA CORPORATION & AFFILIATES
# Licensed under the terms of the OpenUSD LICENSE.txt file.
import re
from decimal import Decimal
from pyproj import CRS

CAPABILITY = "usd.geospatial.crsResolution.v1"
PROFILE = "usd.geospatial.publication.v1"

# Tokens are lexical; quoted names and arbitrary precision decimal values survive.
LEX = re.compile(
    r'"(?:[^"]|"")*"|[A-Za-z_][A-Za-z_0-9]*|[+-]?(?:\d+\.?\d*|\.\d+)(?:[Ee][+-]?\d+)?|[][(),]|\s+'
)


def normalize(wkt):
    CRS.from_wkt(wkt)
    tokens = LEX.findall(wkt)
    if "".join(tokens) != wkt:
        raise ValueError("Unrecognized WKT token")
    out = []
    for i, token in enumerate(tokens):
        if token.isspace():
            continue
        if token[0] in "+-.0123456789":
            number = Decimal(token)
            plain = format(number, "f")
            token = (
                (plain.rstrip("0").rstrip(".") if "." in plain else plain)
                if number
                else "0"
            )
        elif token == "(":
            token = "["
        elif token == ")":
            token = "]"
        elif token[0].isalpha():
            following = next((t for t in tokens[i + 1 :] if not t.isspace()), "")
            if following in ("[", "("):
                token = token.upper()
        out.append(token)
    return "".join(out)


def dependency(prim):
    info = prim.GetCustomDataByKey("profilesInfo") or {}
    usage = info.get("capabilityUsages", {})
    if usage.get(CAPABILITY) == "hard":
        return "required"
    compat = info.get("profileCompatibility", {})
    if (
        "ClaimsAPI" in prim.GetAppliedSchemas()
        and "capabilityUsages" in info
        and PROFILE in compat
        and len(compat[PROFILE]) == 0
    ):
        return "known-none"
    return "unknown"
