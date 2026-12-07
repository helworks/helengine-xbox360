#ifndef HEL_X360_PLANAR_SHADOW_H
#define HEL_X360_PLANAR_SHADOW_H
#include "../../engine/frame.h"
#include <math.h>
/* Pure world-space geometry shared by runtime and host tests. */
typedef struct { float x,y,z; } HelPlanarPoint;
typedef struct { float n[3],d; } HelPlanarPlane;
static inline int hel_planar_finite(HelPlanarPoint p){return isfinite(p.x)&&isfinite(p.y)&&isfinite(p.z);}
static inline HelPlanarPoint hel_planar_transform(const HelMat4* m,HelPlanarPoint p){
 HelPlanarPoint r={m->m[0]*p.x+m->m[4]*p.y+m->m[8]*p.z+m->m[12],m->m[1]*p.x+m->m[5]*p.y+m->m[9]*p.z+m->m[13],m->m[2]*p.x+m->m[6]*p.y+m->m[10]*p.z+m->m[14]};return r;
}
static inline float hel_planar_distance(const HelPlanarPlane* p,HelPlanarPoint v){return p->n[0]*v.x+p->n[1]*v.y+p->n[2]*v.z+p->d;}
static inline int hel_planar_find_plane(const HelPlanarPoint* vertices,unsigned count,const uint16_t* indices,unsigned index_count,const HelMat4* world,HelPlanarPlane* plane){
 if(!vertices||!indices||!world||!plane||count<3||index_count<3||index_count%3)return 0;
 for(unsigned i=0;i<16;i++)if(!isfinite(world->m[i]))return 0;
 if(world->m[3]!=0||world->m[7]!=0||world->m[11]!=0||world->m[15]!=1)return 0;
 for(unsigned i=0;i<index_count;i++)if(indices[i]>=count||!hel_planar_finite(vertices[indices[i]]))return 0;
 int found=0;HelPlanarPoint anchor={0,0,0};
 for(unsigned i=0;i<index_count&&!found;i+=3){
  HelPlanarPoint a=vertices[indices[i]],b=vertices[indices[i+1]],c=vertices[indices[i+2]];
  double local_b[3]={(double)b.x-a.x,(double)b.y-a.y,(double)b.z-a.z};
  double local_c[3]={(double)c.x-a.x,(double)c.y-a.y,(double)c.z-a.z};
  double b_world[3]={0},c_world[3]={0};
  for(unsigned r=0;r<3;r++)for(unsigned k=0;k<3;k++){b_world[r]+=(double)world->m[k*4+r]*local_b[k];c_world[r]+=(double)world->m[k*4+r]*local_c[k];}
  double n[3]={b_world[1]*c_world[2]-b_world[2]*c_world[1],b_world[2]*c_world[0]-b_world[0]*c_world[2],b_world[0]*c_world[1]-b_world[1]*c_world[0]};
  double len=sqrt(n[0]*n[0]+n[1]*n[1]+n[2]*n[2]);
  if(!isfinite(len))return 0;if(len<1e-8)continue;
  for(unsigned k=0;k<3;k++)plane->n[k]=(float)(n[k]/len);
  anchor=a;HelPlanarPoint world_anchor=hel_planar_transform(world,anchor);
  plane->d=(float)(-((double)plane->n[0]*world_anchor.x+(double)plane->n[1]*world_anchor.y+(double)plane->n[2]*world_anchor.z));
  if(!hel_planar_finite(world_anchor)||!isfinite(plane->d))return 0;found=1;
 }
 if(!found)return 0;
 for(unsigned i=0;i<index_count;i++){
  HelPlanarPoint p=vertices[indices[i]];
  if(!hel_planar_finite(hel_planar_transform(world,p)))return 0;
  double local[3]={(double)p.x-anchor.x,(double)p.y-anchor.y,(double)p.z-anchor.z},relative[3]={0};
  for(unsigned r=0;r<3;r++)for(unsigned k=0;k<3;k++)relative[r]+=(double)world->m[k*4+r]*local[k];
  double scale=1.+fabs(relative[0])+fabs(relative[1])+fabs(relative[2]);
  double distance=plane->n[0]*relative[0]+plane->n[1]*relative[1]+plane->n[2]*relative[2];
  if(!isfinite(distance)||fabs(distance)>1e-5*scale)return 0;
 }

 return 1;
}
static inline void hel_planar_face_light(HelPlanarPlane* p,const float travel[3]){
 if(p->n[0]*travel[0]+p->n[1]*travel[1]+p->n[2]*travel[2]>0){for(unsigned i=0;i<3;i++)p->n[i]=-p->n[i];p->d=-p->d;}
}
static inline int hel_planar_projection(const HelPlanarPlane* p,const float travel[3],HelMat4* result){
 float dot=p->n[0]*travel[0]+p->n[1]*travel[1]+p->n[2]*travel[2];
 if(!isfinite(dot)||fabsf(dot)<1e-5f)return 0;
 for(unsigned r=0;r<4;r++)for(unsigned c=0;c<4;c++){
  float value=r==c?1.f:0.f;if(r<3)value-=travel[r]*(c<3?p->n[c]:p->d)/dot;
  if(!isfinite(value))return 0;result->m[c*4+r]=value;
 }
 return 1;
}
/* Sutherland-Hodgman against the receiving halfspace. At most four polygon
   vertices (two triangles); no projection from below/behind the plane. */
static inline unsigned hel_planar_clip_triangle(const HelPlanarPoint input[3],const HelPlanarPlane* plane,HelPlanarPoint triangles[6]){
 HelPlanarPoint polygon[4];unsigned count=0;
 for(unsigned i=0;i<3;i++){
  HelPlanarPoint a=input[i],b=input[(i+1)%3];float da=hel_planar_distance(plane,a),db=hel_planar_distance(plane,b);
  if(!hel_planar_finite(a)||!isfinite(da)||!isfinite(db))return 0;
  if(da>=0)polygon[count++]=a;
  if((da>=0)!=(db>=0)){
   double t=(double)da/((double)da-(double)db);
   HelPlanarPoint p={(float)((double)a.x+t*((double)b.x-a.x)),(float)((double)a.y+t*((double)b.y-a.y)),(float)((double)a.z+t*((double)b.z-a.z))};
   if(!hel_planar_finite(p))return 0;polygon[count++]=p;
  }
 }
 if(count<3)return 0;
 unsigned n=0;for(unsigned i=1;i+1<count;i++){triangles[n++]=polygon[0];triangles[n++]=polygon[i];triangles[n++]=polygon[i+1];}return n;
}
#endif
