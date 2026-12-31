#pragma once
#include "mem/request.hh"
#include "sim/cur_tick.hh"
#include <cstdlib>
#include <cstdio>
#include <unordered_map>
namespace gem5::c24 {
inline int param(const char *s,int v=0){return getenv(s)?atoi(getenv(s)):v;}
struct Meta: Extension<Request,Meta>{
 int core=0,mask=0; bool low=false,merged=false;
 std::unique_ptr<ExtensionBase> clone() const override {return std::make_unique<Meta>(*this);}
};
inline int mode=param("BUDGET"), aware=param("AWARE"), period=param("PERIOD",256), reserve=param("RESERVE",4);
inline Tick start=Tick(param("WARM",100000))*1000;
inline bool roi(){return curTick()>=start;}
struct Stats{
 long issue[2]{},gate[2]{},local[2]{},use[2]{},grant[2]{},epochs=0,high=0,pressure=0,marked=0,low=0,combined=0,unused=0,evict=0,revisit=0,cross=0,mem=0;
 ~Stats(){
  if(!getenv("C24"))return;
  for(int i=0;i<2;i++)printf("CORE24 %d %ld %ld %ld %ld %ld\n",i,issue[i],gate[i],local[i],use[i],grant[i]);
  printf("STAT24 %ld %ld %ld %ld %ld %ld %ld %ld %ld %ld %ld\n",epochs,high,pressure,marked,low,combined,unused,evict,revisit,cross,mem);
 }
};
inline Stats stats;
inline int pending=0;
inline Tick last=0,edge=0,area=0;
inline int left[2]={16,16},sent[2]{},hits[2]{},plan[2]{};
inline double score[2]={.5,.5};
inline void advance(){
 const Tick now=curTick(),step=Tick(period)*1000;
 while(edge+step<=now){
  area+=(edge+step-last)*pending;last=edge+=step;
  double q=double(area)/step;area=0;
  int total=q>=24?4:q>=16?12:q>=8?24:32;
  total=std::max(4,total*period/256);
  if(edge>start){stats.epochs++;stats.high+=q>=8;stats.pressure+=long(q*1000);}
  for(int i=0;i<2;i++){
   score[i]=.75*score[i]+.25*std::min(1.,(hits[i]+2.)/(sent[i]+4.));
   hits[i]=sent[i]=0;
  }
  int n=mode==2 ? 2+int((total-4)*score[0]/(score[0]+score[1])+.5):total/2;
  left[0]=n;left[1]=total-n;
  if(roi())for(int i=0;i<2;i++)stats.grant[i]+=left[i];
 }
 area+=(now-last)*pending;last=now;
}
inline void change(int delta){advance();pending+=delta;}
inline int core(const std::string &name){
 return name=="system.cpu0.l2cache"?0:name=="system.cpu1.l2cache"?1:-1;
}
inline bool allow(int i,int free,bool count){
 if(i<0||!mode)return true;
 advance();
 if(free<=reserve){if(count&&roi())stats.local[i]++;return false;}
 if(left[i]<=0){if(count&&roi())stats.gate[i]++;return false;}
 return true;
}
inline void accept(int i){
 if(i<0)return;
 advance();left[i]--;sent[i]++;if(roi())stats.issue[i]++;
}
inline void useful(int i){
 if(i<0)return;
 advance();hits[i]++;if(roi())stats.use[i]++;
}
inline bool distant=false;
struct Line{int owner; bool pf;};
inline std::unordered_map<Addr,Line> lines;
struct Ghost{Addr addr=0;int owner=-1;bool valid=false;};
inline Ghost ghost[4096];
inline int origin(const std::string& n){return n.find("cpu0.")!=std::string::npos?0:n.find("cpu1.")!=std::string::npos?1:-1;}
inline void demand(Addr a,int owner){
 auto &g=ghost[(a>>6)%4096];
 if(g.valid&&g.addr==a){if(roi())stats.revisit++;g.valid=false;}
 auto it=lines.find(a);if(it!=lines.end())it->second={owner,false};
}
inline void fill(Addr a,Addr victim,bool valid,int owner,bool pf,bool low){
 if(valid){
  auto it=lines.find(victim);
  if(it!=lines.end()){
   if(it->second.pf){if(roi())stats.unused++;}
   else if(pf&&it->second.owner>=0){
    ghost[(victim>>6)%4096]={victim,it->second.owner,true};
    if(roi()){stats.evict++;stats.cross+=it->second.owner!=owner;}
   }
   lines.erase(it);
  }
 }
 lines[a]={owner,pf};
 if(roi()){stats.marked+=pf;stats.low+=pf&&low;}
 distant=aware&&pf&&low;
}
}

