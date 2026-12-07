/* Native Lambert normal transform. No allocation or ring mutation. */
#ifndef HEL_X360_LAMBERT_NORMAL_H
#define HEL_X360_LAMBERT_NORMAL_H
#include <float.h>
#include "../../engine/frame.h"
static inline int hel_lambert_normal_matrix(const HelMat4 *model, HelMat4 *normal) {
    if (!model || !normal) return 0;
    for (unsigned k=0;k<16;++k) {
        const double v=model->m[k];
        if (!(v==v && v<=DBL_MAX && v>=-DBL_MAX)) return 0;
    }
    if (model->m[3]!=0 || model->m[7]!=0 || model->m[11]!=0 || model->m[15]!=1) return 0;
    const double a=model->m[0], b=model->m[4], c=model->m[8];
    const double d=model->m[1], e=model->m[5], f=model->m[9];
    const double g=model->m[2], h=model->m[6], i=model->m[10];
    const double cofactor[9]={e*i-f*h, f*g-d*i, d*h-e*g,
        c*h-b*i, a*i-c*g, b*g-a*h, b*f-c*e, c*d-a*f, a*e-b*d};
    const double determinant=a*cofactor[0]+b*cofactor[1]+c*cofactor[2];
    if (determinant==0 || !(determinant==determinant)) return 0;
    double largest=0;
    for(unsigned k=0;k<9;++k) {
        const double v=cofactor[k]<0 ? -cofactor[k] : cofactor[k];
        if(v>largest) largest=v;
    }
    if (!(largest>0 && largest<=DBL_MAX)) return 0;
    /* Keep every coefficient bounded; GPU normalization removes this positive
       common magnitude. Determinant sign preserves mirrored transforms. */
    const double scale=(determinant<0 ? -1.0 : 1.0)/largest;
    for(unsigned k=0;k<16;++k) normal->m[k]=0;
    for(unsigned row=0;row<3;++row) for(unsigned column=0;column<3;++column)
        normal->m[column*4+row]=(float)(cofactor[row*3+column]*scale);
    normal->m[15]=1;
    return 1;
}
#endif
