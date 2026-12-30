// Copyright 2026 NVIDIA Corporation
// Licensed under the terms in LICENSE.txt at https://openusd.org/license.

#include "placement.h"
#include "pxr/imaging/hd/filteringSceneIndex.h"
#include "pxr/imaging/hd/overlayContainerDataSource.h"
#include "pxr/imaging/hd/retainedDataSource.h"
#include "pxr/imaging/hd/xformSchema.h"
#include "pxr/usd/usdGeom/xformable.h"
#include "pxr/usdImaging/usdImaging/apiSchemaAdapter.h"
#include "pxr/usdImaging/usdImaging/dataSourceStageGlobals.h"
#include "pxr/usdImaging/usdImaging/sceneIndexPlugin.h"
#include <cstdlib>
#include <sstream>

PXR_NAMESPACE_OPEN_SCOPE
namespace {
const TfToken binding("geospatialAnchor");
const auto xform = HdXformSchema::GetDefaultLocator();

struct Context : HdDataSourceBase {
    HD_DECLARE_DATASOURCE(Context);
    UsdPrim prim;
    const UsdImagingDataSourceStageGlobals &clock;
    Context(UsdPrim const &p, const UsdImagingDataSourceStageGlobals &g)
        : prim(p), clock(g) {}
};

// Host-selected numeric origin, expressed in output stage coordinates.
GfVec3d ReadOrigin() {
    GfVec3d v(0);
    if (auto s = std::getenv("USD_GEOSPATIAL_ORIGIN")) {
        std::istringstream in(s);
        if (!(in >> v[0] >> v[1] >> v[2]) || !std::isfinite(v.GetLength()))
            throw std::runtime_error("Invalid numeric origin");
    }
    return v;
}
} // namespace

class GeoBindingAdapter : public UsdImagingAPISchemaAdapter {
  public:
    HdContainerDataSourceHandle
    GetImagingSubprimData(UsdPrim const &p, TfToken const &sub, TfToken const &,
                          const UsdImagingDataSourceStageGlobals &clock) override {
        if (!sub.IsEmpty() || p.GetTypeName() == TfToken("GeospatialDataSource"))
            return nullptr;
        clock.FlagAsTimeVarying(p.GetPath(), HdDataSourceLocator(binding));
        return HdRetainedContainerDataSource::New(binding, Context::New(p, clock));
    }
    HdDataSourceLocatorSet
    InvalidateImagingSubprim(UsdPrim const &, TfToken const &, TfToken const &,
                             TfTokenVector const &,
                             UsdImagingPropertyInvalidationType) override {
        return HdDataSourceLocatorSet(HdDataSourceLocator(binding));
    }
};

class PlacementIndex : public HdSingleInputFilteringSceneIndexBase {
  public:
    explicit PlacementIndex(HdSceneIndexBaseRefPtr const &input)
        : HdSingleInputFilteringSceneIndexBase(input), origin(ReadOrigin()) {}

    HdSceneIndexPrim GetPrim(SdfPath const &path) const override {
        auto result = _GetInputSceneIndex()->GetPrim(path);
        if (!result.dataSource || !path.IsPrimPath())
            return result;

        // Input matrices may already include ancestors. Reconstruct only
        // the below-anchor product on the authored occurrence.
        Context::Handle ctx;
        for (auto q = path; q.IsPrimPath(); q = q.GetParentPath()) {
            auto data = _GetInputSceneIndex()->GetPrim(q).dataSource;
            ctx = data ? Context::Cast(data->Get(binding)) : nullptr;
            if (ctx)
                break;
        }
        if (!ctx)
            return result;
        try {
            auto time = ctx->clock.GetTime();
            GfMatrix4d local(1);
            bool reset = false;
            auto p = ctx->prim.GetStage()->GetPrimAtPath(path);
            if (!p)
                throw std::runtime_error("Unmapped instance path");
            while (p && p != ctx->prim && !reset) {
                UsdGeomXformable xf(p);
                GfMatrix4d m(1);
                if (xf && !xf.GetLocalTransformation(&m, &reset, time))
                    throw std::runtime_error("Invalid child stack");
                local *= m;
                p = p.GetParent();
            }
            auto matrix = local * EvaluatePlacement(ctx->prim, time, !reset);
            matrix.SetTranslateOnly(matrix.ExtractTranslation() - origin);
            auto data = HdXformSchema::BuildRetained(
                HdRetainedTypedSampledDataSource<GfMatrix4d>::New(matrix),
                HdRetainedTypedSampledDataSource<bool>::New(true));
            result.dataSource = HdOverlayContainerDataSource::New(
                HdRetainedContainerDataSource::New(HdXformSchemaTokens->xform, data),
                result.dataSource);
        } catch (std::exception const &e) {
            TF_RUNTIME_ERROR("%s: %s", path.GetText(), e.what());
            return {};
        }
        return result;
    }

    SdfPathVector GetChildPrimPaths(SdfPath const &p) const override {
        return _GetInputSceneIndex()->GetChildPrimPaths(p);
    }

  private:
    const GfVec3d origin;
    using Observer = HdSceneIndexObserver;
    void _PrimsAdded(HdSceneIndexBase const &,
                     Observer::AddedPrimEntries const &e) override {
        _SendPrimsAdded(e);
    }
    void _PrimsRemoved(HdSceneIndexBase const &,
                       Observer::RemovedPrimEntries const &e) override {
        _SendPrimsRemoved(e);
    }
    void _PrimsDirtied(HdSceneIndexBase const &,
                       Observer::DirtiedPrimEntries const &entries) override {
        auto changes = entries;
        for (auto const &entry : entries) {
            if (!entry.dirtyLocators.Intersects(HdDataSourceLocator(binding)))
                continue;
            // The final matrices are world matrices. A downstream cache
            // may read only the mesh, never the changed ancestor.
            SdfPathVector pending{entry.primPath};
            while (!pending.empty()) {
                auto path = pending.back();
                pending.pop_back();
                changes.push_back({path, HdDataSourceLocatorSet(xform)});
                auto children = GetChildPrimPaths(path);
                pending.insert(pending.end(), children.begin(), children.end());
            }
        }
        _SendPrimsDirtied(changes);
    }
};

class GeoPlacementPlugin : public UsdImagingSceneIndexPlugin {
  public:
    HdSceneIndexBaseRefPtr
    AppendSceneIndex(HdSceneIndexBaseRefPtr const &input) override {
        return TfCreateRefPtr(new PlacementIndex(input));
    }
};

TF_REGISTRY_FUNCTION(TfType) {
    TfType::Define<GeoBindingAdapter, TfType::Bases<UsdImagingAPISchemaAdapter>>()
        .SetFactory<UsdImagingAPISchemaAdapterFactory<GeoBindingAdapter>>();
    UsdImagingSceneIndexPlugin::Define<GeoPlacementPlugin>();
}
PXR_NAMESPACE_CLOSE_SCOPE
