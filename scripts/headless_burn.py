#!/usr/bin/env python3
"""Headless integrated glitch+burn for CMP 170HX (GA100).

Reuses the console's AUDITED campaign_worker UNCHANGED: lean poison-aware
glitch + mandatory VRM cooldown + in-window burn_execute (two-step FF,
fsync journal, readback verify, fail-stop). No web server, no UI polling.

Phases:
  probe  glitch to Goldilocks, NO burn, revert after (safe convergence test)
  trial  burn ONLY row 297 (0x80070141), hold window on VERIFY OK
  rest   burn remaining 21 FF records + IFF macros 484-487 LAST
  full   all 22 FF + IFF (row 297 skips as ALREADY BURNED if trial done)

Run: sudo <console>/.venv/bin/python headless_burn.py --phase trial --go BURN-TRIAL
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.environ.get("CONSOLE_HOST", os.path.expanduser("~/pico-ga100vfi-console/host")))
from ga100vfi.console import service as svc          # noqa: E402
from ga100vfi.bar0 import Bar0, brd_serial, ensure_mem_decode  # noqa: E402

PLAN = os.environ.get("BURN_PLAN", os.path.expanduser("~/cmp170hx-ffcalc/plans_v2/fp-25c5e753f0e813a6.burn.json"))
EXPECTED_SERIAL = "1322821092672"
BDF = "0000:03:00.0"

IFF = [
    {"row": 484, "value": 0x082381FD, "old": 0, "kind": "iff"},
    {"row": 485, "value": 0x88888888, "old": 0, "kind": "iff"},
    {"row": 486, "value": 0x0823823D, "old": 0, "kind": "iff"},
    {"row": 487, "value": 0x00000008, "old": 0, "kind": "iff"},
]


def build_records(phase: str, plan_path: str = PLAN) -> list[dict]:
    plan = json.load(open(plan_path))
    ff = [{"row": r["row"], "value": int(r["record"], 16), "old": 0, "kind": "ff"}
          for r in plan["burn"]]
    if phase == "trial":
        return ff[:1]
    if phase == "rest":
        return ff[1:] + IFF
    if phase == "full":
        return ff + IFF
    return []


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bdf", default=BDF)
    ap.add_argument("--port", default="/dev/ttyACM0")
    ap.add_argument("--phase", choices=["probe", "trial", "rest", "full"], default="probe")
    ap.add_argument("--go", default="", help="required: BURN-<PHASE> for burn phases")
    ap.add_argument("--plan", default=PLAN, help="path to burn plan JSON")
    ap.add_argument("--serial", default=EXPECTED_SERIAL, help="expected card serial")
    ap.add_argument("--max-attempts", type=int, default=30)
    ap.add_argument("--cooldown", type=float, default=2.0)
    ap.add_argument("--min-v", type=int, default=280)
    ap.add_argument("--max-v", type=int, default=380)
    args = ap.parse_args()

    records = build_records(args.phase, args.plan)
    burning = bool(records)
    if burning and args.go != f"BURN-{args.phase.upper()}":
        print(f"REFUSED: phase '{args.phase}' burns fuses — requires "
              f"--go BURN-{args.phase.upper()} (explicit human GO). No writes.")
        return 2

    bound = svc.driver_of(args.bdf)
    if bound:
        print(f"REFUSED: driver '{bound}' bound to {args.bdf} — unload first.")
        return 2
    ensure_mem_decode(args.bdf)
    with Bar0(args.bdf) as bar:
        serial = brd_serial(bar.mm)
    if serial != args.serial:
        print(f"REFUSED: card serial {serial!r} != expected {args.serial!r} "
              "— plan does not belong to this card. No writes.")
        return 2

    svc.CFG["bdf"] = args.bdf
    svc.CFG["mock"] = None
    os.makedirs(svc.CFG["state_dir"], exist_ok=True)
    svc.glitch_stop.clear()

    params = {
        "bdf": args.bdf, "port": args.port,
        "adaptive": True, "min_v": args.min_v, "max_v": args.max_v,
        "delay": 117, "pw": 198, "pulses": 3, "gap": 150, "t_dip": -60,
        "max_attempts": args.max_attempts, "cooldown_s": args.cooldown,
        "poison_stop": 5, "trace": False, "ack_uncertain": False,
        "no_revert": burning,
    }
    print(f"=== phase={args.phase} burning={burning} "
          f"records={[(r['row'], hex(r['value']), r['kind']) for r in records]} ===",
          flush=True)
    svc.campaign_worker(params, records)
    print("=== STATS ===", flush=True)
    print(json.dumps(svc.GLITCH["stats"], indent=2))
    print("result:", svc.GLITCH.get("result"),
          "| window_held:", svc.GLITCH.get("window_held"),
          "| error:", svc.GLITCH.get("error"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
