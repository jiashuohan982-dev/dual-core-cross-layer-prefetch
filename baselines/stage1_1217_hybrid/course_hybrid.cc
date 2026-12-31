#include "mem/cache/prefetch/course_hybrid.hh"

#include <algorithm>

#include "base/logging.hh"
#include "params/CourseHybridPrefetcher.hh"

namespace gem5::prefetch
{

CourseHybrid::CourseHybrid(const CourseHybridPrefetcherParams &p)
    : Queued(p), predictors(p.predictors), mode(p.mode), stats(this)
{
    fatal_if(predictors.size() != Engines || mode > 4 || useVirtualAddresses,
             "CourseHybrid requires Tagged, Stride, BOP and physical addresses");
}

CourseHybrid::HybridStats::HybridStats(statistics::Group *parent)
    : Group(parent),
      ADD_STAT(trained, statistics::units::Count::get(), "training callbacks"),
      ADD_STAT(generated, statistics::units::Count::get(), "eligible candidates"),
      ADD_STAT(matched, statistics::units::Count::get(), "observed candidate matches"),
      ADD_STAT(unique, statistics::units::Count::get(), "matches with one source"),
      ADD_STAT(selected, statistics::units::Count::get(), "sources submitted to queue"),
      ADD_STAT(issued, statistics::units::Count::get(), "sources of dequeued requests"),
      ADD_STAT(merged, statistics::units::Count::get(), "duplicate candidate proposals"),
      ADD_STAT(bopFills, statistics::units::Count::get(), "BOP-owned fills observed"),
      ADD_STAT(crossPcMatches, statistics::units::Count::get(), "matches from another PC"),
      ADD_STAT(changes, statistics::units::Count::get(), "PC-engine state changes")
{
    constexpr const char *names[] = {"tagged", "stride", "bop"};
    for (auto *stat : {&trained, &generated, &matched, &unique, &selected, &issued}) {
        stat->init(Engines);
        for (unsigned i = 0; i < Engines; ++i)
            stat->subname(i, names[i]);
    }
}

void
CourseHybrid::setParentInfo(System *sys, ProbeManager *pm, unsigned blk)
{
    Queued::setParentInfo(sys, pm, blk);
    for (auto *engine : predictors)
        engine->setParentInfo(sys, nullptr, blk);
}

unsigned
CourseHybrid::pcIndex(Addr pc) const
{
    return ((pc >> 1) ^ (pc >> 7)) % pcTable.size();
}

void
CourseHybrid::observe(const PrefetchInfo &pfi)
{
    const Addr addr = blockAddress(pfi.getAddr());
    auto &old = candidates[blockIndex(addr) % candidates.size()];
    if (!old.valid || old.address != addr || old.secure != pfi.isSecure())
        return;
    old.valid = false;
    auto &entry = pcTable[pcIndex(old.pc)];
    if (!entry.valid || entry.pc != old.pc || observations - old.observedAt > 512)
        return;
    if (pfi.getPC() != old.pc)
        ++stats.crossPcMatches;
    const bool sameEpoch = old.observedAt >= entry.epochStart;
    for (unsigned i = 0; i < Engines; ++i) {
        const auto bit = 1U << i;
        if (!(old.sources & bit))
            continue;
        ++stats.matched[i];
        if (sameEpoch)
            ++entry.score[i].matches;
        if (old.sources == bit) {
            ++stats.unique[i];
            if (sameEpoch)
                ++entry.score[i].unique;
        }
    }
}

void
CourseHybrid::update(PcEntry &entry)
{
    if (++entry.accesses != Window)
        return;
    entry.accesses = 0;
    entry.epochStart = observations + 1;
    for (auto &score : entry.score) {
        const bool enabled = score.predictions < 8 ||
            4U * score.matches >= score.predictions;
        if (enabled != score.active)
            ++stats.changes;
        const unsigned rank = (score.matches + score.unique) * 16 /
            (score.predictions + 8);
        score = {0, 0, 0, rank, enabled};
    }
}

void
CourseHybrid::calculatePrefetch(const PrefetchInfo &pfi,
                                std::vector<AddrPriority> &addresses,
                                const CacheAccessor &cache)
{
    if (!pfi.hasPC())
        return;
    ++observations;
    observe(pfi);
    const Addr pc = pfi.getPC();
    auto &entry = pcTable[pcIndex(pc)];
    if (!entry.valid || entry.pc != pc)
        entry = {true, pc, 0, observations};
    const bool exploration = entry.accesses % 16 == 0;

    struct Proposal
    {
        Addr address;
        unsigned sources;
        unsigned priority;
    };
    std::vector<Proposal> merged;
    for (unsigned i = 0; i < Engines; ++i) {
        const auto &score = entry.score[i];
        const bool allowed = mode == 0 || score.active || exploration;
        const bool train = allowed || mode == 4 ||
            (i == BestOffset && (mode == 2 || mode == 3));
        if (!train)
            continue;
        if (i != Tagged)
            ++stats.trained[i];
        std::vector<AddrPriority> predictions;
        predictors[i]->calculatePrefetch(pfi, predictions, cache);

        const unsigned priority = mode == 3 ? score.rank : Engines - i;
        for (const auto &[address, unused] : predictions) {
            const Addr line = blockAddress(address);
            if (!samePage(line, pfi.getAddr()) ||
                line == blockAddress(pfi.getAddr()) ||
                cache.inCache(line, pfi.isSecure()))
                continue;
            ++stats.generated[i];
            ++entry.score[i].predictions;
            const auto bit = 1U << i;
            auto &record = candidates[blockIndex(line) % candidates.size()];
            if (record.valid && record.address == line && record.pc == pc &&
                record.secure == pfi.isSecure() &&
                record.observedAt == observations)
                record.sources |= bit;
            else
                record = {true, line, pc, pfi.isSecure(), bit, observations};
            if (!allowed)
                continue;
            auto it = std::find_if(merged.begin(), merged.end(),
                [line](const auto &item) { return item.address == line; });
            if (it == merged.end()) {
                merged.push_back({line, bit, priority});
            } else {
                it->sources |= bit;
                it->priority = std::max(it->priority, priority);
                ++stats.merged;
            }
        }
    }
    std::stable_sort(merged.begin(), merged.end(),
        [](const auto &a, const auto &b) { return a.priority > b.priority; });
    const unsigned quota = std::min<size_t>(4, merged.size());
    for (unsigned j = 0; j < quota; ++j) {
        const auto &item = merged[j];
        for (unsigned i = 0; i < Engines; ++i) {
            if (item.sources & (1U << i))
                ++stats.selected[i];
        }
        // Leave the source mask in the low bits of the queue priority.
        addresses.emplace_back(item.address, (item.priority << Engines) | item.sources);
    }
    update(entry);
}

PacketPtr
CourseHybrid::getPacket()
{
    const unsigned sources = pfq.empty() ? 0 : pfq.front().priority & 7;
    auto *pkt = Queued::getPacket();
    if (!pkt)
        return nullptr;
    for (unsigned i = 0; i < Engines; ++i) {
        if (sources & (1U << i))
            ++stats.issued[i];
    }
    if (sources & (1U << BestOffset)) {
        const Addr addr = pkt->getAddr();
        offsetFills[blockIndex(addr) % offsetFills.size()] =
            {true, addr, 0, pkt->isSecure(), sources, observations};
    }
    return pkt;
}

void
CourseHybrid::notifyFill(const CacheAccessProbeArg &acc)
{
    if (!acc.pkt->cmd.isHWPrefetch())
        return;
    const Addr addr = blockAddress(acc.pkt->getAddr());
    auto &entry = offsetFills[blockIndex(addr) % offsetFills.size()];
    if (entry.valid && entry.address == addr && entry.secure == acc.pkt->isSecure()) {
        entry.valid = false;
        ++stats.bopFills;
        predictors[BestOffset]->notifyFill(acc);
    }
}

} // namespace gem5::prefetch
