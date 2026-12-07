/* Actual mesh.c draw path with only hardware IO stubbed; no replacement shading code. */
#include <assert.h>
#include <sys/mman.h>
#include <stdlib.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
#include "../src/platform/xenia_guest/mesh.c"
static uint32_t words[65536], used, constant_start, constants_count;
static HelShaderKind selected;
static unsigned shadow_shades;
static float shadow_ambient[3],shadow_direct[3];
static struct {uint32_t first,last;} ranges[1024];static unsigned range_count;
static uint32_t checksum(const uint8_t* p,uint32_t n){uint32_t hash=2166136261u;for(uint32_t i=0;i<n;i++)hash=(hash^p[i])*16777619u;return hash;}

static uint32_t regs[0x3000],draw_depth,draw_color,draw_cull,draw_stencil;
void hel_ring_put(uint32_t v){assert(used<65536);words[used++]=v;}
void hel_ring_reg(uint32_t i,uint32_t v){if(i<0x3000)regs[i]=v;}
void hel_ring_type3(uint32_t op,uint32_t count){if(op==PM4_SET_CONSTANT){constant_start=used;constants_count=count;} if(op==PM4_DRAW_INDX){draw_depth=regs[XE_GPU_REG_RB_DEPTHCONTROL];draw_color=regs[XE_GPU_REG_RB_COLOR_MASK];draw_cull=regs[XE_GPU_REG_PA_SU_SC_MODE_CNTL];draw_stencil=regs[0x210d];
if(g_shadow_arena.virt&&used>=3){uint32_t first=words[used-2]&~3u;if(first>=g_shadow_arena.phys&&first<g_shadow_arena.phys+g_shadow_arena.size){uint32_t count=(words[used-1]>>2)/12u;uint32_t last=first+count*50u;assert(range_count<1024&&last<=g_shadow_arena.phys+g_shadow_arena.size);for(unsigned k=0;k<range_count;k++)assert(last<=ranges[k].first||first>=ranges[k].last);ranges[range_count].first=first;ranges[range_count++].last=last;}}if((draw_stencil&255)==2&&draw_color==15){shadow_shades++;for(unsigned i=0;i<3;i++){union{uint32_t u;float f;} a={words[constant_start+1+40+i]},d={words[constant_start+1+44+i]};shadow_ambient[i]=a.f;shadow_direct[i]=d.f;}}}}
int hel_ring_overflowed(void){return 0;}
static uint32_t available_words=131072;
uint32_t hel_ring_available(void){return available_words;}
uint32_t hel_video_width(void){return 1280;}
uint32_t hel_video_height(void){return 720;}
int hel_shaders_validate(void){return HEL_OK;}
void hel_shaders_emit_kind(HelShaderKind kind){selected=kind;}
void hel_shaders_frame_reset(void){}
int hel_texture_is_live(HelTexture t){return t==7;}
void hel_texture_bind(HelTexture t){assert(t==7);}
void hel_log(const char *s){(void)s;}
void hel_log_u32(const char *s,uint32_t v){(void)s;(void)v;}
int hel_phys_alloc(const char *name,uint32_t size,HelPhysBlock *p){(void)name;void* memory=mmap(0,size,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS|MAP_32BIT,-1,0);if(memory==MAP_FAILED)return HEL_ERR_PLATFORM_ALLOC;assert((uintptr_t)memory<=UINT32_MAX);p->virt=(uint32_t)(uintptr_t)memory;p->phys=p->virt;p->size=size;return HEL_OK;}
void hel_phys_free(HelPhysBlock *p){memset(p,0,sizeof(*p));}
int hel_shader_program_emit(const HelShaderProgram *p,const uint32_t *vs,uint32_t nv,const uint32_t *ps,uint32_t np,uint32_t available,HelShaderWordSink sink,void *context){(void)p;(void)vs;(void)nv;(void)ps;(void)np;(void)available;(void)sink;(void)context;return HEL_ERR_SHADER_INVALID;}
int hel_shader_mesh_constants(const HelShaderProgram *p,const float matrix[16],uint32_t constants[16]){(void)p;(void)matrix;(void)constants;return HEL_ERR_SHADER_INVALID;}


