/*
 * Boots the transpiled engine core inside the guest.
 *
 * Constructs the generated Core with the image's authored scene catalog,
 * native Xenos render managers and the XAM controller backend. The real
 * startup scene is loaded from the linked cooked-content archive and runs
 * its own components through the engine's frame loop.
 *
 * Every step logs a marker so a failure can be placed exactly:
 *   HEL core: constructing -> constructed -> initializing -> ready
 * and then per-frame counters from the first update and draw.
 *
 * This translation unit is compiled with the core's flags (hosted headers,
 * C++20), not the guest's freestanding flags; see tools/build.ps1.
 */
#include "Core.hpp"
#include "GeneratedRuntimeModuleRegistration.hpp"
#include "AssetSerializer.hpp"
#include "CoreInitializationOptions.hpp"
#include "IContentStreamSource.hpp"
#include "RuntimeTexture.hpp"
#include "TextureAsset.hpp"
#include "system/io/file-stream.hpp"
#include "PlatformInfo.hpp"
#include "RenderManager2D.hpp"
#include "RenderManager3D.hpp"

#include "../platform/xenia_guest/X360RenderManager2D.hpp"
#include "../platform/xenia_guest/X360RenderManager3D.hpp"
#include "../platform/xenia_guest/X360InputBackend.hpp"
#include "core_host.hpp"
#include "scene_catalog.hpp"
#include "RuntimeSceneCatalog.hpp"
#include "RuntimeSceneCatalogEntry.hpp"
#include "SceneLoadMode.hpp"
#include "SceneManager.hpp"
#include "runtime/array.hpp"

extern "C" {
void hel_log(const char *message);
void hel_log_u32(const char *label, unsigned int value);
unsigned int hel_heap_live_allocations(void);
unsigned int hel_heap_used_bytes(void);
unsigned int hel_video_width(void);
unsigned int hel_video_height(void);
}

namespace {

/* Serves the core from the archive linked into the image. The console has
   no file system, so a cooked asset is a span of read-only data rather than
   a file, and the generated FileStream has a constructor for exactly that.
   A request for something not staged is reported and answered with null,
   which is what the engine expects for a missing asset. */
class X360ContentStreamSource : public ::IContentStreamSource {
public:
    ::Stream *OpenRead(HeCppString assetPath) override {
        const uint8_t *data = nullptr;
        uint32_t size = 0;
        if (hel_content_open(assetPath.c_str(), &data, &size) != HEL_OK) {
            hel_log("HEL core: content not present in the image");
            hel_log(assetPath.c_str());
            misses++;
            return nullptr;
        }
        opened++;
        return new ::FileStream(data, (size_t)size);
    }

    unsigned int opened = 0;
    unsigned int misses = 0;
};

/* Turns the table the builder compiled into the image into the catalog the
   core resolves scene ids through. An image built without the editor links
   the stub instead, which reports no entries; that is not a failure, it is
   the case where the scene is built in code. */
::RuntimeSceneCatalog *BuildSceneCatalog() {
    std::size_t count = 0;
    const HEX360SceneCatalogEntry *entries = he_x360_scene_catalog_entries(&count);
    if (!entries || count == 0) {
        hel_log("HEL core: no authored scenes in this image");
        return new ::RuntimeSceneCatalog(new Array<::RuntimeSceneCatalogEntry *>(0));
    }
    hel_log_u32("HEL core: authored scenes in the catalog", (unsigned int)count);
    Array<::RuntimeSceneCatalogEntry *> *table =
        new Array<::RuntimeSceneCatalogEntry *>((int32_t)count);
    for (std::size_t index = 0; index < count; index++) {
        (*table)[(int32_t)index] = new ::RuntimeSceneCatalogEntry(
            HeCppString(entries[index].SceneId),
            HeCppString(entries[index].CookedRelativePath));
    }
    return new ::RuntimeSceneCatalog(table);
}

helengine::x360::X360RenderManager3D *g_render3d;
helengine::x360::X360RenderManager2D *g_render2d;
/// Owns the controller backend for the lifetime of the native engine instance.
helengine::x360::X360InputBackend *g_input;
X360ContentStreamSource *g_content;
::Core *g_core;
::PlatformInfo *g_platform;
::CoreInitializationOptions *g_options;
unsigned int g_frames;

} // namespace

