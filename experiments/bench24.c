// Freestanding RV64 kernels. The ELF loader installs all input data.
typedef unsigned long u64;
typedef unsigned u32;
extern u32 input[];
asm(".pushsection .data\n.balign 4096\n.global input\ninput:\n.incbin \"data24.bin\"\n.popsection");
static volatile u64 sink;
#ifdef BFS
static unsigned char seen[65536];
static u32 queue[65536];
#endif
void _start(void){
 u64 s=0;
 for(unsigned pass=1;;pass++){
#ifdef STREAM
 double *a=(double*)input,*b=a+131072,*c=b+131072;
 for(unsigned i=0;i<131072;i++)a[i]=b[i]+3.0*c[i];
 s+=input[pass&65535];
 asm volatile("":::"memory");
#elif defined(BFS)
 unsigned head=0,tail=1,seed=pass&65535;queue[0]=seed;
 unsigned char tag=1+pass%254;seen[seed]=tag;
 while(head<tail){
  unsigned u=queue[head++];s+=u;
  for(unsigned j=0;j<8;j++){
   unsigned v=input[u*8+j]&65535;
   if(seen[v]!=tag){seen[v]=tag;queue[tail++]=v;}
  }
 }
#elif defined(JACOBI)
 u32 *a=input,*b=input+262144;
 if(pass&1){a=b;b=input;}
 for(unsigned i=513;i<262144-513;i++)if((i&511)!=0&&(i&511)!=511)
  b[i]=(a[i]+a[i-1]+a[i+1]+a[i-512]+a[i+512])/5;
 s+=b[1000];
#elif defined(PHASE)
 volatile u32 *a=input;
 for(unsigned j=0;j<8;j++){
  unsigned stride=(j==3||j==4)?257:(j&1?9:1);
  for(unsigned i=0;i<1024;i++)s+=a[16*((pass*8192+j*1024+i*stride)&65535)];
 }
#else
 volatile u32 *a=input;
 for(unsigned i=0;i<65536;i+=4){s+=a[i*16];s+=a[(i+2)*16];}
#endif
 sink=s;
 }
}

