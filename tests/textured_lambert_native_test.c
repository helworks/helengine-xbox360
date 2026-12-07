/* Actual mesh.c draw path with only hardware IO stubbed; no replacement shading code. */
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
#include "../src/platform/xenia_guest/mesh.c"
static uint32_t words[4096], used, constant_start, constants_count;
static HelShaderKind selected;
void hel_ring_put(uint32_t v){assert(used<4096);words[used++]=v;}
void hel_ring_reg(uint32_t i,uint32_t v){(void)i;(void)v;}
void hel_ring_type3(uint32_t op,uint32_t count){if(op==PM4_SET_CONSTANT){constant_start=used;constants_count=count;}}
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
static float constant(unsigned i){union{uint32_t u;float f;}v={words[constant_start+1+i]};return v.f;}
static HelMat4 scale(float x,float y,float z){HelMat4 m={{x,0,0,0,0,y,0,0,0,0,z,0,0,0,0,1}};return m;}
static void transformed(const HelMat4 *m,const double n[3],double result[3]){
    double len=0;for(unsigned r=0;r<3;++r){result[r]=0;for(unsigned c=0;c<3;++c)result[r]+=m->m[c*4+r]*n[c];len+=result[r]*result[r];}
    len=sqrt(len);for(unsigned r=0;r<3;++r)result[r]/=len;
}
static void check_normal(float sx,float sy,float sz){
    const double n[3]={0.7071067811865475244,0.7071067811865475244,0};
    HelMat4 model=scale(sx,sy,sz),normal;assert(hel_lambert_normal_matrix(&model,&normal));
    double result[3];transformed(&normal,n,result);double x=n[0]/sx,y=n[1]/sy,z=n[2]/sz;double length=sqrt(x*x+y*y+z*z);
    assert(fabs(result[0]-x/length)<1e-6&&fabs(result[1]-y/length)<1e-6&&fabs(result[2]-z/length)<1e-6);
    for(unsigned i=0;i<16;++i)assert(isfinite(normal.m[i])&&fabs(normal.m[i])<=1);
}
int main(void){
    check_normal(4,1,.1f);check_normal(-4,1,.1f);check_normal(7,7,7);check_normal(1e-12f,1,1e12f);
    /* Rotation with nonuniform scale: normal remains perpendicular to both transformed tangents. */
    HelMat4 model={{0,0,-4,0,0,1,0,0,.1f,0,0,0,0,0,0,1}},normal;
    assert(hel_lambert_normal_matrix(&model,&normal));double n[3]={1,1,0},result[3];transformed(&normal,n,result);
    assert(fabs(result[0])<1e-6&&result[1]>.96&&result[2]<-.24);
    g_mesh_count=1;g_meshes[0].block.virt=1;g_meshes[0].block.phys=0x10000;g_meshes[0].vertex_count=3;g_meshes[0].index_count=3;g_meshes[0].index_offset=256;
    HelMat4 mvp=scale(1,1,1);model=scale(4,1,.1f);HelDrawParams p={{.8f,.6f,.4f,1},{0,1,0},{.1f,.2f,.3f},{.5f,.6f,.7f}};
    assert(hel_draw_textured_lit(1,&mvp,&model,&p,7)==HEL_OK);assert(selected==HEL_SHADER_TEXTURED_LIT&&constants_count==53);
    assert(fabs(constant(16)-.025f)<1e-6&&fabs(constant(21)-.1f)<1e-6&&fabs(constant(26)-1)<1e-6);
    assert(constant(32)==.8f&&constant(35)==1&&constant(37)==1&&constant(40)==.1f&&constant(43)==1&&constant(44)==.5f&&constant(47)==0);
    assert(hel_draw_textured(1,&mvp,&model,&p,7)==HEL_OK&&selected==HEL_SHADER_TEXTURED);
    assert(hel_draw_shaded(1,&mvp,&model,&p)==HEL_OK&&selected==HEL_SHADER_SHADED);
    assert(hel_draw_unlit(1,&mvp)==HEL_OK&&selected==HEL_SHADER_UNLIT);
    assert(draw(&g_meshes[0],&mvp,0,0,0,1,7,0)==HEL_OK&&selected==HEL_SHADER_TEXTURED);
    used=0;model=scale(0,1,1);assert(hel_draw_textured_lit(1,&mvp,&model,&p,7)==HEL_ERR_MESH_INVALID&&used==0);
    model=scale(1,1,1);model.m[0]=INFINITY;assert(hel_draw_textured_lit(1,&mvp,&model,&p,7)==HEL_ERR_MESH_INVALID&&used==0);
    model=scale(1,1,1);model.m[2]=NAN;assert(hel_draw_textured_lit(1,&mvp,&model,&p,7)==HEL_ERR_MESH_INVALID&&used==0);
    model=scale(1,1,1);model.m[3]=.1f;assert(hel_draw_textured_lit(1,&mvp,&model,&p,7)==HEL_ERR_MESH_INVALID&&used==0);
    assert(hel_draw_textured_lit(1,&mvp,&model,&p,0)==HEL_ERR_MESH_INVALID&&used==0);
    puts("X360_TEXTURED_LAMBERT_NATIVE_PASS normals=oblique,mirror,rotation,extreme_scale packets=52constantbank reject_before_emit=1 legacy_ui_unlit_shaded_preserved=1");
}
