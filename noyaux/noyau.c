// noyau.c : mesures courtes, identiques sur chaque noyau. Médianes ; une ligne « nom valeur unité ».
#define _GNU_SOURCE
#include <pthread.h>
#include <sched.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#include <stdatomic.h>
static double now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1e6+t.tv_nsec/1e3;}
static int cmp(const void*a,const void*b){double x=*(double*)a,y=*(double*)b;return (x>y)-(x<y);}
static void pct(const char*n,double*v,int k){qsort(v,k,8,cmp);printf("%s_p50 %.2f us\n%s_p99 %.2f us\n%s_max %.1f us\n",n,v[k/2],n,v[k*99/100],n,v[k-1]);}
static void pin(int c){cpu_set_t s;CPU_ZERO(&s);if(c<0)for(int i=0;i<8;i++)CPU_SET(i,&s);else CPU_SET(c,&s);sched_setaffinity(0,sizeof s,&s);}
static atomic_int stop;static volatile unsigned sink;
static void*spin(void*a){long n=0;unsigned x=1;while(!stop){for(int i=0;i<10000;i++)x=x*1664525u+1013904223u+(x>>7);n++;}sink+=x;*(long*)a=n;return 0;}
static double cpu(int th,int c,double us){pthread_t t[8];long n[8]={0};stop=0;pin(c);for(int i=0;i<th;i++)pthread_create(t+i,0,spin,n+i);usleep(us);stop=1;long s=0;for(int i=0;i<th;i++){pthread_join(t[i],0);s+=n[i];}pin(-1);return s*1e4/us;}
int main(void){
  static double v[4000];
  // réveil après une attente de 1 ms : ce que subit une appli qui attend sa prochaine image
  for(int i=0;i<1500;i++){struct timespec r={0,1000000};double a=now();nanosleep(&r,0);v[i]=now()-a-1000;}pct("reveil",v,1500);
  // aller-retour entre deux processus par tube
  int p[2],q[2];char b=0;if(pipe(p)||pipe(q))return 1;pid_t f=fork();if(!f){for(int i=0;i<4000;i++){if(read(p[0],&b,1)!=1||write(q[1],&b,1)!=1)_exit(1);}_exit(0);}
  for(int i=0;i<4000;i++){double a=now();if(write(p[1],&b,1)!=1||read(q[0],&b,1)!=1)return 1;v[i]=now()-a;}waitpid(f,0,0);pct("tube",v,4000);
  double a=now();for(int i=0;i<1000000;i++)syscall(SYS_getppid);printf("appel_systeme %.1f ns\n",(now()-a)/1e3);
  // défaut de page : 64 Mo touchés
  for(int k=0;k<9;k++){size_t z=64<<20;char*m=mmap(0,z,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);a=now();for(size_t i=0;i<z;i+=4096)m[i]=1;v[k]=(now()-a)/(z/4096.)*1e3;munmap(m,z);}qsort(v,9,8,cmp);printf("defaut_page %.0f ns\n",v[4]);
  for(int k=0;k<40;k++){a=now();f=fork();if(!f)_exit(0);waitpid(f,0,0);v[k]=now()-a;}qsort(v,40,8,cmp);printf("fork %.0f us\n",v[20]);
  size_t z=128<<20;char*m=malloc(z),*o=malloc(z);memset(m,1,z);memset(o,2,z);for(int k=0;k<7;k++){a=now();memcpy(o,m,z);__asm__ volatile(""::"r"(o):"memory");v[k]=z/(now()-a)/1e3;}qsort(v,7,8,cmp);printf("memoire %.1f Go/s\n",v[3]);
  printf("cpu_grand %.0f Mop/s\n",cpu(1,7,1.5e6));printf("cpu_petit %.0f Mop/s\n",cpu(1,0,1e6));printf("cpu_libre %.0f Mop/s\n",cpu(1,-1,1.5e6));printf("cpu_huit %.0f Mop/s\n",cpu(8,-1,3e6));
  return 0;}
