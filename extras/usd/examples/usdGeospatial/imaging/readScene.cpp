// Copyright 2026 NVIDIA Corporation
// Licensed under the terms in LICENSE.txt at https://openusd.org/license.

#include "pxr/usdImaging/usdImaging/sceneIndices.h"
#include "pxr/usdImaging/usdImaging/stageSceneIndex.h"
#include "pxr/usd/usdGeom/xformable.h"
#include "pxr/imaging/hd/primvarsSchema.h"
#include "pxr/imaging/hd/xformSchema.h"
#include <fstream>
#include <iostream>
#include <iomanip>

PXR_NAMESPACE_USING_DIRECTIVE

struct Watch : HdSceneIndexObserver {
    SdfPath watched{"/Site/Needle"};
    int dirties = 0;
    void PrimsAdded(HdSceneIndexBase const &, AddedPrimEntries const &) override {}
    void PrimsRemoved(HdSceneIndexBase const &, RemovedPrimEntries const &) override {}
    void PrimsRenamed(HdSceneIndexBase const &, RenamedPrimEntries const &) override {}
    void PrimsDirtied(HdSceneIndexBase const &, DirtiedPrimEntries const &es) override {
        for (auto const &e : es)
            if (e.primPath == watched &&
                e.dirtyLocators.Intersects(HdXformSchema::GetDefaultLocator()))
                ++dirties;
    }
};

// Read downstream points and ordinary Hydra matrices. This consumer has no
// geospatial library linkage and performs no CRS conversion.
int main(int argc, char **argv) {
    if (argc < 3)
        return 2;
    UsdImagingCreateSceneIndicesInfo info;
    info.stage = UsdStage::Open(argv[1]);
    if (!info.stage)
        return 3;
    auto chain = UsdImagingCreateSceneIndices(info);
    auto index = chain.finalSceneIndex;
    Watch watch;
    index->AddObserver(HdSceneIndexObserverPtr(&watch));
    std::ofstream out(argv[2]);
    out << std::setprecision(17);
    auto read = [&](int state) {
        SdfPathVector todo{SdfPath::AbsoluteRootPath()};
        while (!todo.empty()) {
            auto path = todo.back();
            todo.pop_back();
            auto children = index->GetChildPrimPaths(path);
            todo.insert(todo.end(), children.begin(), children.end());
            auto item = index->GetPrim(path);
            if (item.primType != TfToken("mesh"))
                continue;
            auto xf = HdXformSchema::GetFromParent(item.dataSource).GetMatrix();
            auto attr = HdPrimvarsSchema::GetFromParent(item.dataSource)
                            .GetPrimvar(TfToken("points"))
                            .GetPrimvarValue();
            if (!xf || !attr)
                throw std::runtime_error("Incomplete mesh");
            auto value = attr->GetValue(0);
            auto matrix = xf->GetTypedValue(0);
            for (auto const &p : value.Get<VtVec3fArray>()) {
                auto q = matrix.Transform(GfVec3d(p));
                out << state << ',' << path << ',' << q[0] << ',' << q[1] << ',' << q[2]
                    << '\n';
            }
        }
    };
    TfErrorMark errors;
    chain.stageSceneIndex->SetTime(UsdTimeCode::Default());
    read(0);
    if (argc > 3) {
        auto anchor = info.stage->GetPrimAtPath(SdfPath(argv[3]));
        if (!anchor)
            return 4;
        if (argc > 4 && std::string(argv[4]) == "east") {
            watch.watched = SdfPath("/Site/Buildings");
            watch.dirties = 0;
            if (!anchor.GetAttribute(TfToken("xformOp:translate")).Set(GfVec3d(20, 0, 0)))
                return 5;
            chain.stageSceneIndex->ApplyPendingUpdates();
            read(1);
            out << "translation," << watch.dirties << '\n';
        } else if (argc > 4) {
            watch.dirties = 0;
            chain.stageSceneIndex->SetTime(UsdTimeCode(std::stod(argv[4])));
            read(1);
        } else {
            watch.dirties = 0;
            anchor.GetAttribute(TfToken("crs:orientation")).Set(GfVec3d(90, 0, 0));
            chain.stageSceneIndex->ApplyPendingUpdates();
            read(1);
            out << "heading," << watch.dirties << '\n';
            watch.dirties = 0;
            auto shift = anchor.GetAttribute(TfToken("xformOp:translate"));
            if (!shift.Set(GfVec3d(20, 0, 0)))
                return 5;
            chain.stageSceneIndex->ApplyPendingUpdates();
            read(2);
            out << "translation," << watch.dirties << '\n';
        }
    }
    index->RemoveObserver(HdSceneIndexObserverPtr(&watch));
    return errors.IsClean() && out.good() ? 0 : 6;
}
