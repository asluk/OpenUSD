// Copyright 2026 NVIDIA Corporation
// Licensed under the terms in LICENSE.txt at https://openusd.org/license.

#pragma once
#include "pxr/usd/usd/prim.h"
#include "pxr/base/gf/matrix4d.h"

PXR_NAMESPACE_OPEN_SCOPE
// Target EPSG:4979, associated XYZ chart EPSG:4978, in stage axes and units.
GfMatrix4d EvaluatePlacement(UsdPrim const &anchor, UsdTimeCode time,
                             bool includeAnchorStack);
PXR_NAMESPACE_CLOSE_SCOPE
