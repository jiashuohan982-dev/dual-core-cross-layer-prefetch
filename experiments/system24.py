import os
"""Run the single-core and dual-core prefetch experiments in gem5 SE mode."""
import argparse
import os

import m5
from m5 import objects as o
from m5.params import NULL

p = argparse.ArgumentParser()
p.add_argument("binary", nargs="+", help="one static RISC-V executable per core")
p.add_argument("--policy", default="none")
p.add_argument("--legacy-trigger", action="store_true")
p.add_argument("--max-ticks", type=int, default=0)
args = p.parse_args()
if len(args.binary) not in (1, 2):
    p.error("provide one or two executables")


class Lab2BP(o.BranchPredictor):
    conditionalBranchPred = o.TAGE_SC_L_64KB()
    btb = o.SimpleBTB(numEntries=2048)
    ras = o.ReturnAddrStack(numEntries=48)
    instShiftAmt = 2


def native(name):
    classes = {
        "tagged": o.TaggedPrefetcher,
        "stride": o.StridePrefetcher,
        "bop": o.BOPPrefetcher,
        "ampm": o.AMPMPrefetcher,
        "spp": o.SignaturePathPrefetcher,
        "isb": o.IrregularStreamBufferPrefetcher,
    }
    options = {} if args.legacy_trigger else dict(
        on_data=True, on_inst=False, on_read=True, on_write=False,
        on_miss=False, prefetch_on_access=True, prefetch_on_pf_hit=False,
        cache_snoop=True, queue_size=32,
    )
    if name == "isb":
        # ISB learns transitions per instruction from the PC in demand requests.
        options["use_virtual_addresses"] = False
    return classes[name](**options)


def prefetcher():
    if args.policy == "none":
        return NULL
    modes = {"static": 0, "pc": 1, "split": 2, "split-unique": 3,
             "output": 4}
    if args.policy in modes:
        return o.CourseHybridPrefetcher(
            predictors=[native("tagged"), native("stride"), native("bop")],
            mode=modes[args.policy], on_inst=False, on_write=False,
            prefetch_on_access=True, prefetch_on_pf_hit=False,
            cache_snoop=True, queue_size=32,
        )
    if args.policy == "multi":
        return o.MultiPrefetcher(prefetchers=[native(n) for n in ("tagged", "stride", "bop")])
    return native(args.policy)


def cache(size, assoc, latency, mshrs, targets, **kwargs):
    return o.Cache(size=size, assoc=assoc, tag_latency=latency,
                   data_latency=latency, response_latency=latency,
                   mshrs=mshrs, tgts_per_mshr=targets, **kwargs)


system = o.System()
system.clk_domain = o.SrcClockDomain(clock="1GHz", voltage_domain=o.VoltageDomain())
system.mem_mode = "timing"
system.mem_ranges = [o.AddrRange("512MiB")]
system.cpu = [o.RiscvO3CPU(cpu_id=i, branchPred=Lab2BP()) for i in range(len(args.binary))]
system.membus = o.SystemXBar()
system.system_port = system.membus.cpu_side_ports
system.mem_ctrl = o.MemCtrl(dram=o.DDR3_1600_8x8(range=system.mem_ranges[0]))
if os.getenv("BW")=="low":
    system.mem_ctrl.dram.tBURST="7.5ns"
system.mem_ctrl.port = system.membus.mem_side_ports

if True:
    system.l3bus = o.L2XBar()
    system.l3 = cache("2MiB", 16, 16, 64, 20, replacement_policy=(o.RRIPRP() if os.getenv("RRIP")=="1" else o.LRURP()))
    system.l3.cpu_side = system.l3bus.mem_side_ports
    system.l3.mem_side = system.membus.cpu_side_ports
    downstream = system.l3bus
else:
    downstream = system.membus

system.workload = o.SEWorkload.init_compatible(os.path.abspath(args.binary[0]))
for i, (cpu, binary) in enumerate(zip(system.cpu, args.binary)):
    cpu.icache = cache("16KiB", 2, 2, 4, 20)
    cpu.dcache = cache("64KiB", 2, 2, 4, 20)
    cpu.l2bus = o.L2XBar()
    cpu.l2cache = cache("256KiB", 8, 20, 20, 12, prefetcher=prefetcher())
    cpu.icache.cpu_side = cpu.icache_port
    cpu.dcache.cpu_side = cpu.dcache_port
    cpu.icache.mem_side = cpu.l2bus.cpu_side_ports
    cpu.dcache.mem_side = cpu.l2bus.cpu_side_ports
    cpu.l2cache.cpu_side = cpu.l2bus.mem_side_ports
    cpu.l2cache.mem_side = downstream.cpu_side_ports
    cpu.createInterruptController()
    cpu.workload = o.Process(pid=100 + i, cmd=[os.path.abspath(binary)])
    cpu.createThreads()

root = o.Root(full_system=False, system=system)
m5.instantiate()
for var in ["WARM","ROI"]:
    n=int(os.environ[var])*1000
    begin=m5.curTick()
    event=m5.simulate(n)
    print("WINDOW",var,begin,m5.curTick(),event.getCause(),flush=True)
    assert m5.curTick()==begin+n
    if var=="WARM":
        m5.stats.reset()

