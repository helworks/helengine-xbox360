/* Captures the real mesh/texture backend's commands and allocations. No GPU or emulator is used. */
#ifndef _WIN32
#define _GNU_SOURCE
#include <sys/mman.h>
#else
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#endif
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "../src/platform/xenia_guest/xenia_guest.h"
#include "../src/platform/xenia_guest/xenos_regs.h"

static uint32_t words[8192], word_count, allocations, frees;
static HelPhysBlock ui_block, mesh_block;
static int fail_upload, fail_shader;
static HelShaderKind kind;

int hel_phys_alloc(const char *name, uint32_t size, HelPhysBlock *out) {
    if (fail_upload) return HEL_ERR_PLATFORM_ALLOC;
#ifdef _WIN32
    void *memory = VirtualAlloc((void *)(uintptr_t)(0x10000000u + allocations * 0x200000u), size, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    if (!memory) return HEL_ERR_PLATFORM_ALLOC;
#else
    void *memory = mmap(0, size, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_32BIT, -1, 0);
    if (memory == MAP_FAILED) return HEL_ERR_PLATFORM_ALLOC;
#endif
    assert((uintptr_t)memory <= UINT32_MAX);
    *out = (HelPhysBlock){(uint32_t)(uintptr_t)memory, 0x01000000u + allocations * 0x200000u, size};
    if (!strcmp(name, "ui")) ui_block = *out;
    if (!strcmp(name, "mesh")) mesh_block = *out;
    ++allocations;
    return HEL_OK;
}
void hel_phys_free(HelPhysBlock *block) {
#ifdef _WIN32
    assert(VirtualFree((void *)(uintptr_t)block->virt, 0, MEM_RELEASE));
#else
    assert(!munmap((void *)(uintptr_t)block->virt, block->size));
#endif
    memset(block, 0, sizeof(*block)); ++frees;
}
void hel_log(const char *text) { (void)text; }
void hel_log_u32(const char *text, uint32_t value) { (void)text; (void)value; }
void hel_ring_put(uint32_t value) { assert(word_count < 8192); words[word_count++] = value; }
void hel_ring_reg(uint32_t reg, uint32_t value) { hel_ring_put(XE_PACKET_TYPE0(reg, 1)); hel_ring_put(value); }
void hel_ring_type3(uint32_t op, uint32_t count) { hel_ring_put(XE_PACKET_TYPE3(op, count)); }
uint32_t hel_video_width(void) { return 640; }
uint32_t hel_video_height(void) { return 480; }
uint32_t hel_ring_available(void) { return 8192 - word_count; }
int hel_ring_overflowed(void) { return 0; }
int hel_shaders_validate(void) { return fail_shader ? HEL_ERR_SHADER_INVALID : HEL_OK; }
void hel_shaders_emit_kind(HelShaderKind value) { kind = value; }
void hel_shaders_frame_reset(void) {}
int hel_shader_mesh_constants(const HelShaderProgram *p, const float m[16], uint32_t c[16]) { (void)p; (void)m; (void)c; return 1; }
int hel_shader_program_emit(const HelShaderProgram *p, const uint32_t *v, uint32_t vc, const uint32_t *ps, uint32_t pc, uint32_t available, HelShaderWordSink sink, void *context) {
    (void)p; (void)v; (void)vc; (void)ps; (void)pc; (void)available; (void)sink; (void)context; assert(0); return 1;
}
static int contains(uint32_t a, uint32_t b) {
    for (uint32_t i = 0; i + 1 < word_count; ++i) if (words[i] == a && words[i + 1] == b) return 1;
    return 0;
}
static uint32_t bits(float value) { uint32_t word; memcpy(&word, &value, 4); return word; }
static void check_draw(int depth, int blend) {
    assert(contains(XE_PACKET_TYPE0(XE_GPU_REG_RB_DEPTHCONTROL, 1), depth ? 0x16u : 0));
    assert(contains(XE_PACKET_TYPE0(XE_GPU_REG_RB_BLENDCONTROL0, 1), blend ? XE_BLEND_ALPHA_OVER : XE_BLEND_OPAQUE));
    assert(contains(XE_PACKET_TYPE3(PM4_DRAW_INDX, 4), 0));
}
int main(void) {
    HelVertex vertices[3] = {{0}};
    vertices[0].u = .25f; vertices[0].v = .75f;
    uint16_t indices[] = {0, 1, 2};
    HelMesh mesh = 0;
    assert(hel_mesh_create(vertices, 3, indices, 3, &mesh) == HEL_OK);
    assert(((uint32_t *)(uintptr_t)mesh_block.virt)[6] == bits(.25f));
    assert(((uint32_t *)(uintptr_t)mesh_block.virt)[7] == bits(.75f));
    const uint8_t rgba[] = {17, 39, 201, 255};
    HelTexture texture = 0;
    assert(hel_texture_create(rgba, 1, 1, &texture) == HEL_OK);
    assert(hel_texture_is_live(texture));
    HelMat4 matrix = {{1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1}};
    HelDrawParams params = {{.125f,.25f,.5f,1},{0,0,1},{1,1,1},{1,1,1}};
    word_count = 0;
    assert(hel_draw_textured(mesh, &matrix, &matrix, &params, texture) == HEL_OK);
    assert(kind == HEL_SHADER_TEXTURED); check_draw(1, 0);
    uint32_t fetch = 0;
    while (fetch < word_count && words[fetch] != XE_PACKET_TYPE0(XE_GPU_REG_SHADER_CONSTANT_FETCH_00_0 + 6, 6)) ++fetch;
    assert(fetch + 6 < word_count);
    assert(((words[fetch + 1] >> 10) & 7u) == XE_TEX_CLAMP_TO_EDGE);
    assert(((words[fetch + 1] >> 13) & 7u) == XE_TEX_CLAMP_TO_EDGE);
    assert(((words[fetch + 4] >> 19) & 3u) == XE_TEX_FILTER_LINEAR);
    assert(((words[fetch + 4] >> 21) & 3u) == XE_TEX_FILTER_LINEAR);
    assert(((words[fetch + 4] >> 23) & 3u) == XE_TEX_FILTER_BASEMAP);
    assert(contains(3u | mesh_block.phys, XE_ENDIAN_8IN32 | ((3u * 12u) << 2)));
    uint32_t constant = 0;
    while (constant < word_count && words[constant] != XE_PACKET_TYPE3(PM4_SET_CONSTANT, 53)) ++constant;
    assert(constant + 53 < word_count);
    for (uint32_t i = 0; i < 4; ++i) assert(words[constant + 2 + 32 + i] == bits(params.base_color[i]));
    word_count = 0;
    assert(hel_ui_arena_init() == HEL_OK);
    assert(hel_draw_ui_textured(vertices, 3, indices, 3, &matrix, &params, texture) == HEL_OK);
    assert(kind == HEL_SHADER_TEXTURED); check_draw(0, 1);
    word_count = 0;
    assert(hel_draw_shaded(mesh, &matrix, &matrix, &params) == HEL_OK);
    assert(kind == HEL_SHADER_SHADED); check_draw(1, 0);
    for (uint32_t i = 0; i < word_count; ++i) assert(words[i] != XE_PACKET_TYPE0(XE_GPU_REG_SHADER_CONSTANT_FETCH_00_0 + 6, 6));
    word_count = 0;
    assert(hel_draw_textured(mesh, &matrix, &matrix, &params, 0) == HEL_ERR_MESH_INVALID && word_count == 0);
    assert(hel_draw_textured(mesh, 0, &matrix, &params, texture) == HEL_ERR_MESH_INVALID && word_count == 0);
    fail_shader = 1;
    assert(hel_draw_textured(mesh, &matrix, &matrix, &params, texture) == HEL_ERR_SHADER_INVALID && word_count == 0);
    fail_shader = 0;
    assert(hel_draw_unlit(mesh, &matrix) == HEL_OK && kind == HEL_SHADER_UNLIT);
    for (uint32_t i = 0; i < word_count; ++i) assert(words[i] != XE_PACKET_TYPE0(XE_GPU_REG_SHADER_CONSTANT_FETCH_00_0 + 6, 6));
    word_count = 0;
    fail_upload = 1;
    HelTexture failed = 0;
    assert(hel_texture_create(rgba, 1, 1, &failed) == HEL_ERR_PLATFORM_ALLOC);
    assert(hel_draw_textured(mesh, &matrix, &matrix, &params, failed) == HEL_ERR_MESH_INVALID && word_count == 0);
    fail_upload = 0;
    uint32_t before = frees;
    hel_texture_release(texture); hel_texture_release(texture);
    assert(!hel_texture_is_live(texture) && frees == before);
    assert(hel_draw_textured(mesh, &matrix, &matrix, &params, texture) == HEL_ERR_MESH_INVALID && word_count == 0);
    hel_texture_collect_retired(); hel_texture_collect_retired();
    assert(frees == before + 1);
    hel_mesh_release(mesh); hel_mesh_collect_retired(); hel_texture_release_all();
    /* The frame arena is process-owned; release the host fixture's remaining allocation. */
    hel_phys_free(&ui_block);
    assert(allocations == frees);
    puts("X360_TEXTURED_MESH_PASS depth=1 blend=opaque c8=exact ui_alternation=1 upload_failure=1 retirement=1");
    return 0;
}
