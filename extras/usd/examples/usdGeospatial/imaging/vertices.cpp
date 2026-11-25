// Copyright 2026 NVIDIA CORPORATION & AFFILIATES
// Licensed under the terms of the OpenUSD LICENSE.txt file.
#include "vertices.h"
#include "pxr/imaging/hd/primvarsSchema.h"
#include "pxr/imaging/hd/xformSchema.h"
#include "pxr/usd/usd/primRange.h"
#include "pxr/usd/usdGeom/mesh.h"
#include <fstream>
#include <stdexcept>
PXR_NAMESPACE_OPEN_SCOPE
void GeoWriteVertices(const UsdStageRefPtr &stage,
                      const HdSceneIndexBaseRefPtr &scene, const SdfPath &root,
                      const char *file) {
  std::ofstream out(file, std::ios::binary);
  for (const auto &prim : UsdPrimRange(stage->GetPrimAtPath(root))) {
    if (!prim.IsA<UsdGeomMesh>())
      continue;
    const auto path = prim.GetPath();
    auto data = scene->GetPrim(path).dataSource;
    if (!data || data->Get(TfToken("geospatialError")))
      throw std::runtime_error("Unresolved terminal mesh");
    auto points = HdPrimvarsSchema::GetFromParent(data)
                      .GetPrimvar(TfToken("points"))
                      .GetPrimvarValue();
    if (!points)
      throw std::runtime_error("No downstream mesh points");
    auto value = points->GetValue(0);
    const auto &array = value.Get<VtVec3fArray>();
    auto matrix =
        HdXformSchema::GetFromParent(data).GetMatrix()->GetTypedValue(0);
    out << path.GetString() << " " << array.size() << "\n";
    for (const auto &point : array) {
      auto resolved = matrix.Transform(GfVec3d(point));
      out.write(reinterpret_cast<const char *>(resolved.data()),
                3 * sizeof(double));
    }
  }
  if (!out)
    throw std::runtime_error("Unable to write vertex evidence");
}
PXR_NAMESPACE_CLOSE_SCOPE
