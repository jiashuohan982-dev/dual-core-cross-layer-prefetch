#pragma once
#include "mem/request.hh"
#include "sim/cur_tick.hh"
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <cstdio>
#include <cstring>
#include <string>
#include <unordered_map>

namespace gem5::c24 {

inline int param(const char *s, int v = 0) {
    const char *e = getenv(s);
    return e ? atoi(e) : v;
}

struct Meta : Extension<Request, Meta> {
    int core = 0;
    int mask = 0;
    bool low = false;
    bool merged = false;
    bool streaming = false;
    bool fromImp = false;
    std::unique_ptr<ExtensionBase> clone() const override {
        return std::make_unique<Meta>(*this);
    }
};

// 12.24 legacy controls
inline int mode = param("BUDGET");
inline int aware = param("AWARE");
inline int period = param("PERIOD", 256);
inline int reserve = param("RESERVE", 4);
inline Tick start = Tick(param("WARM", 150000)) * 1000;

// V2 Scheme controls
inline int s1_mode = param("S1", 0);        // 1=congestion-gated tiered, 2=pure MSHR headroom reserve
inline int s1_qhi = param("S1_QHI", 16);
inline int s1_qsat = param("S1_QSAT", 24);
inline int s1_acc_lo = param("S1_ACC_LO", 35);

inline int s2_mode = param("S2", 0);        // 1=unmerged pf bypass, 2=all streaming pf bypass, 4=capacity-gated bypass
inline int s3_mode = param("S3", 0);        // 1=fast conf+sleep, 2=sleep+legacy conf, 3=congestion-aware sleep
inline int s4_mode = param("S4", 0);        // 1=lateness adaptive (+4 max), 2=aggressive (+6 max)
inline int s5_mode = param("S5", 0);        // 1=DRAM demand-first + row-hit piggyback, 2=strict demand-first
inline int s6_mode = param("S6", 0);        // 1=lightweight IMP for indirect array accesses

inline bool roi() { return curTick() >= start; }

struct Stats {
    long issue[2]{}, gate[2]{}, local[2]{}, use[2]{}, grant[2]{};
    long epochs = 0, high = 0, pressure = 0, marked = 0, low = 0;
    long combined = 0, unused = 0, evict = 0, revisit = 0, cross = 0, mem = 0;
    long bypassed = 0, impIssued = 0, s5DemFirst = 0, s4Extra = 0;
    ~Stats() {
        if (!getenv("C24")) return;
        for (int i = 0; i < 2; i++)
            printf("CORE24 %d %ld %ld %ld %ld %ld\n",
                   i, issue[i], gate[i], local[i], use[i], grant[i]);
        printf("STAT24 %ld %ld %ld %ld %ld %ld %ld %ld %ld %ld %ld\n",
               epochs, high, pressure, marked, low, combined, unused, evict, revisit, cross, mem);
        printf("V2STAT %ld %ld %ld %ld\n", bypassed, impIssued, s5DemFirst, s4Extra);
    }
};
inline Stats stats;

inline int pending = 0;
inline Tick last = 0, edge = 0, area = 0;
inline int left[2] = {16, 16};
inline int sent[2]{}, hits[2]{}, plan[2]{};
inline int lateWin[2]{};
inline double score[2] = {0.5, 0.5};
inline double lastQ = 0.0;

// Per-core DRAM demand queueing latency tracking (in ticks)
inline Tick dramLatSum[2]{};
inline long dramLatCnt[2]{};
inline double dramAvgLat[2] = {0.0, 0.0};

// L3 replacement rate tracking for capacity-gated bypass (S2=4)
inline unsigned l3ReplWin = 0;
inline unsigned l3LastReplRate = 0;

// Scheme 4: Lateness-driven adaptive prefetch distance per core
inline int s4Dist[2] = {0, 0};
struct S4PcEntry {
    bool valid = false;
    Addr pc = 0;
    Addr lastLine = 0;
    int64_t delta = 0;
    int conf = 0;
};
inline S4PcEntry s4Pc[2][32]{};

inline int s4UpdateAndGetExtra(int coreId, Addr pc, Addr curLine, int64_t &outDelta) {
    if (coreId < 0 || coreId >= 2 || !s4_mode) return 0;
    auto &e = s4Pc[coreId][((pc >> 2) ^ (pc >> 7)) & 31];
    if (!e.valid || e.pc != pc) {
        e = {true, pc, curLine, 0, 0};
        return 0;
    }
    int64_t d = int64_t(curLine) - int64_t(e.lastLine);
    if (d != 0) {
        if (d == e.delta && std::abs(d) <= 512) {
            if (e.conf < 7) e.conf++;
        } else {
            e.delta = d;
            e.conf = 1;
        }
        e.lastLine = curLine;
    }
    if (e.conf >= 2 && e.delta != 0 && s4Dist[coreId] > 0) {
        outDelta = e.delta;
        return s4Dist[coreId];
    }
    return 0;
}

inline void recordDramResp(int coreId, bool isPrefetch, Tick waitTicks) {
    if (coreId >= 0 && coreId < 2 && !isPrefetch) {
        dramLatSum[coreId] += waitTicks;
        dramLatCnt[coreId]++;
    }
}

// ---------------- Scheme 3: Real per-engine accuracy & fast phase recovery ----------------
struct IssuedRec {
    bool valid = false;
    Addr line = 0;
    unsigned mask = 0;
};
struct EngineTracker {
    IssuedRec table[512]{};
    unsigned winIssued[3]{};
    unsigned winHits[3]{};
    unsigned recentMask[3]{};
    unsigned recentCnt[3]{};
    bool active[3] = {true, true, true};
    bool highConf[3] = {false, false, false};
    unsigned sleepDrops[3]{};
};
inline EngineTracker engTrk[2]{};

inline void s3RecordIssue(int coreId, Addr lineAddr, unsigned mask) {
    if (coreId < 0 || coreId >= 2 || !s3_mode) return;
    auto &t = engTrk[coreId];
    auto &rec = t.table[(lineAddr >> 6) & 511];
    rec = {true, lineAddr, mask};
    for (unsigned e = 0; e < 3; e++) {
        if (mask & (1U << e)) {
            t.winIssued[e]++;
            t.recentMask[e] = ((t.recentMask[e] << 1) & 0xFF);
            if (t.recentCnt[e] < 8) t.recentCnt[e]++;
            if (t.recentCnt[e] >= 8 && __builtin_popcount(t.recentMask[e]) == 0) {
                t.highConf[e] = false;
            }
            if (t.winIssued[e] >= 32) {
                bool good = (t.winHits[e] * 4 >= t.winIssued[e]);
                if (s3_mode == 3 && lastQ < 6.0) {
                    // When DRAM is uncongested, keep engines awake unless practically useless (<12.5%)
                    good = (t.winHits[e] * 8 >= t.winIssued[e]);
                }
                t.active[e] = good;
                t.highConf[e] = (t.winHits[e] * 2 >= t.winIssued[e]);
                t.winIssued[e] = 0;
                t.winHits[e] = 0;
            }
        }
    }
}

inline void s3RecordUseful(int coreId, Addr lineAddr) {
    if (coreId < 0 || coreId >= 2 || !s3_mode) return;
    auto &t = engTrk[coreId];
    auto &rec = t.table[(lineAddr >> 6) & 511];
    if (!rec.valid || rec.line != lineAddr) return;
    unsigned mask = rec.mask;
    rec.valid = false;
    for (unsigned e = 0; e < 3; e++) {
        if (mask & (1U << e)) {
            t.winHits[e]++;
            t.recentMask[e] |= 1U;
            if (__builtin_popcount(t.recentMask[e]) >= 3) {
                t.active[e] = true;
                t.highConf[e] = true;
            }
        }
    }
}

inline bool s3AllowEngine(int coreId, unsigned e, bool exploration) {
    if (coreId < 0 || coreId >= 2 || !s3_mode) return true;
    auto &t = engTrk[coreId];
    if (t.active[e] || exploration) return true;
    t.sleepDrops[e]++;
    return false;
}

inline bool s3IsLowConf(int coreId, unsigned sources, bool legacyLow) {
    if (coreId < 0 || coreId >= 2 || !s3_mode) return legacyLow;
    if (s3_mode == 2) return legacyLow;
    auto &t = engTrk[coreId];
    for (unsigned e = 0; e < 3; e++) {
        if ((sources & (1U << e)) && t.highConf[e])
            return false;
    }
    return true;
}

// ---------------- Scheme 2: Shared L3 Streaming Reuse Detector & Bypass ----------------
struct L3ReuseTracker {
    unsigned sampledFills[2]{};
    unsigned sampledHits[2]{};
    unsigned totalFills[2]{};
    bool isStreaming[2] = {false, false};
    Addr sampleTag[2][256]{};
    bool sampleValid[2][256]{};
    bool sampleHit[2][256]{};
};
inline L3ReuseTracker l3Trk{};

inline void s2OnL3AccessHit(int coreId, Addr lineAddr) {
    if (coreId < 0 || coreId >= 2 || !s2_mode) return;
    unsigned idx = (lineAddr >> 6) & 255;
    if (l3Trk.sampleValid[coreId][idx] && l3Trk.sampleTag[coreId][idx] == lineAddr) {
        if (!l3Trk.sampleHit[coreId][idx]) {
            l3Trk.sampleHit[coreId][idx] = true;
            l3Trk.sampledHits[coreId]++;
        }
    }
}

inline bool s2ShouldBypassL3(int coreId, Addr lineAddr, bool isPf, bool isMerged, bool isLow) {
    if (coreId < 0 || coreId >= 2 || !s2_mode) return false;
    if (!isPf) return false;
    if (s2_mode == 1 && isMerged) return false;

    unsigned n = ++l3Trk.totalFills[coreId];
    if ((n & 7U) == 0) {
        unsigned idx = (lineAddr >> 6) & 255;
        l3Trk.sampleTag[coreId][idx] = lineAddr;
        l3Trk.sampleValid[coreId][idx] = true;
        l3Trk.sampleHit[coreId][idx] = false;
        l3Trk.sampledFills[coreId]++;
        if (l3Trk.sampledFills[coreId] >= 16) {
            l3Trk.isStreaming[coreId] = (l3Trk.sampledHits[coreId] * 8 < l3Trk.sampledFills[coreId]);
            l3Trk.sampledFills[coreId] = 0;
            l3Trk.sampledHits[coreId] = 0;
        }
        return false;
    }

    bool doBypass = false;
    if (s2_mode == 3) {
        doBypass = l3Trk.isStreaming[coreId] && isLow;
    } else if (s2_mode == 4) {
        // Capacity-pressure-gated bypass: only bypass when L3 actually has replacements
        doBypass = l3Trk.isStreaming[coreId] && (l3LastReplRate >= 3);
    } else {
        doBypass = l3Trk.isStreaming[coreId];
    }
    if (doBypass && roi()) stats.bypassed++;
    return doBypass;
}

// ---------------- Scheme 6: Lightweight Indirect Memory Prefetcher (IMP) ----------------
struct ImpState {
    // 8-entry sequential index stream tracker (IST)
    struct StreamEnt {
        bool valid = false;
        Addr lastLine = 0;
        unsigned seqCnt = 0;
        Addr streamBase = 0;
    } ist[8]{};
    unsigned istPtr = 0;

