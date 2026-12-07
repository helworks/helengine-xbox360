#ifndef HEL_X360_PLANAR_SUBMIT_H
#define HEL_X360_PLANAR_SUBMIT_H
#include "x360_planar_plan.h"
#include "x360_planar_draw.h"
#ifdef __cplusplus
extern "C" {
#endif
#include "../../engine/math.h"
#include "xenia_guest.h"
#ifdef __cplusplus
}
#endif
typedef struct {HelMesh mesh;HelMat4 mvp,world;HelDrawParams lighting;uint32_t texture;} HelPlanarSubmitDraw;
/* Executes the already validated complete camera plan. No frame-owned mesh is
   retired or repurposed here; dynamic triangles are copied into fenced memory. */
static inline int hel_planar_submit(const HelPlanarPlan* plan,const HelPlanarObject* objects,const HelPlanarSubmitDraw* draws,const HelMat4* view_projection,const HelPlanarPlane* far_plane,float strength){
 if(!plan||!objects||!draws||!view_projection||!far_plane||!isfinite(strength)||strength<0||strength>1)return HEL_ERR_MESH_INVALID;
 if(!plan->count||strength==0)return HEL_OK;
 if(plan->count>HEL_PLANAR_MAX_RECEIVERS||plan->clipped_vertices>HEL_PLANAR_MAX_CLIPPED_VERTICES)return HEL_ERR_MESH_LIMIT;
 /* Includes conservative shader-kind transitions; the ring is1MiB and its
    existing half-ring frame guard remains authoritative. */
 if(plan->draws>4096u||hel_ring_available()<plan->draws*256u+1024u)return HEL_ERR_RING_FULL;
 int error=hel_planar_shadow_prepare(plan->clipped_vertices?plan->clipped_vertices*50u+plan->draws*4u:0u);
 if(error)return error;
 /* Native rendering is single-threaded. The CPU scratch is never referenced
    by the GPU; arena_write copies it before reuse across cameras. */
 static HelVertex chunk[HEL_PLANAR_CHUNK_VERTICES];
 for(unsigned r=0;r<plan->count;r++){
  const HelPlanarReceiver* receiver=&plan->receivers[r];const HelPlanarSubmitDraw* target=&draws[receiver->record];
  error=hel_draw_planar_shadow_range(target->mesh,&target->mvp,&target->world,&target->lighting,0,HEL_PLANAR_RECEIVER_MASK,receiver->first_index,receiver->index_count);if(error)return error;
  for(unsigned c=0;c<HEL_PLANAR_MAX_OBJECTS;c++){
   if(receiver->kind[c]==1){
    HelMat4 projected=hel_mul(receiver->projection,draws[c].world);projected=hel_mul(*view_projection,projected);
    error=hel_draw_planar_shadow(draws[c].mesh,&projected,0,0,0,HEL_PLANAR_CASTER_MASK);if(error)return error;
   }else if(receiver->kind[c]==2){
    unsigned used=0,written=0;
    for(unsigned i=0;i<objects[c].index_count;i+=3){
     HelPlanarPoint points[12];unsigned n=hel_planar_project_triangle(&objects[c],i,receiver,far_plane,points);
     for(unsigned j=0;j<n;j++){
      HelVertex v={0};v.x=points[j].x;v.y=points[j].y;v.z=points[j].z;v.ny=1;v.r=v.g=v.b=v.a=1;
      chunk[used++]=v;written++;
      if(used==HEL_PLANAR_CHUNK_VERTICES){error=hel_draw_planar_shadow_triangles(chunk,used,view_projection);if(error)return error;used=0;}
     }
    }
    if(written!=receiver->clipped[c])return HEL_ERR_MESH_INVALID;
    if(used){error=hel_draw_planar_shadow_triangles(chunk,used,view_projection);if(error)return error;}
   }
  }
  HelDrawParams shadowed=target->lighting;
  for(unsigned channel=0;channel<3;channel++)shadowed.light_color[channel]*=1.f-strength;
  error=hel_draw_planar_shadow_range(target->mesh,&target->mvp,&target->world,&shadowed,target->texture,HEL_PLANAR_RECEIVER_SHADE,receiver->first_index,receiver->index_count);if(error)return error;
  error=hel_draw_planar_shadow_range(target->mesh,&target->mvp,&target->world,&target->lighting,0,HEL_PLANAR_RECEIVER_CLEAR,receiver->first_index,receiver->index_count);if(error)return error;
 }
 return HEL_OK;
}
#endif
