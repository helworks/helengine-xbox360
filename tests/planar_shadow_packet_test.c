/* Actual mesh.c draw path with only hardware IO stubbed; no replacement shading code. */
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
#include "../src/platform/xenia_guest/mesh.c"
static uint32_t words[4096], used, constant_start, constants_count;
static HelShaderKind selected;
static uint32_t regs[0x3000],draw_depth,draw_color,draw_cull,draw_stencil,draw_offset;
void hel_ring_put(uint32_t v){assert(used<4096);words[used++]=v;}
void hel_ring_reg(uint32_t i,uint32_t v){if(i<0x3000)regs[i]=v;}
void hel_ring_type3(uint32_t op,uint32_t count){if(op==PM4_SET_CONSTANT){constant_start=used;constants_count=count;} if(op==PM4_DRAW_INDX){draw_offset=used;draw_depth=regs[XE_GPU_REG_RB_DEPTHCONTROL];draw_color=regs[XE_GPU_REG_RB_COLOR_MASK];draw_cull=regs[XE_GPU_REG_PA_SU_SC_MODE_CNTL];draw_stencil=regs[0x210d];}}
int hel_ring_overflowed(void){return 0;}
uint32_t hel_ring_available(void){return 4096;}
uint32_t hel_video_width(void){return 1280;}
uint32_t hel_video_height(void){return 720;}
int hel_shaders_validate(void){return HEL_OK;}
void hel_shaders_emit_kind(HelShaderKind kind){selected=kind;}
void hel_shaders_frame_reset(void){}
int hel_texture_is_live(HelTexture t){return t==7;}
void hel_texture_bind(HelTexture t){assert(t==7);}
void hel_log(const char *s){(void)s;}
void hel_log_u32(const char *s,uint32_t v){(void)s;(void)v;}
int hel_phys_alloc(const char *name,uint32_t size,HelPhysBlock *p){(void)name;(void)size;(void)p;return HEL_ERR_PLATFORM_ALLOC;}
void hel_phys_free(HelPhysBlock *p){memset(p,0,sizeof(*p));}
int hel_shader_program_emit(const HelShaderProgram *p,const uint32_t *vs,uint32_t nv,const uint32_t *ps,uint32_t np,uint32_t available,HelShaderWordSink sink,void *context){(void)p;(void)vs;(void)nv;(void)ps;(void)np;(void)available;(void)sink;(void)context;return HEL_ERR_SHADER_INVALID;}
int hel_shader_mesh_constants(const HelShaderProgram *p,const float matrix[16],uint32_t constants[16]){(void)p;(void)matrix;(void)constants;return HEL_ERR_SHADER_INVALID;}

int main(void){
 g_mesh_count=1;g_meshes[0].block.virt=1;g_meshes[0].block.phys=0x10000;g_meshes[0].vertex_count=3;g_meshes[0].index_count=3;g_meshes[0].index_offset=256;
 HelMat4 m={{1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1}};
#if defined(HEL_PLANAR_SHADOW_API)
 HelDrawParams p={{.7f,.6f,.5f,1},{0,1,0},{.1f,.2f,.3f},{.5f,.6f,.7f}};
 for(unsigned pass=1;pass<=4;pass++){
  used=0;assert(hel_draw_planar_shadow(1,&m,&m,&p,0,pass)==HEL_OK);
  assert(draw_depth&1);assert(!(draw_depth&(1u<<2)));
  assert((pass==3)==(draw_color==15));assert(pass!=2||draw_cull==0);
  assert(pass==2?!(draw_depth&(1u<<1)):((draw_depth>>4)&7)==2);
  assert(((draw_depth>>8)&7)==(pass==1||pass==4?7:2));
  assert((draw_stencil&255)==(pass==3?2:1));
  assert(!(regs[XE_GPU_REG_RB_DEPTHCONTROL]&1));assert(regs[XE_GPU_REG_RB_COLOR_MASK]==15);
 }
 g_meshes[0].vertex_count=24;g_meshes[0].index_count=36;
 used=0;assert(hel_draw_planar_shadow_range(1,&m,&m,&p,0,HEL_PLANAR_RECEIVER_MASK,24,6)==HEL_OK);
 assert(words[draw_offset+2]==g_meshes[0].block.phys+g_meshes[0].index_offset+48);
 assert((words[draw_offset+3]&0x3FFFFFFFu)==6&&g_meshes[0].index_count==36&&g_meshes[0].index_offset==256);
 used=0;assert(hel_draw_planar_shadow(1,&m,0,0,0,HEL_PLANAR_CASTER_MASK)==HEL_OK);
 assert(words[draw_offset+2]==g_meshes[0].block.phys+g_meshes[0].index_offset&&(words[draw_offset+3]&0x3FFFFFFFu)==36);
 used=0;assert(hel_draw_planar_shadow_range(1,&m,&m,&p,0,HEL_PLANAR_RECEIVER_MASK,3,3)==HEL_ERR_MESH_INVALID&&used==0);
 assert(hel_draw_planar_shadow_range(1,&m,&m,&p,0,HEL_PLANAR_RECEIVER_MASK,36,6)==HEL_ERR_MESH_INVALID&&used==0);
 assert(hel_draw_planar_shadow_range(1,&m,&m,&p,0,HEL_PLANAR_RECEIVER_MASK,24,0)==HEL_ERR_MESH_INVALID&&used==0);
 used=0;assert(hel_draw_planar_shadow(1,&m,&m,&p,0,5)==HEL_ERR_MESH_INVALID&&used==0);
 puts("X360_PLANAR_PACKET_PASS phases4 stencil_union depth_equal_receiver no_depth_writes no_color_mask_draws full_state_restore invalid_before_emit receiver_range24_6_dma_correct fullmesh_caster36 odd_DMA_start_rejected");
#else
 assert(hel_draw_unlit(1,&m)==HEL_OK);
 if(!(draw_depth&1)){puts("RED: existing X360 draw has no receiver/caster stencil pass");return 1;}
#endif
}