#include "../src/platform/xenia_guest/x360_planar_submit.h"
#include "planar-model-fixtures/sphere_model.hpp"
#include "planar-model-fixtures/plane_model.hpp"
int main(void){
 HelMat4 identity=hel_identity();HelPlanarObject objects[64]={0};HelPlanarSubmitDraw draws[64]={0};
 g_mesh_count=2;for(unsigned i=0;i<2;i++){g_meshes[i].block.virt=1;g_meshes[i].block.phys=0x10000*(i+1);g_meshes[i].vertex_count=3;g_meshes[i].index_count=3;g_meshes[i].index_offset=256;}
 g_meshes[0].vertex_count=325;g_meshes[0].index_count=1728;
 g_meshes[1].vertex_count=4;g_meshes[1].index_count=6;
 for(unsigned i=0;i<25;i++){
  objects[i]=(HelPlanarObject){actual_sphere,325,actual_sphere_indices,1728,identity,1,1};objects[i].world.m[0]=objects[i].world.m[5]=objects[i].world.m[10]=1.6f;objects[i].world.m[12]=((int)(i%5)-2)*2.4f;objects[i].world.m[13]=.8f;objects[i].world.m[14]=((int)(i/5)-2)*2.4f;
  draws[i]=(HelPlanarSubmitDraw){1,identity,objects[i].world,{{.5f,.6f,.7f,1},{0,1,0},{.1f,.2f,.3f},{1,.9f,.8f}},0};
 }
 objects[25]=(HelPlanarObject){actual_plane,4,actual_plane_indices,6,identity,0,1};objects[25].world.m[0]=objects[25].world.m[10]=14;
 draws[25]=(HelPlanarSubmitDraw){2,identity,objects[25].world,{{.5f,.6f,.7f,1},{0,1,0},{.1f,.2f,.3f},{1,.9f,.8f}},0};
 float travel[]={.2f,-.8f,-.3f};HelPlanarPlane far={{0,0,1},40};HelPlanarPlan plan;
 assert(!hel_planar_build_plan(objects,26,travel,&far,&plan));assert(plan.count==1&&plan.draws==28&&plan.clipped_vertices==0);
 /* No dynamic allocation for the default Gallery path. */
 assert(hel_planar_submit(&plan,objects,draws,&identity,&far,.95f)==HEL_OK);assert(!g_shadow_arena.virt&&g_shadow_used==0);
 assert(g_draw_count==28&&!(regs[XE_GPU_REG_RB_DEPTHCONTROL]&1));
 assert(shadow_shades==1);for(unsigned i=0;i<3;i++){assert(fabsf(shadow_ambient[i]-draws[25].lighting.ambient[i])<1e-7f);assert(fabsf(shadow_direct[i]-draws[25].lighting.light_color[i]*.05f)<1e-6f);}
 /* Partial distance clipping exercises the real physical arena copy/draw path. */
 far.d=0;assert(!hel_planar_build_plan(objects,26,travel,&far,&plan));assert(plan.clipped_vertices>0);
 assert(hel_planar_submit(&plan,objects,draws,&identity,&far,.95f)==HEL_OK);assert(g_shadow_used>0&&g_shadow_used<=HEL_SHADOW_ARENA_BYTES);
 uint32_t prefix_bytes=g_shadow_used,prefix_hash=checksum((const uint8_t*)(uintptr_t)g_shadow_arena.virt,prefix_bytes);
 objects[26]=objects[25];objects[26].world.m[13]=-1;draws[26]=draws[25];draws[26].world=objects[26].world;
 assert(!hel_planar_build_plan(objects,27,travel,&far,&plan)&&plan.count==2&&plan.clipped_vertices>0);
 unsigned ranges_before=range_count;assert(hel_planar_submit(&plan,objects,draws,&identity,&far,.95f)==HEL_OK);assert(range_count>ranges_before&&g_shadow_used>prefix_bytes);
 /* A second camera in the same frame must append, not reset/overwrite. */
 uint32_t camera_end=g_shadow_used;ranges_before=range_count;
 assert(hel_planar_submit(&plan,objects,draws,&identity,&far,.95f)==HEL_OK);assert(range_count>ranges_before&&g_shadow_used>camera_end);
 assert(checksum((const uint8_t*)(uintptr_t)g_shadow_arena.virt,prefix_bytes)==prefix_hash);
 uint32_t used_before=used;available_words=0;assert(hel_planar_submit(&plan,objects,draws,&identity,&far,.95f)==HEL_ERR_RING_FULL&&used==used_before);available_words=131072;
 used_before=used;assert(hel_planar_submit(&plan,objects,draws,&identity,&far,0)==HEL_OK&&used==used_before);
 hel_ui_frame_reset();assert(g_shadow_used==0);munmap((void*)(uintptr_t)g_shadow_arena.virt,g_shadow_arena.size);
 puts("X360_PLANAR_SUBMIT_PASS actual25casters receiver28draws fast_no_alloc real_clipped_physical_copy distance_partial ring_reject_before_emit strength0_no_draw fence_boundary_reset state_restored two_receivers_two_cameras_GPU_ranges_disjoint prefix_immutable");
}
