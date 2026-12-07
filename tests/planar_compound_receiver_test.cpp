#include <cassert>
#include <cstdio>
#include "../src/platform/xenia_guest/x360_planar_plan.h"
#include "planar-model-fixtures/sphere_model.hpp"
#include "planar-model-fixtures/cube_model.hpp"
int main(){
 HelMat4 identity={{1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1}};HelPlanarObject objects[4]={};
 for(unsigned i=0;i<3;i++){objects[i]={actual_sphere,325,actual_sphere_indices,1728,identity,1,1};objects[i].world.m[0]=objects[i].world.m[5]=objects[i].world.m[10]=1.6f;objects[i].world.m[12]=((int)i-1)*2.f;objects[i].world.m[13]=.9f;}
 objects[3]={actual_cube,24,actual_cube_indices,36,identity,1,1};objects[3].world.m[0]=8;objects[3].world.m[5]=.6f;objects[3].world.m[10]=5;objects[3].world.m[13]=-.3f;
 HelPlanarPlane far={{0,0,1},30};float travel[]={.2f,-.8f,-.3f};HelPlanarPlan plan;
 assert(!hel_planar_build_plan(objects,4,travel,&far,&plan));
 if(plan.count!=1){puts("RED: actual24vertex cube/platform has no planar top receiver; sphere receivers must remain absent");return 1;}
 assert(plan.receivers[0].record==3&&plan.receivers[0].casters==3&&plan.draws==6);
#ifdef HEL_PLANAR_RECEIVER_RANGE_API
 assert(plan.receivers[0].first_index==24&&plan.receivers[0].index_count==6);
 HelPlanarPlane plane;unsigned first=0,count=0;
 assert(!hel_planar_find_receiver(actual_sphere,325,actual_sphere_indices,1728,&identity,&plane,&first,&count));
 /* Disjoint top-index groups are outside the bounded receiver range profile. */
 uint16_t split[36];for(unsigned i=0;i<36;i++)split[i]=actual_cube_indices[i];
 for(unsigned i=0;i<3;i++){split[3+i]=actual_cube_indices[27+i];split[27+i]=actual_cube_indices[3+i];}
 assert(!hel_planar_find_receiver(actual_cube,24,split,36,&identity,&plane,&first,&count));
#endif
 puts("X360_COMPOUND_RECEIVER_PASS actual_cube_top_first24_count6 sphere_northpole_not_receiver contiguous_positive_area actual_geometry casters3 passes6");
}