extern "C" int hel_core_boot(void) {
    hel_log("HEL core: constructing");
    hel_log_u32("HEL core: heap allocations before", hel_heap_live_allocations());

    g_options = new ::CoreInitializationOptions();
    g_content = new X360ContentStreamSource();
    g_options->set_ContentStreamSource(g_content);
    g_options->set_SceneCatalog(BuildSceneCatalog());
    g_platform = new ::PlatformInfo(HeCppString("xbox360"),
                                    HeCppString("core-boot"));
    g_core = new ::Core(g_options);
    hel_log("HEL core: constructed");
    hel_log_u32("HEL core: heap allocations after construction",
                hel_heap_live_allocations());

    hel_log("HEL core: initializing");
    /* Native graphics and controller services must exist before the authored
       scene is initialized, since its startup components query both. */
    g_render3d = new helengine::x360::X360RenderManager3D();
    /* The engine reads the window size from the render manager. */
    g_render3d->AddWindow(0, (int32_t)hel_video_width(),
                          (int32_t)hel_video_height());
    g_render2d = new helengine::x360::X360RenderManager2D();
    g_input = new helengine::x360::X360InputBackend();
    g_core->Initialize(g_render3d, g_render2d, g_input, g_platform, g_options);
    ::RegisterGeneratedRuntimeModules(g_core);
    hel_log("HEL core: ready");
    hel_log_u32("HEL core: heap allocations after initialize",
                hel_heap_live_allocations());
    hel_log_u32("HEL core: heap bytes after initialize", hel_heap_used_bytes());

    /* An authored scene wins over the one built in code. The code-built scene
       exists so this target can be exercised without the editor; once the
       builder has cooked a real scene into the image, loading both would put
       two cameras in the object graph and draw the wrong one. */
    const char *const startupSceneId = he_x360_startup_scene_id();
    if (startupSceneId && startupSceneId[0] != '\0') {
        hel_log("HEL core: requesting the authored startup scene");
        hel_log(startupSceneId);
        /* The engine queues the load and materializes it at the next frame
           boundary, so nothing is read from the archive here; the counters
           that say whether it was found are logged after the first update. */
        g_core->get_SceneManager()->LoadScene(HeCppString(startupSceneId),
                                              ::SceneLoadMode::Single);
        hel_log("HEL core: authored scene load queued");
    } else {
        const int sceneError = hel_core_scene_build();
        if (sceneError != 0) {
            hel_log_u32("HEL core: scene build failed with",
                        (unsigned int)sceneError);
            return sceneError;
        }
    }
    hel_log_u32("HEL core: heap allocations after the scene",
                hel_heap_live_allocations());
    return 0;
}

::Core *hel_core_instance() { return g_core; }

helengine::x360::X360RenderManager3D *hel_core_render3d() { return g_render3d; }

/* The managed frame is split in two so the engine's draw calls land between
   the backend's clear and its present. Running Update and Draw together
   before the frame began would emit geometry that the clear then wipes. */
extern "C" int hel_core_update(double elapsed_seconds) {
    if (!g_core) {
        return 0;
    }
    hel_core_scene_update((float)elapsed_seconds);
    g_core->Update(elapsed_seconds);
    if (g_frames == 0) {
        hel_log("HEL core: first update returned");
        /* A queued scene is materialized during this update, so this is the
           first point at which the archive has been asked for it. */
        hel_log_u32("HEL core: content opened", g_content ? g_content->opened : 0u);
        hel_log_u32("HEL core: content missing", g_content ? g_content->misses : 0u);
    }
    return 0;
}

extern "C" int hel_core_draw(void) {
    if (!g_core) {
        return 0;
    }
    g_core->Draw();
    g_render2d->DrawDebugBuildIndicator();
    g_core->CompleteFrameBoundary();
    if (g_frames == 0) {
        hel_log("HEL core: first update and draw complete");
        hel_log_u32("HEL core: drawables drawn in the first frame",
                    g_render3d ? g_render3d->lastDrawnCount() : 0u);
        hel_log_u32("HEL core: drawables skipped in the first frame",
                    g_render3d ? g_render3d->lastSkippedCount() : 0u);
        /* What the engine itself recorded, which is only non-zero if the
           renderer's draw-call count is actually overridable. */
        hel_log_u32("HEL core: engine recorded draw calls",
                    (unsigned int)g_core->get_LastRenderManager3DDrawCallCount());
        hel_log_u32("HEL core: heap allocations after first frame",
                    hel_heap_live_allocations());
    }
    g_frames++;
    return 0;
}

/* The background the scene asked for, so the frame loop clears to the colour
   the author chose rather than a constant this port picked. Returns 0 when no
   camera clears colour, which leaves the caller's own value in place. */
extern "C" int hel_core_clear_color(float *rgba) {
    if (!g_render3d || !rgba) {
        return 0;
    }
    return g_render3d->resolveClearColor(rgba) ? 1 : 0;
}

extern "C" unsigned int hel_core_frames(void) { return g_frames; }

extern "C" void hel_core_shutdown(void) {
    if (!g_core) {
        return;
    }
    hel_log_u32("HEL core: frames run", g_frames);
    hel_log_u32("HEL core: content opened", g_content ? g_content->opened : 0u);
    hel_log_u32("HEL core: content missing", g_content ? g_content->misses : 0u);
    hel_log_u32("HEL core: 2D shapes drawn",
                g_render2d ? g_render2d->shapesDrawn() : 0u);
    hel_log_u32("HEL core: 2D shapes skipped",
                g_render2d ? g_render2d->shapesSkipped() : 0u);
    hel_log_u32("HEL core: 2D sprite requests",
                g_render2d ? g_render2d->spriteRequests() : 0u);
    hel_log_u32("HEL core: 2D sprites submitted",
                g_render2d ? g_render2d->spritesDrawn() : 0u);
    hel_log_u32("HEL core: 2D text runs requested",
                g_render2d ? g_render2d->textRequests() : 0u);
    hel_log_u32("HEL core: 2D text runs submitted",
                g_render2d ? g_render2d->textRunsSubmitted() : 0u);
    hel_log_u32("HEL core: 2D text runs skipped",
                g_render2d ? g_render2d->textRunsSkipped() : 0u);
    hel_log_u32("HEL core: 2D text glyphs submitted",
                g_render2d ? g_render2d->textGlyphsSubmitted() : 0u);
    g_core->Dispose();
    g_core = nullptr;
    hel_log("HEL core: disposed");
    hel_log_u32("HEL core: heap allocations after dispose",
                hel_heap_live_allocations());
}
