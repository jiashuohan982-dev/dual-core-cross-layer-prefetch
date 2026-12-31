from pathlib import Path
import shutil

base = Path(__file__).resolve().parent
orig = Path.home() / "gem5-prefetch-1217/src/mem"
target = Path("src/mem")

shutil.copyfile(base / "course_v2.hh", target / "course24.hh")

def load(n):
    global file, s
    file = n
    s = (orig / n).read_text()
    if n.endswith(".cc"):
        rep("namespace gem5", '#include "mem/course24.hh"\nnamespace gem5')

def rep(a, b):
    global s
    assert a in s, f"Pattern not found in {file}: {a}"
    s = s.replace(a, b, 1)

def save():
    p = target / file
    if not p.exists() or p.read_text() != s:
        p.write_text(s)
        print(f"Updated {file}")
    else:
        print(f"Unchanged {file}")

# 1. mshr_queue.hh
load("cache/mshr_queue.hh")
rep("bool canPrefetch() const",
    "int free24() const {return numEntries-numReserve-allocated;}\n    bool canPrefetch() const")
save()

# 2. mem_ctrl.cc
load("mem_ctrl.cc")
rep("mem_intr->readQueueSize++;",
    "mem_intr->readQueueSize++;\n            c24::change(1);")
rep("queue.pop_front();",
    """{
        auto *mp24 = queue.front();
        if (mp24 && mp24->pkt) {
            auto m24 = mp24->pkt->req->getExtension<c24::Meta>();
            int cid24 = m24 ? m24->core : c24::origin(system()->getRequestorName(mp24->pkt->req->requestorId()));
            bool isPf24 = (m24 && !m24->merged);
            c24::recordDramResp(cid24, isPf24, curTick() - mp24->entryTime);
        }
    }
    queue.pop_front();
    c24::change(-1);""")
save()

# 3. dram_interface.cc (Scheme 5: Demand-First & Row-Buffer Piggyback Scheduling)
load("dram_interface.cc")
rep("    Tick selected_col_at = MaxTick;\n    auto selected_pkt_it = queue.end();",
    """    Tick selected_col_at = MaxTick;
    auto selected_pkt_it = queue.end();

    if (c24::s5_mode && !queue.empty() && (*queue.begin())->isRead()) {
        auto demSeam = queue.end(), pfSeam = queue.end(), demPrep = queue.end(), demClosed = queue.end();
        Tick demSeamCol = MaxTick, pfSeamCol = MaxTick, demPrepCol = MaxTick, demClosedCol = MaxTick;
        Tick demClosedReady = MaxTick;
        double demClosedLat = -1.0;
        bool sawPfBeforeDemSeam = false, sawPfBeforeDemClosed = false, sawAnyPf = false;
        bool pfSeamIsLow = true;

        for (auto it5 = queue.begin(); it5 != queue.end(); ++it5) {
            MemPacket *p5 = *it5;
            if (!p5->isDram() || p5->pseudoChannel != pseudoChannel || !burstReady(p5))
                continue;
            const Bank &b5 = ranks[p5->rank]->banks[p5->bank];
            const Tick col5 = b5.rdAllowedAt;
            auto m5 = p5->pkt ? p5->pkt->req->getExtension<c24::Meta>() : nullptr;
            bool isPf5 = (m5 && !m5->merged);
            bool isLow5 = (m5 && m5->low);
            int cid5 = m5 ? m5->core : -1;

            if (isPf5) {
                sawAnyPf = true;
                if (b5.openRow == p5->row && col5 <= min_col_at) {
                    if (pfSeam == queue.end() || (c24::s5_mode >= 2 && pfSeamIsLow && !isLow5)) {
                        pfSeam = it5; pfSeamCol = col5; pfSeamIsLow = isLow5;
                    }
                }
            } else {
                if (b5.openRow == p5->row) {
                    if (col5 <= min_col_at && demSeam == queue.end()) {
                        demSeam = it5; demSeamCol = col5; sawPfBeforeDemSeam = sawAnyPf;
                    } else if (demPrep == queue.end()) {
                        demPrep = it5; demPrepCol = col5;
                    }
                } else {
                    Tick readyEst = std::max(col5, b5.actAllowedAt);
                    double clat = (cid5 >= 0 && cid5 < 2) ? c24::dramAvgLat[cid5] : 0.0;
                    if (demClosed == queue.end() || readyEst < demClosedReady ||
                        (readyEst == demClosedReady && clat > demClosedLat)) {
                        demClosed = it5; demClosedCol = col5; demClosedReady = readyEst;
                        demClosedLat = clat; sawPfBeforeDemClosed = sawAnyPf;
                    }
                }
            }
        }
        if (demSeam != queue.end()) {
            if (sawPfBeforeDemSeam && c24::roi()) c24::stats.s5DemFirst++;
            return std::make_pair(demSeam, demSeamCol);
        }
        if (pfSeam != queue.end() && (c24::s5_mode == 1 || (!pfSeamIsLow && demPrep == queue.end()))) {
            return std::make_pair(pfSeam, pfSeamCol);
        }
        if (demPrep != queue.end()) {
            if (sawAnyPf && c24::roi()) c24::stats.s5DemFirst++;
            return std::make_pair(demPrep, demPrepCol);
        }
        if (demClosed != queue.end()) {
            if (sawPfBeforeDemClosed && c24::roi()) c24::stats.s5DemFirst++;
            return std::make_pair(demClosed, demClosedCol);
        }
    }""")
