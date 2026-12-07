#ifndef HEL_X360_PLANAR_PLAN_H
#define HEL_X360_PLANAR_PLAN_H
#include "x360_planar_shadow.h"
#define HEL_PLANAR_MAX_OBJECTS 64u
#define HEL_PLANAR_MAX_RECEIVERS 8u
#define HEL_PLANAR_MAX_CLIPPED_VERTICES 40000u
#define HEL_PLANAR_CHUNK_VERTICES 1536u
static inline int hel_planar_light_active(int hierarchy_enabled,int shadows_enabled,int mode_disabled,float intensity,float strength,float distance){
 return hierarchy_enabled&&shadows_enabled&&!mode_disabled&&isfinite(intensity)&&intensity>0&&isfinite(strength)&&strength>0&&isfinite(distance)&&distance>0;
}
#define HEL_PLANAR_RECEIVER_RANGE_API 1
/* First prefer a wholly planar model. A compound model may instead expose one
   contiguous nondegenerate triangle group on its indexed local maximumY.
   The range uses original mesh indices; no new receiver geometry is invented. */
static inline int hel_planar_find_receiver(const HelPlanarPoint* vertices,unsigned count,const uint16_t* indices,unsigned index_count,const HelMat4* world,HelPlanarPlane* plane,unsigned* first,unsigned* range_count){
 if(!first||!range_count||!vertices||!indices||!world||!plane||!count||index_count<3||index_count%3)return 0;
 if(hel_planar_find_plane(vertices,count,indices,index_count,world,plane)){*first=0;*range_count=index_count;return 1;}
 float minimum=0,maximum=0;
 for(unsigned i=0;i<index_count;i++){
  if(indices[i]>=count||!hel_planar_finite(vertices[indices[i]])||!hel_planar_finite(hel_planar_transform(world,vertices[indices[i]])))return 0;
  float y=vertices[indices[i]].y;if(!i||y<minimum)minimum=y;if(!i||y>maximum)maximum=y;
 }
 double epsilon=1e-6*(1.+(double)maximum-minimum);unsigned start=index_count,end=0;int ended=0;
 for(unsigned i=0;i<index_count;i+=3){
  int top=1;for(unsigned j=0;j<3;j++)if(fabs((double)vertices[indices[i+j]].y-maximum)>epsilon)top=0;
  if(top){if(ended)return 0;if(start==index_count)start=i;end=i+3;}
  else if(start!=index_count)ended=1;
 }
 if(start==index_count||!hel_planar_find_plane(vertices,count,indices+start,end-start,world,plane))return 0;
 *first=start;*range_count=end-start;return 1;
}
/* References are borrowed only for the current camera. RuntimeModel owns data. */
typedef struct {const HelPlanarPoint* vertices;unsigned vertex_count;const uint16_t* indices;unsigned index_count;HelMat4 world;int casts,receives;} HelPlanarObject;
typedef struct {unsigned record,casters,first_index,index_count;HelPlanarPlane plane;HelMat4 projection;uint8_t kind[HEL_PLANAR_MAX_OBJECTS];unsigned clipped[HEL_PLANAR_MAX_OBJECTS];} HelPlanarReceiver;
typedef struct {unsigned count,draws,clipped_vertices;HelPlanarReceiver receivers[HEL_PLANAR_MAX_RECEIVERS];} HelPlanarPlan;
/* First clip above the receiver, then project and clip to the camera's authored
   view-depth shadow distance. Max four resulting triangles per source triangle. */
