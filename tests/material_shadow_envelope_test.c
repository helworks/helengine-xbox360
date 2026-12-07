#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#if __has_include("../src/platform/xenia_guest/x360_material_shadow_envelope.h")
#include "../src/platform/xenia_guest/x360_material_shadow_envelope.h"
int main(int argc,char** argv){
 uint8_t h[12]={'X','3','P','M',1,3,0,0,32,0,0,0};uint32_t length=0;uint8_t flags=0;unsigned checks=0;
 for(unsigned f=0;f<4;f++){h[5]=f;assert(hel_x360_material_envelope(h,44,&flags,&length)==1&&flags==f&&length==32);checks++;}
 h[5]=4;assert(hel_x360_material_envelope(h,44,&flags,&length)==-1);h[5]=3;
 h[4]=0;assert(hel_x360_material_envelope(h,44,&flags,&length)==-1);h[4]=1;
 h[6]=1;assert(hel_x360_material_envelope(h,44,&flags,&length)==-1);h[6]=0;
 h[7]=1;assert(hel_x360_material_envelope(h,44,&flags,&length)==-1);h[7]=0;
 assert(hel_x360_material_envelope(h,43,&flags,&length)==-1);assert(hel_x360_material_envelope(h,45,&flags,&length)==-1);
 h[8]=0;assert(hel_x360_material_envelope(h,12,&flags,&length)==-1);h[8]=32;
 h[10]=17;assert(hel_x360_material_envelope(h,1114156,&flags,&length)==-1);
 memcpy(h,"HELE",4);assert(hel_x360_material_envelope(h,44,&flags,&length)==0);
 if(argc>1){
  for(unsigned bits=16;bits<=64;bits*=2)for(unsigned casts=0;casts<2;casts++)for(unsigned receives=0;receives<2;receives++){
   char path[2048];snprintf(path,sizeof(path),"%s/flags-%s-%s-%u.x3pm",argv[1],casts?"True":"False",receives?"True":"False",bits);
   FILE* file=fopen(path,"rb");assert(file);uint8_t bytes[1048588];size_t n=fread(bytes,1,sizeof(bytes),file);fclose(file);
   assert(hel_x360_material_envelope(bytes,(uint32_t)n,&flags,&length)==1&&flags==(casts|(receives<<1)));
   snprintf(path,sizeof(path),"%s/legacy-%u.hele",argv[1],bits);file=fopen(path,"rb");assert(file);uint8_t legacy[1048576];size_t old=fread(legacy,1,sizeof(legacy),file);fclose(file);
   assert(old==length&&!memcmp(bytes+12,legacy,old));checks+=2;
  }
 }
 printf("X360_MATERIAL_ENVELOPE_PASS flags4 version reserved length truncation trailing maxsize unknown_flags legacy_dispatch checks=%u\n",checks+9);
}
#else
int main(void){puts("RED: native X360 cannot decode shadow flags envelope");return 1;}
#endif