save()

# 4. brrip_rp.cc
load("cache/replacement_policies/brrip_rp.cc")
rep("if (rng->random<unsigned>(1, 100) <= btp)",
    "if (rng->random<unsigned>(1, 100) <= btp && !c24::distant)")
save()

# 5. queued.cc (Allow verified physical IMP addresses with bit 0x4000 to cross 4KiB page boundary without MMU)
load("cache/prefetch/queued.cc")
rep("bool can_cross_page = (mmu != nullptr);",
    "bool can_cross_page = (mmu != nullptr) || (c24::s6_mode && (addr_prio.second & 0x4000));")
rep("if (samePage(orig_addr, new_pfi.getAddr())) {",
    "if (samePage(orig_addr, new_pfi.getAddr()) || (c24::s6_mode && (priority & 0x4000))) {")
save()

# 6. course_hybrid.cc (Scheme 3 + Scheme 4 extra lookahead + Scheme 6 IMP drain)
load("cache/prefetch/course_hybrid.cc")
rep("const bool allowed = mode == 0 || score.active || exploration;",
    "const int cid24 = c24::origin(name());\n        const bool allowed = (mode == 0 ? c24::s3AllowEngine(cid24, i, exploration) : score.active || exploration);")
rep("addresses.emplace_back(item.address, (item.priority << Engines) | item.sources);",
    """bool low24 = true;
        for(unsigned k=0;k<Engines;k++)
            if((item.sources & (1U<<k)) && entry.score[k].active && entry.score[k].rank>=8)
                low24=false;
        low24 = c24::s3IsLowConf(c24::origin(name()), item.sources, low24);
        addresses.emplace_back(item.address, (item.priority << (Engines+1)) | (item.sources<<1) | !low24);""")
rep("    update(entry);",
    """    // Scheme 4: Lateness-driven adaptive lookahead distance
    if (c24::s4_mode) {
        int cid4 = c24::origin(name());
        int64_t delta4 = 0;
        Addr curLine4 = blockAddress(pfi.getAddr());
        int extra4 = c24::s4UpdateAndGetExtra(cid4, pc, curLine4, delta4);
        int baseStep4 = (c24::s4_mode >= 2) ? 3 : 4;
        for (int k4 = 1; k4 <= extra4; k4++) {
            Addr cand4 = blockAddress(curLine4 + (baseStep4 + k4) * delta4);
            if (!samePage(cand4, curLine4) || cand4 == curLine4 || cache.inCache(cand4, pfi.isSecure()))
                continue;
            bool dup4 = false;
            for (const auto &ap4 : addresses) if (ap4.first == cand4) { dup4 = true; break; }
            if (dup4) continue;
            // Encode as Stride source, high confidence
            addresses.emplace_back(cand4, (2U << (Engines + 1)) | ((1U << Stride) << 1) | 1U);
            if (c24::roi()) c24::stats.s4Extra++;
        }
    }
    // Scheme 6: Drain verified IMP indirect prefetch targets (bit 0x4000 allows cross-page physical addr)
    if (c24::s6_mode) {
        int cid6 = c24::origin(name());
        Addr impAddrs[8];
        int n6 = c24::s6Drain(cid6, impAddrs, (c24::s6_mode >= 2) ? 8 : 4);
        for (int k6 = 0; k6 < n6; k6++) {
            Addr cand6 = blockAddress(impAddrs[k6]);
            if (cache.inCache(cand6, pfi.isSecure())) continue;
            addresses.emplace_back(cand6, 0x4000 | (4U << (Engines + 1)) | ((1U << Stride) << 1) | 1U);
            if (c24::roi()) c24::stats.impIssued++;
        }
    }
    update(entry);""")
rep("const unsigned sources = pfq.empty() ? 0 : pfq.front().priority & 7;",
    """const int raw24 = pfq.empty()?0:pfq.front().priority;
    const unsigned sources = (raw24>>1)&7;""")
rep("if (sources & (1U << BestOffset)) {",
    """auto meta=std::make_shared<c24::Meta>();
    meta->core=c24::origin(name());meta->mask=sources;meta->low=!(raw24&1);meta->fromImp=(raw24&0x4000)!=0;
    pkt->req->setExtension(meta);
    if (!meta->fromImp) c24::s3RecordIssue(meta->core, pkt->getAddr(), sources);
    if (sources & (1U << BestOffset)) {""")
save()

