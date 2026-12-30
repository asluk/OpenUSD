// Copyright 2026 NVIDIA Corporation
// Licensed under the terms in LICENSE.txt at https://openusd.org/license.

#include "placement.h"

#include "pxr/base/gf/rotation.h"
#include "pxr/usd/usdGeom/metrics.h"
#include "pxr/usd/usdGeom/xformable.h"
#include <proj.h>
#include <cmath>
#include <memory>
#include <stdexcept>

PXR_NAMESPACE_OPEN_SCOPE
namespace {
GfVec3d Tuple(UsdAttribute const &a, UsdTimeCode t) {
    GfVec3d v;
    if (!a.Get(&v, t) || !std::isfinite(v.GetLength()))
        throw std::runtime_error("Missing or invalid " + a.GetPath().GetString());
    return v;
}

GfQuatd Pose(GfVec3d const &hpr) {
    return GfRotation(GfVec3d::ZAxis(), -hpr[0]).GetQuat() *
           GfRotation(GfVec3d::XAxis(), hpr[1]).GetQuat() *
           GfRotation(GfVec3d::YAxis(), hpr[2]).GetQuat();
}

GfQuatd Attitude(UsdAttribute const &a, UsdTimeCode time) {
    double lo, hi;
    bool sampled = false;
    if (time.IsDefault() ||
        !a.GetBracketingTimeSamples(time.GetValue(), &lo, &hi, &sampled) || !sampled ||
        lo == hi || a.GetStage()->GetInterpolationType() == UsdInterpolationTypeHeld)
        return Pose(Tuple(a, time));
    const auto q = Pose(Tuple(a, lo)), r = Pose(Tuple(a, hi));
    if (std::abs(GfDot(q, r)) < 1e-12)
        throw std::runtime_error("Ambiguous attitude within 1e-12 quaternion dot");
    return GfSlerp((time.GetValue() - lo) / (hi - lo), q, r);
}

// An affine scene transform is exact for this WGS 84 tangent placement
// and geocentric output. Never apply that shortcut to projected models.
void RequireGeographic(UsdPrim const &p) {
    TfToken wkt;
    if (!p.GetAttribute(TfToken("crs:wkt")).Get(&wkt))
        throw std::runtime_error("Missing definition");
    using CRS = std::unique_ptr<PJ, decltype(&proj_destroy)>;
    CRS source(proj_create(nullptr, wkt.GetText()), proj_destroy);
    CRS target(proj_create(nullptr, "EPSG:4979"), proj_destroy);
    if (!source || !target ||
        !proj_is_equivalent_to(source.get(), target.get(),
                               PJ_COMP_EQUIVALENT_EXCEPT_AXIS_ORDER_GEOGCRS))
        throw std::runtime_error("Unsupported CRS for this imaging path");
}
} // namespace

GfMatrix4d EvaluatePlacement(UsdPrim const &p, UsdTimeCode t, bool adjust) {
    RequireGeographic(p);
    for (auto q = p.GetParent(); q && !q.IsPseudoRoot(); q = q.GetParent()) {
        if (q.HasAPI(TfToken("GeospatialCRSBindingAPI"))) {
            RequireGeographic(q);
            break;
        }
    }
    const auto llh = Tuple(p.GetAttribute(TfToken("crs:position")), t);
    if (std::abs(llh[1]) > 90)
        throw std::runtime_error("Latitude out of range");
    double a = GfDegreesToRadians(llh[0]), b = GfDegreesToRadians(llh[1]);
    double u = cos(a), v = sin(a), c = cos(b), s = sin(b);
    constexpr double f = 1. / 298.257223563, e2 = f * (2 - f);
    const double n = 6378137. / sqrt(1 - e2 * s * s);
    const GfVec3d up(c * u, c * v, s), east(-v, u, 0);
    const auto origin = (n + llh[2]) * up - GfVec3d(0, 0, n * e2 * s);
    double units = UsdGeomGetStageMetersPerUnit(p.GetStage());
    if (!(units > 0) || !std::isfinite(units))
        throw std::runtime_error("Invalid units");
    GfMatrix4d axes(1), basis(1), pose(1), stack(1);
    if (UsdGeomGetStageUpAxis(p.GetStage()) == UsdGeomTokens->y)
        axes.SetRotate(GfRotation(GfVec3d::XAxis(), 90));
    basis.SetRow3(0, east);
    basis.SetRow3(1, GfCross(up, east));
    basis.SetRow3(2, up);
    basis.SetTranslateOnly(origin / units);
    pose.SetRotate(Attitude(p.GetAttribute(TfToken("crs:orientation")), t));
    bool reset;
    if (adjust && !UsdGeomXformable(p).GetLocalTransformation(&stack, &reset, t))
        throw std::runtime_error("Invalid anchor transform");
    auto inverse = axes.GetTranspose();
    return axes * pose * inverse * stack * axes * basis * inverse;
}
PXR_NAMESPACE_CLOSE_SCOPE
