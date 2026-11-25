// Copyright 2026 NVIDIA CORPORATION & AFFILIATES
// Licensed under the terms of the OpenUSD LICENSE.txt file.
#include "placement.h"
#include "pxr/base/tf/diagnostic.h"
#include "pxr/base/tf/registryManager.h"
#include "pxr/imaging/hd/filteringSceneIndex.h"
#include "pxr/imaging/hd/overlayContainerDataSource.h"
#include "pxr/imaging/hd/retainedDataSource.h"
#include "pxr/imaging/hd/visibilitySchema.h"
#include "pxr/imaging/hd/xformSchema.h"
#include "pxr/usd/usd/stage.h"
#include "pxr/usd/usdGeom/xformCache.h"
#include "pxr/usdImaging/usdImaging/apiSchemaAdapter.h"
#include "pxr/usdImaging/usdImaging/dataSourceStageGlobals.h"
#include "pxr/usdImaging/usdImaging/sceneIndexPlugin.h"
#include <sstream>
#include <stdexcept>
PXR_NAMESPACE_OPEN_SCOPE
namespace {
const TfToken binding("geospatialModelContext");
const HdDataSourceLocator locator(binding);

GfVec3d OutputOrigin() {
  GfVec3d v(0);
  if (const char *s = std::getenv("USD_GEOSPATIAL_ECEF_ORIGIN")) {
    std::istringstream in(s);
    if (!(in >> v[0] >> v[1] >> v[2]))
      throw std::runtime_error("Expected three ECEF origin metres");
  }
  return v;
}

// Private imaging data source. The schema remains codeless and owns only
// inputs.
class Context final : public HdContainerDataSource {
public:
  HD_DECLARE_DATASOURCE(Context);
  Context(UsdPrim p, const UsdImagingDataSourceStageGlobals &g)
      : prim(p), globals(g) {}
  TfTokenVector GetNames() override { return {}; }
  HdDataSourceBaseHandle Get(const TfToken &) override { return nullptr; }
  UsdPrim prim;
  const UsdImagingDataSourceStageGlobals &globals;
};

class PlacedMatrix final : public HdMatrixDataSource {
public:
  HD_DECLARE_DATASOURCE(PlacedMatrix);
  PlacedMatrix(Context::Handle c, UsdPrim p) : context(c), prim(p) {}
  GfMatrix4d GetTypedValue(Time offset) override {
    auto t = context->globals.GetTime();
    if (!t.IsDefault())
      t = UsdTimeCode(t.GetValue() + offset);
    bool reset = false;
    auto local = UsdGeomXformCache(t).ComputeRelativeTransform(
        prim, context->prim, &reset);

    return local * GeoPlacementMatrix(context->prim, t, OutputOrigin(), !reset);
  }
  VtValue GetValue(Time t) override { return VtValue(GetTypedValue(t)); }
  bool GetContributingSampleTimesForInterval(Time, Time,
                                             std::vector<Time> *) override {
    return false;
  }

private:
  Context::Handle context;
  UsdPrim prim;
};
} // namespace
class GeoBindingAdapter final : public UsdImagingAPISchemaAdapter {
public:
  HdContainerDataSourceHandle GetImagingSubprimData(
      const UsdPrim &p, const TfToken &sub, const TfToken &,
      const UsdImagingDataSourceStageGlobals &globals) override {
    if (!sub.IsEmpty())
      return nullptr;
    globals.FlagAsTimeVarying(p.GetPath(), locator);
    return HdRetainedContainerDataSource::New(binding,
                                              Context::New(p, globals));
  }
  HdDataSourceLocatorSet
  InvalidateImagingSubprim(const UsdPrim &, const TfToken &, const TfToken &,
                           const TfTokenVector &,
                           UsdImagingPropertyInvalidationType) override {
    return HdDataSourceLocatorSet(locator);
  }
};
class GeoPlacementIndex final : public HdSingleInputFilteringSceneIndexBase {
public:
  explicit GeoPlacementIndex(const HdSceneIndexBaseRefPtr &input)
      : HdSingleInputFilteringSceneIndexBase(input) {}
  HdSceneIndexPrim GetPrim(const SdfPath &path) const override {
    const auto &input = _GetInputSceneIndex();
    auto result = input->GetPrim(path);
    if (!result.dataSource)
      return result;
    for (auto ancestor = path;
         !ancestor.IsEmpty() && !ancestor.IsAbsoluteRootPath();
         ancestor = ancestor.GetParentPath()) {
      auto ds = input->GetPrim(ancestor).dataSource;
      auto context = ds ? Context::Cast(ds->Get(binding)) : nullptr;
      if (!context)
        continue;
      auto p = context->prim.GetStage()->GetPrimAtPath(path);
      if (!p || !UsdGeomXformable(p))
        return result;
      auto matrix = PlacedMatrix::New(context, p);
      try {
        for (auto check = p; check != context->prim;
             check = check.GetParent()) {
          for (const auto &name :
               {TfToken("crs:position"), TfToken("crs:orientation")}) {
            auto attr = check.GetAttribute(name);
            if (attr && attr.HasAuthoredValueOpinion())
              throw std::runtime_error(
                  "Placement authored on an inherited-only prim");
          }
        }
        matrix->GetTypedValue(0);
      } catch (const std::exception &e) {
        TF_WARN("Geospatial resolution failed at %s: %s", path.GetText(),
                e.what());
        auto hidden =
            HdVisibilitySchema::Builder()
                .SetVisibility(
                    HdRetainedTypedSampledDataSource<bool>::New(false))
                .Build();
        auto failure =
            HdRetainedTypedSampledDataSource<std::string>::New(e.what());
        result.dataSource = HdOverlayContainerDataSource::New(
            HdRetainedContainerDataSource::New(
                HdVisibilitySchema::GetSchemaToken(), hidden,
                TfToken("geospatialError"), failure),
            result.dataSource);
        return result;
      }
      auto xform = HdXformSchema::Builder()
                       .SetMatrix(matrix)
                       .SetResetXformStack(
                           HdRetainedTypedSampledDataSource<bool>::New(true))
                       .Build();
      result.dataSource = HdOverlayContainerDataSource::New(
          HdRetainedContainerDataSource::New(HdXformSchema::GetSchemaToken(),
                                             xform),
          result.dataSource);
      return result;
    }
    return result;
  }
  SdfPathVector GetChildPrimPaths(const SdfPath &p) const override {
    return _GetInputSceneIndex()->GetChildPrimPaths(p);
  }

protected:
  void _PrimsAdded(const HdSceneIndexBase &,
                   const HdSceneIndexObserver::AddedPrimEntries &v) override {
    _SendPrimsAdded(v);
  }
  void
  _PrimsRemoved(const HdSceneIndexBase &,
                const HdSceneIndexObserver::RemovedPrimEntries &v) override {
    _SendPrimsRemoved(v);
  }
  void
  _PrimsDirtied(const HdSceneIndexBase &,
                const HdSceneIndexObserver::DirtiedPrimEntries &v) override {
    auto changed = v;
    for (const auto &e : v) {
      if (!e.dirtyLocators.Intersects(locator) &&
          !e.dirtyLocators.Intersects(HdXformSchema::GetDefaultLocator()))
        continue;
      SdfPathVector pending{e.primPath};
      while (!pending.empty()) {
        auto path = pending.back();
        pending.pop_back();
        HdDataSourceLocatorSet affected(HdXformSchema::GetDefaultLocator());
        affected.insert(HdVisibilitySchema::GetDefaultLocator());
        affected.insert(HdDataSourceLocator(TfToken("geospatialError")));
        changed.push_back({path, affected});
        auto children = GetChildPrimPaths(path);
        pending.insert(pending.end(), children.begin(), children.end());
      }
    }
    _SendPrimsDirtied(changed);
  }
};
class GeoPlacementPlugin final : public UsdImagingSceneIndexPlugin {
public:
  HdSceneIndexBaseRefPtr
  AppendSceneIndex(const HdSceneIndexBaseRefPtr &input) override {
    return TfCreateRefPtr(new GeoPlacementIndex(input));
  }
};
TF_REGISTRY_FUNCTION(TfType) {
  TfType::Define<GeoBindingAdapter, TfType::Bases<UsdImagingAPISchemaAdapter>>()
      .SetFactory<UsdImagingAPISchemaAdapterFactory<GeoBindingAdapter>>();
}
TF_REGISTRY_FUNCTION(UsdImagingSceneIndexPlugin) {
  UsdImagingSceneIndexPlugin::Define<GeoPlacementPlugin>();
}
PXR_NAMESPACE_CLOSE_SCOPE