# 7. base.cc (Scheme 1 + Scheme 3 + Scheme 2 + Scheme 6 L2 data & miss hooks)
load("cache/base.cc")
rep("ppHit->notify(CacheAccessProbeArg(pkt,accessor));",
    """if (c24::s6_mode && blk && blk->data && pkt->isRead()) {
            int cid6 = c24::dcore(name());
            if (cid6 < 0) cid6 = c24::core(name());
            if (cid6 >= 0) c24::s6OnL2Data(cid6, pkt->getBlockAddr(blkSize), blk->data);
        }
        ppHit->notify(CacheAccessProbeArg(pkt,accessor));""")
rep("PacketPtr pkt = prefetcher->getPacket();",
    """int core24=c24::core(name());
        if(!c24::allow(core24,mshrQueue.free24(),true))return nullptr;
        PacketPtr pkt = prefetcher->getPacket();""")
rep("return allocateMissBuffer(pkt, curTick(), false);",
    "c24::accept(core24);\n                return allocateMissBuffer(pkt, curTick(), false);")
rep("nextReady = std::min(nextReady,\n                             prefetcher->nextPrefetchReadyTime());",
    """Tick ready24=prefetcher->nextPrefetchReadyTime();
        if(ready24!=MaxTick){
            int st24=c24::allowState(c24::core(name()),mshrQueue.free24(),false);
            if(st24==1) ready24 = c24::s1_mode ? MaxTick : std::max(ready24,std::min(c24::edge+Tick(c24::period)*1000,curTick()+16000));
            else if(st24==2) ready24 = std::max(ready24, c24::edge+Tick(c24::period)*1000);
        }
        nextReady=std::min(nextReady,ready24);""")
rep("blk->clearPrefetched();",
    "c24::useful(c24::core(name()), pkt->getBlockAddr(blkSize));\n            blk->clearPrefetched();")
rep("handleTimingReqMiss(pkt, blk, forward_time, request_time);",
    """if(pkt->isRead() && !pkt->req->getExtension<c24::Meta>()){
            int cid24=c24::core(name());
            if(c24::s6_mode && cid24>=0) c24::s6OnL2DemandMiss(cid24, pkt->getBlockAddr(blkSize));
            auto *old24=mshrQueue.findMatch(pkt->getBlockAddr(blkSize),pkt->isSecure());
            if(old24){
                auto m24=old24->getTarget()->pkt->req->getExtension<c24::Meta>();
                if(m24){
                    m24->merged=true;
                    if(cid24>=0){
                        c24::lateWin[cid24]++;
                        c24::s3RecordUseful(cid24, pkt->getBlockAddr(blkSize));
                    }
                    if(c24::roi()) c24::stats.combined++;
                }
            }
        }
        handleTimingReqMiss(pkt, blk, forward_time, request_time);""")
rep("""const bool allocate = (writeAllocator && mshr->wasWholeLineWrite) ?
            writeAllocator->allocate() : mshr->allocOnFill();""",
    """bool allocate = (writeAllocator && mshr->wasWholeLineWrite) ?
            writeAllocator->allocate() : mshr->allocOnFill();
        if (allocate && !blk && name() == "system.l3" && pkt->isRead() && !mshr->hasLockedRMWReadTarget()) {
            auto m24 = pkt->req->getExtension<c24::Meta>();
            if (m24 && c24::s2ShouldBypassL3(m24->core, pkt->getBlockAddr(blkSize), true, m24->merged, m24->low)) {
                allocate = false;
            }
        }""")
rep("ppFill->notify(CacheAccessProbeArg(pkt, accessor));",
    """if (c24::s6_mode && blk && blk->data && pkt->isRead()) {
            int cid6 = c24::core(name());
            if (cid6 >= 0) c24::s6OnL2Data(cid6, pkt->getBlockAddr(blkSize), blk->data);
        }
        ppFill->notify(CacheAccessProbeArg(pkt, accessor));""")
rep("blk = tags->accessBlock(pkt, tag_latency);",
    """if(name()=="system.l3" && pkt->isRead() && !pkt->req->getExtension<c24::Meta>())
        c24::demand(pkt->getBlockAddr(blkSize), c24::origin(system->getRequestorName(pkt->req->requestorId())));
    blk = tags->accessBlock(pkt, tag_latency);
    if(name()=="system.l3" && blk && blk->isValid() && pkt->isRead()){
        auto m24=pkt->req->getExtension<c24::Meta>();
        int owner24=m24?m24->core:c24::origin(system->getRequestorName(pkt->req->requestorId()));
        c24::s2OnL3AccessHit(owner24, pkt->getBlockAddr(blkSize));
    }""")
rep("// Try to evict blocks; if it fails, give up on allocation",
    """bool l324=name()=="system.l3";
    bool valid24=l324 && victim->isValid();
    Addr old24=valid24?regenerateBlkAddr(victim):0;
    // Try to evict blocks; if it fails, give up on allocation""")
rep("tags->insertBlock(pkt, victim);",
    """if(l324){
        auto m=pkt->req->getExtension<c24::Meta>();
        int owner=m?m->core:(pkt->isRead()?c24::origin(system->getRequestorName(pkt->req->requestorId())):-1);
        c24::fill(addr,old24,valid24,owner,m&&!m->merged,m&&m->low);
    }
    tags->insertBlock(pkt, victim);
    c24::distant=false;""")
save()