static inline unsigned hel_planar_project_triangle(const HelPlanarObject* object,unsigned offset,const HelPlanarReceiver* receiver,const HelPlanarPlane* far_plane,HelPlanarPoint out[12]){
 HelPlanarPoint input[3],clipped[6];
 for(unsigned i=0;i<3;i++)input[i]=hel_planar_transform(&object->world,object->vertices[object->indices[offset+i]]);
 unsigned count=hel_planar_clip_triangle(input,&receiver->plane,clipped),written=0;
 for(unsigned i=0;i<count;i+=3){
  HelPlanarPoint projected[3],far_clipped[6];for(unsigned j=0;j<3;j++)projected[j]=hel_planar_transform(&receiver->projection,clipped[i+j]);
  unsigned n=hel_planar_clip_triangle(projected,far_plane,far_clipped);
  for(unsigned j=0;j<n;j++)out[written++]=far_clipped[j];
 }
 return written;
}
/* 0=outside,1=existing mesh fast path,2=clipped world triangles; -1 invalid. */
static inline int hel_planar_classify(const HelPlanarObject* object,const HelPlanarReceiver* receiver,const HelPlanarPlane* far_plane){
 if(!object->vertices||!object->indices||!object->vertex_count||object->vertex_count>4096||!object->index_count||object->index_count>65535||object->index_count%3)return -1;
 int all_above=1,any_above=0,all_near=1,any_near=0;
 for(unsigned i=0;i<object->index_count;i++){
  if(object->indices[i]>=object->vertex_count)return -1;
  HelPlanarPoint p=hel_planar_transform(&object->world,object->vertices[object->indices[i]]);
  if(!hel_planar_finite(p))return -1;
  float a=hel_planar_distance(&receiver->plane,p);p=hel_planar_transform(&receiver->projection,p);float f=hel_planar_distance(far_plane,p);
  if(!isfinite(a)||!isfinite(f))return -1;
  if(a<0)all_above=0;else any_above=1;
  if(f<0)all_near=0;else any_near=1;
 }
 if(!any_above||!any_near)return 0;
 return all_above&&all_near?1:2;
}
/* Build every budget before issuing any shadow draw. */
static inline int hel_planar_build_plan(const HelPlanarObject* objects,unsigned count,const float travel[3],const HelPlanarPlane* far_plane,HelPlanarPlan* plan){
 if(!objects||!travel||!far_plane||!plan||count>HEL_PLANAR_MAX_OBJECTS)return -1;
 plan->count=plan->draws=plan->clipped_vertices=0;
 for(unsigned r=0;r<count;r++){
  if(!objects[r].receives)continue;
  HelPlanarReceiver receiver={0};receiver.record=r;
  if(!hel_planar_find_receiver(objects[r].vertices,objects[r].vertex_count,objects[r].indices,objects[r].index_count,&objects[r].world,&receiver.plane,&receiver.first_index,&receiver.index_count))continue;
  /* Xenos DMA index starts retain the existing4-byte alignment contract. */
  if(receiver.first_index&1u)return -1;
  hel_planar_face_light(&receiver.plane,travel);
  if(!hel_planar_projection(&receiver.plane,travel,&receiver.projection))continue;
  unsigned draw_count=0,clipped_count=0;
  for(unsigned c=0;c<count;c++){
   if(c==r||!objects[c].casts)continue;
   int kind=hel_planar_classify(&objects[c],&receiver,far_plane);if(kind<0)return -1;
   if(kind==2){
    HelPlanarPoint clipped[12];unsigned n=0;
    for(unsigned i=0;i<objects[c].index_count;i+=3){n+=hel_planar_project_triangle(&objects[c],i,&receiver,far_plane,clipped);if(n>HEL_PLANAR_MAX_CLIPPED_VERTICES)return -1;}
    receiver.clipped[c]=n;if(!n)kind=0;
    clipped_count+=n;draw_count+=(n+HEL_PLANAR_CHUNK_VERTICES-1)/HEL_PLANAR_CHUNK_VERTICES;
   }else if(kind==1)draw_count++;
   receiver.kind[c]=(uint8_t)kind;if(kind)receiver.casters++;
  }
  if(!receiver.casters)continue;
  if(plan->count>=HEL_PLANAR_MAX_RECEIVERS||clipped_count>HEL_PLANAR_MAX_CLIPPED_VERTICES-plan->clipped_vertices)return -1;
  plan->receivers[plan->count++]=receiver;plan->draws+=draw_count+3;plan->clipped_vertices+=clipped_count;
 }
 return 0;
}
#endif