    // 32-entry circular FIFO of recent uint32_t index values from sequential streams
    uint32_t recentIdx[32]{};
    unsigned idxHead = 0;
    unsigned idxCount = 0;

    // 4-entry Indirect Pattern Table (IPT): target = base + ((idx << shift) & ~63)
    struct IptEnt {
        bool valid = false;
        Addr base = 0;
        unsigned shift = 0;
        unsigned conf = 0;
        uint32_t lastV = 0xFFFFFFFFU;
        Addr lastMiss = 0;
    } ipt[4]{};
    unsigned iptPtr = 0;

    Addr lastDemandMiss = 0;

    // Pending indirect prefetch addresses ready to be drained into CourseHybrid
    Addr outBuf[32]{};
    unsigned outHead = 0;
    unsigned outTail = 0;
    unsigned outCount = 0;

    void pushOut(Addr line) {
        // Avoid duplicates already sitting in outBuf
        for (unsigned k = 0; k < outCount; k++) {
            if (outBuf[(outHead + k) & 31] == line) return;
        }
        if (outCount == 32) {
            outHead = (outHead + 1) & 31;
            outCount--;
        }
        outBuf[outTail] = line;
        outTail = (outTail + 1) & 31;
        outCount++;
    }
};
inline ImpState imp[2]{};

inline void s6OnL2Data(int coreId, Addr lineAddr, const uint8_t *data) {
    if (coreId < 0 || coreId >= 2 || !s6_mode || !data) return;
    auto &st = imp[coreId];
    // 1. Check if lineAddr continues a sequential stream in IST
    int found = -1;
    bool continued = false;
    for (int k = 0; k < 8; k++) {
        if (st.ist[k].valid) {
            if (st.ist[k].lastLine == lineAddr) {
                found = k;
                break;
            }
            if (lineAddr == st.ist[k].lastLine + 64 || lineAddr == st.ist[k].lastLine + 128) {
                st.ist[k].lastLine = lineAddr;
                if (st.ist[k].seqCnt < 64) st.ist[k].seqCnt++;
                found = k;
                continued = true;
                break;
            }
        }
    }
    if (found < 0) {
        st.ist[st.istPtr] = {true, lineAddr, 1, lineAddr};
        st.istPtr = (st.istPtr + 1) & 7;
        return;
    }
    if (!continued || st.ist[found].seqCnt < 2) return;

    // 2. Extract plausible uint32_t array indices from this sequential cache line
    const uint32_t *words = reinterpret_cast<const uint32_t *>(data);
    int plausible = 0;
    for (int j = 0; j < 16; j++) {
        if (words[j] < (1U << 20)) plausible++;
    }
    if (plausible < 12) return; // Reject floating-point / pointer data streams (e.g., stream double[])

    for (int j = 0; j < 16; j++) {
        st.recentIdx[st.idxHead] = words[j];
        st.idxHead = (st.idxHead + 1) & 31;
        if (st.idxCount < 32) st.idxCount++;
    }

    // 3. If an indirect pattern is locked on (conf >= 4), emit indirect prefetches for upcoming indices!
    for (int p = 0; p < 4; p++) {
        auto &e = st.ipt[p];
        if (!e.valid || e.conf < 4) continue;
        // Skip index 0 (likely current element), prefetch upcoming elements 1..15 in this line
        int maxEmit = (s6_mode >= 2) ? 15 : 8;
        for (int j = 1; j <= maxEmit && j < 16; j++) {
            uint32_t v = words[j];
            if (v == 0 || v >= (1U << 18)) continue; // Safety bound on index
            Addr target = (e.base + (Addr(v) << e.shift)) & ~63ULL;
            if (target >= e.base && target < e.base + (4ULL << 20) && target < (500ULL << 20)) {
                st.pushOut(target);
            }
        }
    }
}

inline void s6OnL2DemandMiss(int coreId, Addr missLine) {
    if (coreId < 0 || coreId >= 2 || !s6_mode) return;
    auto &st = imp[coreId];
    if (missLine == st.lastDemandMiss || missLine == st.lastDemandMiss + 64) {
        st.lastDemandMiss = missLine;
        return;
    }
    st.lastDemandMiss = missLine;
    if (st.idxCount < 4) return;

    // First try confirming existing IPT entries
    for (int p = 0; p < 4; p++) {
        auto &e = st.ipt[p];
        if (!e.valid || e.lastMiss == missLine) continue;
        for (unsigned k = 0; k < st.idxCount; k++) {
            uint32_t v = st.recentIdx[k];
            if (v == e.lastV || v >= (1U << 18)) continue;
            Addr off = (Addr(v) << e.shift) & ~63ULL;
            if (missLine >= off && ((missLine - off) & ~63ULL) == e.base) {
                if (e.conf < 16) e.conf++;
                e.lastV = v;
                e.lastMiss = missLine;
                return;
            }
        }
    }

    // Otherwise allocate a candidate IPT entry for shifts {2, 3, 4, 5, 6} (4B..64B elements)
    // Prefer a match that aligns to a 4 KiB page boundary (common for data arrays) or 64B
    static constexpr unsigned shifts[] = {5, 4, 3, 2, 6};
    for (unsigned sh : shifts) {
        for (unsigned k = 0; k < st.idxCount; k++) {
            uint32_t v = st.recentIdx[k];
            if (v < 8 || v >= (1U << 18)) continue;
            Addr off = (Addr(v) << sh) & ~63ULL;
            if (missLine <= off) continue;
            Addr candBase = (missLine - off) & ~63ULL;
            if ((candBase & 4095ULL) != 0) continue; // 4 KiB aligned array base cuts false positives to ~0
            if (candBase < 0x10000 || candBase >= (500ULL << 20)) continue;
            // Check if already tracked
            for (int p = 0; p < 4; p++) {
                if (st.ipt[p].valid && st.ipt[p].base == candBase && st.ipt[p].shift == sh)
                    return;
            }
            // Replace weakest/oldest entry
            int victim = st.iptPtr;
            for (int p = 0; p < 4; p++) {
                if (!st.ipt[p].valid || st.ipt[p].conf < st.ipt[victim].conf) victim = p;
            }
            if (st.ipt[victim].valid && st.ipt[victim].conf >= 4) return; // Don't evict locked pattern
            st.ipt[victim] = {true, candBase, sh, 1, v, missLine};
            st.iptPtr = (victim + 1) & 3;
            return;
        }
    }
}

inline int s6Drain(int coreId, Addr *out, int maxN) {
    if (coreId < 0 || coreId >= 2 || !s6_mode) return 0;
    auto &st = imp[coreId];
    int n = 0;
    while (n < maxN && st.outCount > 0) {
        out[n++] = st.outBuf[st.outHead];
        st.outHead = (st.outHead + 1) & 31;
        st.outCount--;
    }
    return n;
}

// ---------------- Window Advance & Scheme 1 ----------------
inline void advance() {
    const Tick now = curTick(), step = Tick(period) * 1000;
    while (edge + step <= now) {
        area += (edge + step - last) * pending;
        last = edge += step;
        double q = double(area) / step;
        area = 0;
        lastQ = q;

        l3LastReplRate = l3ReplWin;
        l3ReplWin = 0;

        if (edge > start) {
            stats.epochs++;
            stats.high += (q >= 8);
            stats.pressure += long(q * 1000);
        }

        for (int i = 0; i < 2; i++) {
            double winAcc = (sent[i] > 0) ? std::min(1.0, (hits[i] + 1.0) / (sent[i] + 2.0)) : score[i];
            if (s1_mode || s4_mode) {
                score[i] = 0.70 * score[i] + 0.30 * winAcc;
            } else {
                score[i] = 0.75 * score[i] + 0.25 * std::min(1.0, (hits[i] + 2.0) / (sent[i] + 4.0));
            }
            if (dramLatCnt[i] > 0) {
                double avgL = double(dramLatSum[i]) / dramLatCnt[i];
                dramAvgLat[i] = (dramAvgLat[i] == 0.0) ? avgL : (0.75 * dramAvgLat[i] + 0.25 * avgL);
            }
            // Scheme 4: Update adaptive prefetch distance based on lateness ratio
            if (s4_mode && sent[i] >= 4) {
                double lateRatio = double(lateWin[i]) / std::max(1, sent[i]);
                int maxDist = (s4_mode >= 2) ? 6 : 4;
                if (lateRatio >= 0.15 && score[i] >= 0.40 && q < 26.0) {
                    s4Dist[i] = std::min(maxDist, s4Dist[i] + 1);
                } else if (score[i] < 0.28 || q >= 26.0 || lateRatio < 0.04) {
                    s4Dist[i] = std::max(0, s4Dist[i] - 1);
                }
            }
            dramLatSum[i] = 0;
            dramLatCnt[i] = 0;
            hits[i] = sent[i] = lateWin[i] = 0;
        }

        if (s1_mode == 1) {
            const double accLo = s1_acc_lo / 100.0;
            for (int i = 0; i < 2; i++) {
                int peer = 1 - i;
                bool peerSuffering = (dramAvgLat[peer] > 60000.0) &&
                                     (dramAvgLat[peer] > 1.30 * std::max(10000.0, dramAvgLat[i]));
                int cap = 10000;
                if (score[i] < accLo) {
                    if (q >= s1_qsat) cap = peerSuffering ? 6 : 8;
                    else if (q >= s1_qhi) cap = peerSuffering ? 10 : 14;
                    else if (q >= 12 && peerSuffering) cap = 14;
                } else {
                    if (q >= s1_qsat + 2 && peerSuffering) cap = 24;
                }
                left[i] = cap;
            }
            if (roi()) {
                for (int i = 0; i < 2; i++) stats.grant[i] += std::min(left[i], 64);
            }
        } else if (s1_mode == 2) {
            left[0] = left[1] = 10000;
        } else {
            int total = q >= 24 ? 4 : q >= 16 ? 12 : q >= 8 ? 24 : 32;
            total = std::max(4, total * period / 256);
            int n = mode == 2 ? 2 + int((total - 4) * score[0] / (score[0] + score[1]) + 0.5) : total / 2;
            left[0] = n;
            left[1] = total - n;
            if (roi()) {
                for (int i = 0; i < 2; i++) stats.grant[i] += left[i];
            }
        }
    }
    area += (now - last) * pending;
    last = now;
}

inline void change(int delta) {
    advance();
    pending += delta;
}

inline int core(const std::string &name) {
    return name == "system.cpu0.l2cache" ? 0 : name == "system.cpu1.l2cache" ? 1 : -1;
}

inline int dcore(const std::string &name) {
    return name == "system.cpu0.dcache" ? 0 : name == "system.cpu1.dcache" ? 1 : -1;
}

inline int allowState(int i, int free, bool count) {
    if (i < 0) return 0;
    if (s1_mode) {
        advance();
        int reqFree = reserve;
        if (free <= reqFree) {
            if (count && roi()) stats.local[i]++;
            return 1;
        }
        if (left[i] <= 0) {
            if (count && roi()) stats.gate[i]++;
            return 2;
        }
        return 0;
    }
    if (!mode) return 0;
    advance();
    if (free <= reserve) {
        if (count && roi()) stats.local[i]++;
        return 1;
    }
    if (left[i] <= 0) {
        if (count && roi()) stats.gate[i]++;
        return 2;
    }
    return 0;
}

inline bool allow(int i, int free, bool count) {
    return allowState(i, free, count) == 0;
}

inline void accept(int i) {
    if (i < 0) return;
    advance();
    if (left[i] > 0 && left[i] < 10000) left[i]--;
    sent[i]++;
    if (roi()) stats.issue[i]++;
}

inline void useful(int i, Addr lineAddr = 0) {
    if (i < 0) return;
    advance();
    hits[i]++;
    if (roi()) stats.use[i]++;
    if (lineAddr) s3RecordUseful(i, lineAddr);
}

inline bool distant = false;
struct Line { int owner; bool pf; };
inline std::unordered_map<Addr, Line> lines;
struct Ghost { Addr addr = 0; int owner = -1; bool valid = false; };
inline Ghost ghost[4096];

inline int origin(const std::string &n) {
    return n.find("cpu0.") != std::string::npos ? 0 :
           n.find("cpu1.") != std::string::npos ? 1 : -1;
}

inline void demand(Addr a, int owner) {
    auto &g = ghost[(a >> 6) % 4096];
    if (g.valid && g.addr == a) {
        if (roi()) stats.revisit++;
        g.valid = false;
    }
    auto it = lines.find(a);
    if (it != lines.end()) it->second = {owner, false};
}

inline void fill(Addr a, Addr victim, bool valid, int owner, bool pf, bool low) {
    if (valid) {
        l3ReplWin++;
        auto it = lines.find(victim);
        if (it != lines.end()) {
            if (it->second.pf) {
                if (roi()) stats.unused++;
            } else if (pf && it->second.owner >= 0) {
                ghost[(victim >> 6) % 4096] = {victim, it->second.owner, true};
                if (roi()) {
                    stats.evict++;
                    stats.cross += (it->second.owner != owner);
                }
            }
            lines.erase(it);
        }
    }
    lines[a] = {owner, pf};
    if (roi()) {
        stats.marked += pf;
        stats.low += (pf && low);
    }
    distant = aware && pf && low;
}

} // namespace gem5::c24
