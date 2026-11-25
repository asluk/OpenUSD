// Copyright 2026 NVIDIA CORPORATION & AFFILIATES
// Licensed under the terms of the OpenUSD LICENSE.txt file.
#include "pxr/imaging/hd/xformSchema.h"
#include "pxr/usd/usd/attribute.h"
#include "pxr/usd/usdGeom/mesh.h"
#include "pxr/usdImaging/usdImaging/sceneIndices.h"
#include "pxr/usdImaging/usdImaging/stageSceneIndex.h"
#include "vertices.h"
#include <iomanip>
#include <iostream>
PXR_NAMESPACE_USING_DIRECTIVE
class Observer final : public HdSceneIndexObserver {
public:
  SdfPath watch;
  int dirty = 0;
  void PrimsDirtied(const HdSceneIndexBase &,
                    const DirtiedPrimEntries &v) override {
    for (const auto &e : v)
      if (e.primPath == watch &&
          e.dirtyLocators.Intersects(HdXformSchema::GetDefaultLocator()))
        ++dirty;
  }
  void PrimsAdded(const HdSceneIndexBase &, const AddedPrimEntries &) override {
  }
  void PrimsRemoved(const HdSceneIndexBase &,
                    const RemovedPrimEntries &) override {}
  void PrimsRenamed(const HdSceneIndexBase &,
                    const RenamedPrimEntries &) override {}
};
int main(int argc, char **argv) {
  if (argc != 4 && !(argc == 5 && std::string(argv[4]) == "--read") &&
      !(argc == 6 && std::string(argv[4]) == "--vertices")) {
    std::cerr << "probe stage anchor mesh\n";
    return 2;
  }
  try {
    auto stage = UsdStage::Open(argv[1]);
    if (!stage)
      return 3;
    UsdImagingCreateSceneIndicesInfo info;
    info.stage = stage;
    auto chain = UsdImagingCreateSceneIndices(info);
    if (argc == 6) {
      GeoWriteVertices(stage, chain.finalSceneIndex, SdfPath(argv[2]), argv[5]);
      return 0;
    }
    Observer obs;
    obs.watch = SdfPath(argv[3]);
    chain.finalSceneIndex->AddObserver(TfCreateWeakPtr(&obs));
    auto prim = stage->GetPrimAtPath(obs.watch);
    VtVec3fArray p;
    if (!UsdGeomMesh(prim).GetPointsAttr().Get(&p) || p.empty())
      return 4;
    auto sample = [&](const char *label) {
      auto d = chain.finalSceneIndex->GetPrim(obs.watch).dataSource;
      if (auto reason =
              HdSampledDataSource::Cast(d->Get(TfToken("geospatialError"))))
        throw std::runtime_error(reason->GetValue(0).Get<std::string>());
      auto m = HdXformSchema::GetFromParent(d).GetMatrix();
      if (!m)
        throw std::runtime_error("Missing downstream transform");
      auto out = m->GetTypedValue(0).Transform(GfVec3d(p.front()));
      std::cout << std::setprecision(16) << label << "," << out[0] << ","
                << out[1] << "," << out[2] << "," << obs.dirty << "\n";
    };
    sample("before");
    if (argc == 5) {
      chain.finalSceneIndex->RemoveObserver(TfCreateWeakPtr(&obs));
      return 0;
    }
    auto anchor = stage->GetPrimAtPath(SdfPath(argv[2]));
    anchor.GetAttribute(TfToken("crs:orientation")).Set(GfVec3d(90, 0, 0));
    chain.stageSceneIndex->ApplyPendingUpdates();
    sample("heading");
    UsdGeomXformable(anchor).AddTranslateOp().Set(GfVec3d(20, 0, 0));
    chain.stageSceneIndex->ApplyPendingUpdates();
    sample("adjusted");
    if (!obs.dirty)
      return 5;
    if (prim.GetPath() == SdfPath("/Model/Control")) {
      auto attitude = anchor.GetAttribute(TfToken("crs:orientation"));
      attitude.Set(GfVec3d(350, 0, 0), 0);
      attitude.Set(GfVec3d(10, 0, 0), 2);
      chain.stageSceneIndex->SetTime(UsdTimeCode(1));
      chain.stageSceneIndex->ApplyPendingUpdates();
      sample("midpoint");
      UsdGeomXformable(prim).SetResetXformStack(true);
      chain.stageSceneIndex->ApplyPendingUpdates();
      sample("reset");
    }
    chain.finalSceneIndex->RemoveObserver(TfCreateWeakPtr(&obs));
  } catch (const std::exception &e) {
    std::cerr << e.what() << "\n";
    return 6;
  }
  return 0;
}
