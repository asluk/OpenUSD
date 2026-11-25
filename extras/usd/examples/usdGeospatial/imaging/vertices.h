// Copyright 2026 NVIDIA CORPORATION & AFFILIATES
// Licensed under the terms of the OpenUSD LICENSE.txt file.
#pragma once
#include "pxr/imaging/hd/sceneIndex.h"
#include "pxr/usd/usd/stage.h"
PXR_NAMESPACE_OPEN_SCOPE
void GeoWriteVertices(const UsdStageRefPtr &, const HdSceneIndexBaseRefPtr &,
                      const SdfPath &, const char *file);
PXR_NAMESPACE_CLOSE_SCOPE
