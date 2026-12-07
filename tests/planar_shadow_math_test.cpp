#include <cassert>
#include <cmath>
#include <cstdio>
#include <cfloat>
#if __has_include("../src/platform/xenia_guest/x360_planar_shadow.h")
#include "../src/platform/xenia_guest/x360_planar_shadow.h"
int main(){
 HelMat4 identity={{1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1}};
 HelPlanarPoint v[]={{-1,0,-1},{1,0,-1},{1,0,1},{-1,0,1}};uint16_t indices[]={0,2,1,0,3,2};HelPlanarPlane p;
 assert(hel_planar_find_plane(v,4,indices,6,&identity,&p));
 float direction[]={.3f,-.8f,.2f};hel_planar_face_light(&p,direction);HelMat4 projection;assert(hel_planar_projection(&p,direction,&projection));
 for(unsigned i=0;i<10000;i++){
  HelPlanarPoint a={(float)((int)i%47-20)/7.f,(float)(i%101)/13.f,(float)((int)i%53-25)/11.f};
  auto b=hel_planar_transform(&projection,a);float t=-hel_planar_distance(&p,a)/(p.n[0]*direction[0]+p.n[1]*direction[1]+p.n[2]*direction[2]);
  assert(std::fabs(b.x-(a.x+t*direction[0]))<2e-5&&std::fabs(b.y)<2e-5&&std::fabs(b.z-(a.z+t*direction[2]))<2e-5);
 }
 float grazing[]={1,0,0};assert(!hel_planar_projection(&p,grazing,&projection));
 HelPlanarPoint cross[]={{0,1,0},{1,-1,0},{0,1,1}},out[6];unsigned count=hel_planar_clip_triangle(cross,&p,out);assert(count==6);
 for(unsigned i=0;i<count;i++)assert(hel_planar_distance(&p,out[i])>=-1e-6f);
 HelPlanarPoint below[]={{0,-1,0},{1,-1,0},{0,-1,1}};assert(hel_planar_clip_triangle(below,&p,out)==0);
 HelMat4 transformed={{0,0,-2,0,0,3,0,4,0,0,0,1}}; // overwritten below to explicit affine scale+translation
 transformed=identity;transformed.m[0]=-2;transformed.m[5]=3;transformed.m[10]=4;transformed.m[12]=7;transformed.m[13]=2;transformed.m[14]=-3;
 assert(hel_planar_find_plane(v,4,indices,6,&transformed,&p));
 for(unsigned i=0;i<4;i++)assert(std::fabs(hel_planar_distance(&p,hel_planar_transform(&transformed,v[i])))<1e-5);
 v[3].y=.1f;assert(!hel_planar_find_plane(v,4,indices,6,&identity,&p));
 v[3].y=NAN;assert(!hel_planar_find_plane(v,4,indices,6,&identity,&p));
 HelPlanarPoint warped[]={{-1,0,-1},{1,0,-1},{1,0,1},{-1,.1f,1}};HelMat4 shifted=identity;shifted.m[12]=10000;
 assert(!hel_planar_find_plane(warped,4,indices,6,&identity,&p));assert(!hel_planar_find_plane(warped,4,indices,6,&shifted,&p));
 HelPlanarPlane yplane={{0,1,0},0};HelPlanarPoint huge[]={{FLT_MAX,1,0},{-FLT_MAX,-1,0},{0,1,1}};
 count=hel_planar_clip_triangle(huge,&yplane,out);for(unsigned i=0;i<count;i++)assert(hel_planar_finite(out[i]));
 HelPlanarPoint extreme[]={{0,0,0},{2,0,0},{0,0,1}};uint16_t tri[]={0,1,2};HelMat4 extremeWorld=identity;extremeWorld.m[0]=FLT_MAX;
 assert(!hel_planar_find_plane(extreme,3,tri,3,&extremeWorld,&p));
 puts("X360_PLANAR_MATH_PASS ray_plane10000 transformed_mirrored_plane nonplanar_nonfinite_reject grazing_reject above_below_cross_clip");
}
#else
int main(){puts("RED: X360 has no real plane/triangle clipping projection operation");return 1;}
#endif
