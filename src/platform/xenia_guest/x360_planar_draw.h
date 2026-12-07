#ifndef HEL_X360_PLANAR_DRAW_H
#define HEL_X360_PLANAR_DRAW_H
#include "../../engine/frame.h"
#ifdef __cplusplus
extern "C" {
#endif
/* Bounded opaque planar shadow passes. Receiver visibility is depth EQUAL;
   caster projection uses that stencil mask, never a screen-space blob. */
#define HEL_PLANAR_SHADOW_API 1
#define HEL_PLANAR_RECEIVER_MASK 1u
#define HEL_PLANAR_CASTER_MASK 2u
#define HEL_PLANAR_RECEIVER_SHADE 3u
#define HEL_PLANAR_RECEIVER_CLEAR 4u
int hel_draw_planar_shadow(HelMesh mesh, const HelMat4 *mvp, const HelMat4 *model,
    const HelDrawParams *params, uint32_t texture, uint32_t pass);
int hel_draw_planar_shadow_range(HelMesh mesh,const HelMat4 *mvp,const HelMat4 *model,
    const HelDrawParams *params,uint32_t texture,uint32_t pass,uint32_t first_index,uint32_t index_count);
/* Clipped world-space triangle data uses its own fixed 2MiB physical arena,
   reset only at the existing frame fence boundary. */
int hel_planar_shadow_prepare(uint32_t required_bytes);
int hel_draw_planar_shadow_triangles(const HelVertex *vertices,uint32_t count,const HelMat4 *mvp);


#ifdef __cplusplus
}
#endif
#endif
