#!/usr/bin/env python3
"""READ-ONLY dry validation of a burn plan against the console's placement
policy. No card access, no glitch, no burn.

Usage: python validate_plan.py [--dump PATH] [--plan PATH]
Defaults to the fp-25c5e753f0e813a6 card. For a new card, pass its dump/plan.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.environ.get("CONSOLE_HOST", os.path.expanduser("~/pico-ga100vfi-console/host")))
from ga100vfi.console import service as svc  # noqa: E402

DEF_DUMP = os.path.expanduser("~/cmp170hx-ffcalc/cards_v2/fp-25c5e753f0e813a6.json")
DEF_PLAN = os.path.expanduser("~/cmp170hx-ffcalc/plans_v2/fp-25c5e753f0e813a6.burn.json")

ap = argparse.ArgumentParser()
ap.add_argument("--dump", default=DEF_DUMP)
ap.add_argument("--plan", default=DEF_PLAN)
args = ap.parse_args()

dump = json.load(open(args.dump))
plan = json.load(open(args.plan))
rows = {k: (int(v, 16) if isinstance(v, str) else v) for k, v in dump["ff_rows"].items()}
layout = svc.ff_layout_from_rows(rows)
print("=== factory FF layout ===")
for k in ("ff_start", "ff_end", "ff_dec_end", "last_occupied", "burn_zone", "occupied_count"):
    print(f"  {k}: {layout[k]}")

print("\n=== FF records: ff_policy verdict ===")
bad = 0
for rec in plan["burn"]:
    row, val = rec["row"], int(rec["record"], 16)
    issues = svc.ff_policy(layout, row, value=val)
    blk = (val >> 6) & svc.FF_MAX_BLOCK
    last = layout["last_row_for_block"].get(blk, svc.FF_START - 1)
    status = "OK" if not issues else "REFUSED"
    if issues:
        bad += 1
    print(f"  row {row} <- 0x{val:08X}  block {blk} (last factory {last}): {status}")
    for i in issues:
        print(f"      ! {i}")

print("\n=== IFF macros 484-487 ===")
ff_rows = sorted(set(layout["occupied_rows"]) | {r["row"] for r in plan["burn"]})
iff = [(484, 0x082381FD), (485, 0x88888888), (486, 0x0823823D), (487, 0x00000008)]
for row, val in iff:
    issues = svc.iff_policy(layout, row, val, ff_rows)
    print(f"  row {row} <- 0x{val:08X}: {'OK' if not issues else 'REFUSED'}")
    for i in issues:
        print(f"      ! {i}")

print(f"\nRESULT: {bad} refused. " + ("PLACEMENT-COMPLIANT" if bad == 0 else "DO NOT BURN"))
