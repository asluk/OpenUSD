// Copyright 2026 NVIDIA CORPORATION & AFFILIATES
// Licensed under the terms of the OpenUSD LICENSE.txt file.
#include "placement.h"
#include "pxr/base/gf/quatd.h"
#include "pxr/base/gf/rotation.h"
#include "pxr/usd/usd/stage.h"
#include "pxr/usd/usdGeom/metrics.h"
#include "pxr/usd/usdGeom/xformable.h"
#include <cmath>
#include <memory>
#include <proj.h>
#include <stdexcept>

PXR_NAMESPACE_OPEN_SCOPE
namespace {
using Projection = std::unique_ptr<PJ, decltype(&proj_destroy)>;
GfVec3d ReadVector(const UsdAttribute &attr, UsdTimeCode t) {
  GfVec3d v;
  if (!attr.Get(&v, t) || !std::isfinite(v[0]) || !std::isfinite(v[1]) ||
      !std::isfinite(v[2]))
    throw std::runtime_error("Missing, blocked or nonfinite placement vector");
  return v;
}
GfQuatd Pose(const GfVec3d &v) {
  return GfRotation(GfVec3d::ZAxis(), -v[0]).GetQuat() *
         GfRotation(GfVec3d::XAxis(), v[1]).GetQuat() *
         GfRotation(GfVec3d::YAxis(), v[2]).GetQuat();
}
GfQuatd Attitude(const UsdPrim &prim, UsdTimeCode time) {
  auto attr = prim.GetAttribute(TfToken("crs:orientation"));
  double a = 0, b = 0;
  bool samples = false;
  if (time.IsDefault() ||
      !attr.GetBracketingTimeSamples(time.GetValue(), &a, &b, &samples) ||
      !samples)
    return Pose(ReadVector(attr, time));
  auto left = Pose(ReadVector(attr, a));
  if (a == b || time.GetValue() <= a ||
      prim.GetStage()->GetInterpolationType() == UsdInterpolationTypeHeld)
    return left;
  auto right = Pose(ReadVector(attr, b));
  if (time.GetValue() >= b)
    return right;
  if (std::abs(GfDot(left, right)) < 1e-14)
    throw std::runtime_error("Indeterminate shortest orientation arc "
                             "(quaternion dot tolerance 1e-14)");
  return GfSlerp((time.GetValue() - a) / (b - a), left, right);
}
} // namespace
GfMatrix4d GeoPlacementMatrix(const UsdPrim &prim, UsdTimeCode time,
                              const GfVec3d &origin, bool applyAdjustment) {
  auto stage = prim.GetStage();
  TfToken wkt;
  if (!prim.GetAttribute(TfToken("crs:wkt")).Get(&wkt))
    throw std::runtime_error("Unresolved CRS binding");
  thread_local std::unique_ptr<PJ_CONTEXT, decltype(&proj_context_destroy)>
      context(proj_context_create(), proj_context_destroy);
  Projection source(proj_create(context.get(), wkt.GetText()), proj_destroy);
  Projection geographic(proj_create(context.get(), "EPSG:4979"), proj_destroy);
  if (!source ||
      !proj_is_equivalent_to(source.get(), geographic.get(),
                             PJ_COMP_EQUIVALENT_EXCEPT_AXIS_ORDER_GEOGCRS))
    throw std::runtime_error(
        "Imaging example supports WGS 84 geographic 3D source only");
  for (auto p = prim.GetParent(); p && !p.IsPseudoRoot(); p = p.GetParent()) {
    if (p.HasAPI(TfToken("GeospatialCRSBindingAPI"))) {
      TfToken enclosing;
      if (!p.GetAttribute(TfToken("crs:wkt")).Get(&enclosing) ||
          enclosing != wkt)
        throw std::runtime_error(
            "Different working CRS requires a separate placement chart");
      break;
    }
  }
  const auto pos = ReadVector(prim.GetAttribute(TfToken("crs:position")), time);
  Projection op(proj_create_crs_to_crs(context.get(), wkt.GetText(),
                                       "EPSG:4978", nullptr),
                proj_destroy);
  Projection xyz(op ? proj_normalize_for_visualization(context.get(), op.get())
                    : nullptr,
                 proj_destroy);
  if (!xyz)
    throw std::runtime_error("No geocentric operation");
  auto result =
      proj_trans(xyz.get(), PJ_FWD, proj_coord(pos[0], pos[1], pos[2], 0));
  if (proj_errno(xyz.get()) || !std::isfinite(result.xyz.x))
    throw std::runtime_error("Invalid geocentric placement");
  const GfVec3d centre(result.xyz.x, result.xyz.y, result.xyz.z);
  const double lon = GfDegreesToRadians(pos[0]),
               lat = GfDegreesToRadians(pos[1]);
  const GfVec3d east(-sin(lon), cos(lon), 0);
  const GfVec3d north(-sin(lat) * cos(lon), -sin(lat) * sin(lon), cos(lat));
  const GfVec3d up(cos(lat) * cos(lon), cos(lat) * sin(lon), sin(lat));
  const bool yUp = UsdGeomGetStageUpAxis(stage) == UsdGeomTokens->y;
  const double unit = UsdGeomGetStageMetersPerUnit(stage);
  if (!(unit > 0) || !std::isfinite(unit))
    throw std::runtime_error("Invalid stage unit");
  auto enu = [&](GfVec3d v) { return yUp ? GfVec3d(v[0], -v[2], v[1]) : v; };
  auto stageAxes = [&](GfVec3d v) {
    return yUp ? GfVec3d(v[0], v[2], -v[1]) : v;
  };
  GfMatrix4d adjustment(1);
  bool reset = false;
  if (applyAdjustment &&
      !UsdGeomXformable(prim).GetLocalTransformation(&adjustment, &reset, time))
    throw std::runtime_error("Unavailable ordinary transform");
  const auto pose = Attitude(prim, time);
  // Work in a centred chart throughout, preserving sub-metre offsets.
  auto map = [&](GfVec3d local) {
    auto adjusted =
        enu(adjustment.Transform(stageAxes(pose.Transform(enu(local))))) * unit;
    return stageAxes(centre - origin + adjusted[0] * east +
                     adjusted[1] * north + adjusted[2] * up) /
           unit;
  };
  const auto zero = map(GfVec3d(0));
  GfMatrix4d matrix(1);
  for (int axis = 0; axis < 3; ++axis)
    matrix.SetRow3(axis, map(GfVec3d::Axis(axis)) - zero);
  matrix.SetTranslateOnly(zero);
  return matrix;
}
PXR_NAMESPACE_CLOSE_SCOPE
