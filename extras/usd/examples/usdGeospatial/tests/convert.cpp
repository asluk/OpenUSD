// Copyright 2026 NVIDIA Corporation
// Licensed under the terms in LICENSE.txt at https://openusd.org/license.

#include <proj.h>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>

std::string Load(char const *name) {
    std::ifstream file(name);
    std::ostringstream text;
    text << file.rdbuf();
    return text.str();
}

int main(int argc, char **argv) {
    if (argc != 3)
        return 1;
    PJ *source = proj_create(nullptr, Load(argv[1]).c_str());
    PJ *target = proj_create(nullptr, Load(argv[2]).c_str());
    const char *options[] = {"ALLOW_BALLPARK=NO", nullptr};
    if (!source || !target)
        return 2;
    auto raw = proj_create_crs_to_crs_from_pj(nullptr, source, target, nullptr, options);
    if (!raw)
        return 3;
    auto operation = proj_normalize_for_visualization(nullptr, raw);
    if (!operation)
        return 4;
    double x, y, z;
    std::cout << std::setprecision(17);
    while (std::cin >> x >> y >> z) {
        proj_errno_reset(operation);
        auto p = proj_trans(operation, PJ_FWD, proj_coord(x, y, z, 0));
        if (proj_errno(operation))
            return 5;
        std::cout << p.xyz.x << ' ' << p.xyz.y << ' ' << p.xyz.z << '\n';
    }
    auto selected = proj_trans_get_last_used_operation(operation);
    if (selected) {
        std::cerr << proj_pj_info(selected).definition << '\n';
        proj_destroy(selected);
    }
    proj_destroy(operation);
    proj_destroy(raw);
    proj_destroy(target);
    proj_destroy(source);
}
