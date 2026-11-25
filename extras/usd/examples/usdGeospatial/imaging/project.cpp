// Copyright 2026 NVIDIA CORPORATION & AFFILIATES
// Licensed under the terms of the OpenUSD LICENSE.txt file.
// Read semantic GIS-order triples from stdin. Report a missing operation
// instead of silently substituting a ballpark datum shift.
#include <cmath>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <memory>
#include <proj.h>
#include <stdexcept>
#include <string>

using Projection = std::unique_ptr<PJ, decltype(&proj_destroy)>;
std::string ReadDefinition(char const *name) {
  std::ifstream stream(name);
  if (!stream)
    throw std::runtime_error("Cannot read CRS definition");
  return std::string(std::istreambuf_iterator<char>(stream), {});
}
int main(int argc, char **argv) {
  if (argc != 3) {
    std::cerr << "geospatialProject source.wkt target.wkt < coordinates.txt\n";
    return 2;
  }
  try {
    std::unique_ptr<PJ_CONTEXT, decltype(&proj_context_destroy)> context(
        proj_context_create(), proj_context_destroy);
    auto ctx = context.get();
    Projection source(proj_create(ctx, ReadDefinition(argv[1]).c_str()),
                      proj_destroy);
    Projection target(proj_create(ctx, ReadDefinition(argv[2]).c_str()),
                      proj_destroy);
    if (!source || !target || !proj_is_crs(source.get()) ||
        !proj_is_crs(target.get()))
      throw std::runtime_error("Expected two CRS definitions");
    const char *options[] = {"ALLOW_BALLPARK=NO", "ONLY_BEST=YES", nullptr};
    Projection raw(proj_create_crs_to_crs_from_pj(
                       ctx, source.get(), target.get(), nullptr, options),
                   proj_destroy);
    Projection operation(raw ? proj_normalize_for_visualization(ctx, raw.get())
                             : nullptr,
                         proj_destroy);
    if (!operation)
      throw std::runtime_error("No applicable complete operation");
    double x, y, z;
    while (std::cin >> x >> y >> z) {
      proj_errno_reset(operation.get());
      auto p = proj_trans(operation.get(), PJ_FWD, proj_coord(x, y, z, 0));
      if (proj_errno(operation.get()) || !std::isfinite(p.xyz.x) ||
          !std::isfinite(p.xyz.y) || !std::isfinite(p.xyz.z))
        throw std::runtime_error("Failed to transform coordinate");
      std::cout << std::setprecision(16) << p.xyz.x << ' ' << p.xyz.y << ' '
                << p.xyz.z << '\n';
    }
    if (!std::cin.eof())
      throw std::runtime_error("Invalid coordinate triple");
    Projection realized(proj_trans_get_last_used_operation(operation.get()),
                        proj_destroy);
    auto op = realized ? realized.get() : operation.get();
    auto pipeline = proj_as_proj_string(ctx, op, PJ_PROJ_5, nullptr);
    std::cerr << "PROJ " << proj_info().version << "\n"
              << (pipeline ? pipeline : "unavailable") << "\n";
    std::cerr << "accuracy_m " << proj_coordoperation_get_accuracy(ctx, op)
              << "\n";
  } catch (const std::exception &e) {
    std::cerr << e.what() << '\n';
    return 3;
  }
  return 0;
}
