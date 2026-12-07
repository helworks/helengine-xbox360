#include <cassert>
#include <cstdio>
#if __has_include("../src/platform/xenia_guest/x360_planar_plan.h")
#include "../src/platform/xenia_guest/x360_planar_plan.h"
#include "planar-model-fixtures/sphere_model.hpp"
#include "planar-model-fixtures/plane_model.hpp"
int main(){
 assert(hel_planar_light_active(1,1,0,1,.95f,40));
 assert(!hel_planar_light_active(0,1,0,1,.95f,40));assert(!hel_planar_light_active(1,0,0,1,.95f,40));
 assert(!hel_planar_light_active(1,1,1,1,.95f,40));assert(!hel_planar_light_active(1,1,0,0,.95f,40));
 assert(!hel_planar_light_active(1,1,0,1,0,40));assert(!hel_planar_light_active(1,1,0,1,.95f,0));
 assert(!hel_planar_light_active(1,1,0,1,NAN,40));
 HelMat4 identity={{1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1}};
 HelPlanarObject objects[65]={};
 for(unsigned i=0;i<25;i++){objects[i]={actual_sphere,325,actual_sphere_indices,1728,identity,1,1};objects[i].world.m[0]=objects[i].world.m[5]=objects[i].world.m[10]=1.6f;objects[i].world.m[12]=((int)(i%5)-2)*2.4f;objects[i].world.m[13]=.8f;objects[i].world.m[14]=((int)(i/5)-2)*2.4f;}
 objects[25]={actual_plane,4,actual_plane_indices,6,identity,0,1};objects[25].world.m[0]=objects[25].world.m[10]=14;
 objects[26]=objects[25];objects[26].world.m[13]=-1;
 float travel[]={.2f,-.8f,-.3f};HelPlanarPlane far={{0,0,1},40};HelPlanarPlan plan;
 assert(hel_planar_build_plan(objects,27,travel,&far,&plan)==0);
 assert(plan.count==2&&plan.draws==56&&plan.clipped_vertices==0);
 for(unsigned r=0;r<plan.count;r++){assert(plan.receivers[r].casters==25);for(unsigned c=0;c<25;c++)assert(plan.receivers[r].kind[c]==1);}
 objects[25].receives=objects[26].receives=0;assert(hel_planar_build_plan(objects,27,travel,&far,&plan)==0&&plan.count==0);
 objects[25].receives=1;for(unsigned i=0;i<25;i++)objects[i].casts=0;assert(hel_planar_build_plan(objects,27,travel,&far,&plan)==0&&plan.count==0);
 for(unsigned i=0;i<25;i++)objects[i].casts=1;
 far.d=0;assert(hel_planar_build_plan(objects,26,travel,&far,&plan)==0&&plan.count==1&&plan.clipped_vertices>0);
 assert(plan.clipped_vertices*50+plan.draws*4<2097152);
 assert(hel_planar_build_plan(objects,65,travel,&far,&plan)!=0);
 printf("X360_PLANAR_SCENE_PASS actual_sphere325v576t casters25 receivers2 fast_extra_draws56 clip_vertices=%u flags_optouts actual_geometry distance_partial bounded_reject\n",plan.clipped_vertices);
}
#else
int main(){puts("RED: X360 has no bounded real geometry shadow scene planner");return 1;}
#endif
