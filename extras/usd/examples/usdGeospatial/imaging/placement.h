// Copyright 2026 NVIDIA CORPORATION & AFFILIATES
// Licensed under the terms of the OpenUSD LICENSE.txt file.
#pragma once
#include "pxr/base/gf/matrix4d.h"
#include "pxr/usd/usd/prim.h"
#include "pxr/usd/usd/timeCode.h"

PXR_NAMESPACE_OPEN_SCOPE
// Geocentric scene chart in stage axes and units. The selected numeric
// origin is a reader parameter, expressed in geocentric metres.
GfMatrix4d GeoPlacementMatrix(const UsdPrim &, UsdTimeCode,
                              const GfVec3d &origin,
                              bool applyAdjustment = true);
PXR_NAMESPACE_CLOSE_SCOPE
