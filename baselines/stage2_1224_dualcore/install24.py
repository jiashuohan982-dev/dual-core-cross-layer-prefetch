from pathlib import Path
import shutil
base=Path(__file__).resolve().parent
orig=Path.home()/'gem5-prefetch-1217/src/mem'
target=Path('src/mem')
shutil.copyfile(base/'course24.hh',target/'course24.hh')
def load(n):
 global file,s
 file=n;s=(orig/n).read_text()
 if n.endswith('.cc'): rep('namespace gem5','#include "mem/course24.hh"\nnamespace gem5')
def rep(a,b):
 global s
 assert a in s,a
 s=s.replace(a,b,1)
def save():
 if (target/file).read_text()!=s:(target/file).write_text(s)
load('cache/mshr_queue.hh')
rep('bool canPrefetch() const','int free24() const {return numEntries-numReserve-allocated;}\n    bool canPrefetch() const')
save()
load('mem_ctrl.cc')
rep('mem_intr->readQueueSize++;','mem_intr->readQueueSize++;\n            c24::change(1);')
rep('queue.pop_front();','queue.pop_front();\n    c24::change(-1);')
save()
load('cache/replacement_policies/brrip_rp.cc')
rep('if (rng->random<unsigned>(1, 100) <= btp)', 'if (rng->random<unsigned>(1, 100) <= btp && !c24::distant)')
save()
load('cache/prefetch/course_hybrid.cc')
rep('addresses.emplace_back(item.address, (item.priority << Engines) | item.sources);','''bool low24 = true;
        for(unsigned k=0;k<Engines;k++)
            if((item.sources & (1U<<k)) && entry.score[k].active && entry.score[k].rank>=8)
                low24=false;
        addresses.emplace_back(item.address, (item.priority << (Engines+1)) | (item.sources<<1) | !low24);''')
rep('const unsigned sources = pfq.empty() ? 0 : pfq.front().priority & 7;', 'const int raw24 = pfq.empty()?0:pfq.front().priority;\n    const unsigned sources = (raw24>>1)&7;')
rep('if (sources & (1U << BestOffset)) {','''auto meta=std::make_shared<c24::Meta>();
    meta->core=c24::origin(name());meta->mask=sources;meta->low=!(raw24&1);
    pkt->req->setExtension(meta);
    if (sources & (1U << BestOffset)) {''')
save()
load('cache/base.cc')
rep('PacketPtr pkt = prefetcher->getPacket();','''int core24=c24::core(name());
        if(!c24::allow(core24,mshrQueue.free24(),true))return nullptr;
        PacketPtr pkt = prefetcher->getPacket();''')
rep('return allocateMissBuffer(pkt, curTick(), false);','c24::accept(core24);\n                return allocateMissBuffer(pkt, curTick(), false);')
rep('nextReady = std::min(nextReady,\n                             prefetcher->nextPrefetchReadyTime());','''Tick ready24=prefetcher->nextPrefetchReadyTime();
        if(ready24!=MaxTick && !c24::allow(c24::core(name()),mshrQueue.free24(),false))
            ready24=std::max(ready24,std::min(c24::edge+Tick(c24::period)*1000,curTick()+16000));
        nextReady=std::min(nextReady,ready24);''')
rep('blk->clearPrefetched();','c24::useful(c24::core(name()));\n            blk->clearPrefetched();')
rep('handleTimingReqMiss(pkt, blk, forward_time, request_time);','''if(pkt->isRead() && !pkt->req->getExtension<c24::Meta>()){
            auto *old24=mshrQueue.findMatch(pkt->getBlockAddr(blkSize),pkt->isSecure());
            if(old24){
                auto m24=old24->getTarget()->pkt->req->getExtension<c24::Meta>();
                if(m24){m24->merged=true;if(c24::roi())c24::stats.combined++;}
            }
        }
        handleTimingReqMiss(pkt, blk, forward_time, request_time);''')
rep('blk = tags->accessBlock(pkt, tag_latency);','''if(name()=="system.l3" && pkt->isRead() && !pkt->req->getExtension<c24::Meta>())
        c24::demand(pkt->getBlockAddr(blkSize), c24::origin(system->getRequestorName(pkt->req->requestorId())));
    blk = tags->accessBlock(pkt, tag_latency);''')
rep('// Try to evict blocks; if it fails, give up on allocation','''bool l324=name()=="system.l3";
    bool valid24=l324 && victim->isValid();
    Addr old24=valid24?regenerateBlkAddr(victim):0;
    // Try to evict blocks; if it fails, give up on allocation''')
rep('tags->insertBlock(pkt, victim);','''if(l324){
        auto m=pkt->req->getExtension<c24::Meta>();
        int owner=m?m->core:(pkt->isRead()?c24::origin(system->getRequestorName(pkt->req->requestorId())):-1);
        c24::fill(addr,old24,valid24,owner,m&&!m->merged,m&&m->low);
    }
    tags->insertBlock(pkt, victim);
    c24::distant=false;''')
save()


