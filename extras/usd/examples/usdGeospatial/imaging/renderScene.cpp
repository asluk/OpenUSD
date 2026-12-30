// Copyright 2026 NVIDIA Corporation
// Licensed under the terms in LICENSE.txt at https://openusd.org/license.

#ifdef _WIN32
#include <windows.h>
#include <GL/gl.h>
#pragma comment(lib, "opengl32.lib")
#else
#include "pxr/imaging/glf/testGLContext.h"
#endif
#include "pxr/imaging/glf/contextCaps.h"
#include "pxr/usdImaging/usdAppUtils/frameRecorder.h"
#include "pxr/usd/usdGeom/camera.h"
#include "pxr/usd/usd/stage.h"

PXR_NAMESPACE_USING_DIRECTIVE
int main(int argc, char **argv) {
    if (argc != 3)
        return 1;
#ifdef _WIN32
    HWND window = CreateWindowW(L"STATIC", L"Offscreen", WS_POPUP, 0, 0, 16, 16, nullptr,
                                nullptr, nullptr, nullptr);
    HDC dc = GetDC(window);
    PIXELFORMATDESCRIPTOR desc{};
    desc.nSize = sizeof(desc);
    desc.nVersion = 1;
    desc.dwFlags = PFD_SUPPORT_OPENGL | PFD_DRAW_TO_WINDOW | PFD_DOUBLEBUFFER;
    desc.iPixelType = PFD_TYPE_RGBA;
    desc.cColorBits = 32;
    desc.cDepthBits = 24;
    if (!SetPixelFormat(dc, ChoosePixelFormat(dc, &desc), &desc) ||
        !wglMakeCurrent(dc, wglCreateContext(dc)))
        return 2;
#else
    GlfTestGLContext::RegisterGLContextCallbacks();
    auto context = GlfTestGLContext::Create(nullptr);
    if (!context || !context->IsValid())
        return 2;
    GlfGLContext::MakeCurrent(context);
#endif
    GlfContextCaps::InitInstance();
    auto stage = UsdStage::Open(argv[1]);
    if (!stage)
        return 3;
    auto camera = UsdGeomCamera::Get(stage, SdfPath("/Camera"));
    UsdAppUtilsFrameRecorder recorder(TfToken("HdStormRendererPlugin"));
    recorder.SetImageWidth(1200);
    return recorder.Record(stage, camera, UsdTimeCode::Default(), argv[2]) ? 0 : 4;
}
