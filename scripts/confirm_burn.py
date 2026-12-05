#!/usr/bin/env python3
"""READ-ONLY post-burn confirmation. No fuse writes, no glitch.
Reads burned rows back + STATUS_OPT shadows + TPC per-GPC status.
Usage: sudo python confirm_trial.py [--bdf BDF]
"""
import argparse
import sys
import os

sys.path.insert(0, os.environ.get("CONSOLE_HOST", os.path.expanduser("~/pico-ga100vfi-console/host")))
from ga100vfi.console import service as svc
from ga100vfi.bar0 import Bar0, ensure_mem_decode

ap = argparse.ArgumentParser()
ap.add_argument("--bdf", default="0000:03:00.0")
args = ap.parse_args()

ensure_mem_decode(args.bdf)
with Bar0(args.bdf) as bar:
    rd, wr = bar.rd32, bar.wr32
    print("=== Burned row readbacks ===")
    rows = {297:0x80070141,298:0x06010181,299:0x018001C1,300:0x00060201,
            301:0x00000241,302:0x000002C1,303:0x40000301,304:0x00000341,
            305:0x02000381,306:0x040003C1,307:0x00000401,308:0x00000441,
            309:0x420004C1,310:0x18000501,311:0x000005C1,312:0x00000681,
            313:0x000006C1,314:0x058009C2,315:0x00510BC2,316:0x00240C42,
            317:0x00001382,318:0x360013C2,484:0x082381FD,485:0x88888888,
            486:0x0823823D,487:0x00000008}
    ok = 0
    for r, want in sorted(rows.items()):
        got = svc.read_row_via(rd, wr, r)
        match = got == want
        ok += match
        print(f"  row {r}: 0x{got:08X} {'MATCH' if match else 'MISMATCH (want 0x%08X)' % want}")
    print(f"\n{ok}/{len(rows)} rows match")
    print("\n=== STATUS_OPT_* (factory -> now) ===")
    named = {"STATUS_OPT_GPC":(0x820C1C,0xA4),"STATUS_OPT_FBP":(0x820D38,0x852),
             "STATUS_OPT_NVJPG":(0x820C0C,None),"STATUS_OPT_OFA":(0x820E34,None),
             "FBP_DEFECTIVE":(0x8205CC,0x840),"FBPA_DEFECTIVE":(0x8205D0,0xC03000)}
    for name,(off,fac) in named.items():
        v = rd(off)
        tag = "" if fac is None else ("  (unchanged)" if v==fac else "  << CHANGED")
        fs = "n/a" if fac is None else hex(fac)
        print(f"  {name:20s} 0x{off:06X}: factory {fs} -> now 0x{v:08X}{tag}")
    print("\n=== TPC status per GPC (0x820C38+4n) ===")
    for g in range(8):
        v = rd(0x820C38 + 4*g)
        print(f"  GPC{g}: 0x{v:08X}")
