#ifndef __MEM_CACHE_PREFETCH_COURSE_HYBRID_HH__
#define __MEM_CACHE_PREFETCH_COURSE_HYBRID_HH__

#include <array>
#include <cstdint>

#include "mem/cache/prefetch/queued.hh"

namespace gem5
{

struct CourseHybridPrefetcherParams;

namespace prefetch
{

class CourseHybrid : public Queued
{
  public:
    explicit CourseHybrid(const CourseHybridPrefetcherParams &p);
    void setParentInfo(System *sys, ProbeManager *pm, unsigned blk) override;
    void calculatePrefetch(const PrefetchInfo &pfi,
                           std::vector<AddrPriority> &addresses,
                           const CacheAccessor &cache) override;
    PacketPtr getPacket() override;
    void notifyFill(const CacheAccessProbeArg &acc) override;

  private:
    static constexpr unsigned Engines = 3;
    static constexpr unsigned Tracks = 64;
    static constexpr unsigned Window = 128;
    enum Engine { Tagged = 0, Stride = 1, BestOffset = 2 };

    struct Score
    {
        unsigned predictions = 0;
        unsigned matches = 0;
        unsigned unique = 0;
        unsigned rank = 0;
        bool active = true;
    };
    struct PcEntry
    {
        bool valid = false;
        Addr pc = 0;
        unsigned accesses = 0;
        uint64_t epochStart = 0;
        std::array<Score, Engines> score{};
    };
    struct Candidate
    {
        bool valid = false;
        Addr address = 0;
        Addr pc = 0;
        bool secure = false;
        unsigned sources = 0;
        uint64_t observedAt = 0;
    };

    std::array<PcEntry, Tracks> pcTable{};
    std::array<Candidate, 256> candidates{};
    std::array<Candidate, 64> offsetFills{};
    std::vector<Queued *> predictors;
    const unsigned mode;
    uint64_t observations = 0;

    unsigned pcIndex(Addr pc) const;
    void observe(const PrefetchInfo &pfi);
    void update(PcEntry &entry);

    struct HybridStats : public statistics::Group
    {
        explicit HybridStats(statistics::Group *parent);
        statistics::Vector trained;
        statistics::Vector generated;
        statistics::Vector matched;
        statistics::Vector unique;
        statistics::Vector selected;
        statistics::Vector issued;
        statistics::Scalar merged;
        statistics::Scalar bopFills;
        statistics::Scalar crossPcMatches;
        statistics::Scalar changes;
    } stats;
};

} // namespace prefetch
} // namespace gem5

#endif
