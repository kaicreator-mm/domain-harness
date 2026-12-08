/* Scalar reference derived from MIT-licensed llama.cpp ggml-quants.c at
 * e18d1b21505423004e48b85403e3c699407e97c1, blob 40ffe1e6bfda4797708607684c0de332aec3e06e.
 * Independent reference for packed-block fixtures, not a native llama.cpp kernel. */
#include <stdint.h>
#include <string.h>
static float half_at(const uint8_t *p) { _Float16 x; memcpy(&x,p,2); return (float)x; }
static void sm(int j,const uint8_t *q,int *d,int *m) {
    if(j<4){*d=q[j]&63;*m=q[j+4]&63;}
    else {*d=(q[j+4]&15)|((q[j-4]>>6)<<4);*m=(q[j+4]>>4)|((q[j]>>6)<<4);}
}
void ref_dequant(int type,const uint8_t *x,float *y,int n) {
    if(type==2) { for(int i=0;i<n;i++,x+=18,y+=32) {float d=half_at(x);for(int j=0;j<16;j++){y[j]=((x[j+2]&15)-8)*d;y[j+16]=((x[j+2]>>4)-8)*d;}} }
    if(type==12) { for(int i=0;i<n;i++,x+=144,y+=256){float d=half_at(x),m=half_at(x+2);for(int j=0;j<8;j++){int s,t;sm(j,x+4,&s,&t);float ds=d*s,ms=m*t;for(int l=0;l<32;l++){int q=x[16+(j/2)*32+l];y[j*32+l]=ds*((j%2)?q>>4:q&15)-ms;}}} }
    if(type==14) {for(int i=0;i<n;i++,x+=210,y+=256){float d=half_at(x+208);for(int h=0;h<2;h++){const uint8_t *ql=x+h*64,*qh=x+128+h*32;const int8_t *s=(const int8_t *)(x+192+h*8);for(int l=0;l<32;l++) {int is=l/16;int q1=((ql[l]&15)|((qh[l]&3)<<4))-32;int q2=((ql[l+32]&15)|(((qh[l]>>2)&3)<<4))-32;int q3=((ql[l]>>4)|(((qh[l]>>4)&3)<<4))-32;int q4=((ql[l+32]>>4)|(((qh[l]>>6)&3)<<4))-32;y[128*h+l]=d*s[is]*q1;y[128*h+l+32]=d*s[is+2]*q2;y[128*h+l+64]=d*s[is+4]*q3;y[128*h+l+96]=d*s[is+6]*q4;}}}}
}
