#ifndef HEL_X360_MATERIAL_SHADOW_ENVELOPE_H
#define HEL_X360_MATERIAL_SHADOW_ENVELOPE_H
#include <stdint.h>
/* X3PM v1 wraps the unchanged official PlatformMaterialAsset payload.
   Return0 delegates legacy HELE to the existing strict SDK reader; unknown
   generic asset formats are never reinterpreted as material data. */
/* Caller supplies12 readable header bytes; total is the complete file length. */
static inline int hel_x360_material_envelope(const uint8_t h[12],uint32_t total,uint8_t* flags,uint32_t* payload_length){
 if(!h||!flags||!payload_length||total<12u)return -1;
 if(h[0]!='X'||h[1]!='3'||h[2]!='P'||h[3]!='M')return 0;
 uint32_t length=(uint32_t)h[8]|((uint32_t)h[9]<<8)|((uint32_t)h[10]<<16)|((uint32_t)h[11]<<24);
 if(h[4]!=1||(h[5]&~3u)||h[6]||h[7]||!length||length>1048576u||total!=length+12u)return -1;
 *flags=h[5];*payload_length=length;return 1;
}
#endif
