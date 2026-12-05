#!/usr/bin/env python3
"""Read memory geometry registers (READ-ONLY diagnostic).
Usage: sudo python3 read_geometry.py [--bdf 0000:01:00.0]
"""
import argparse, os, mmap, struct

ap = argparse.ArgumentParser()
ap.add_argument("--bdf", default="0000:01:00.0")
args = ap.parse_args()

path = f"/sys/bus/pci/devices/{args.bdf}/resource0"
fd = os.open(path, os.O_RDWR | os.O_SYNC)
mm = mmap.mmap(fd, 16 << 20, mmap.MAP_SHARED, mmap.PROT_READ | mmap.PROT_WRITE)

regs = [
    ("FBPA_CFG1", 0x9A0204, "HBM geometry broadcast"),
    ("MMU_LMR", 0x100CE0, "LOCAL_MEMORY_RANGE"),
    ("RAMAMOUNT", 0x9A020C, "Capacity advertisement"),
    ("GFW_BOOT", 0x118234, "GSP boot status (0x3FF=complete)"),
    ("FEAT_OVR_PLМ", 0x823804, "Feature override PLM"),
    ("SS0", 0x82381C, "Compute rate override 0"),
    ("SS1", 0x823820, "Compute rate override 1"),
]

print(f"Device: {args.bdf}\n")
for name, off, desc in regs:
    val = struct.unpack_from("<I", mm, off)[0]
    print(f"  {name:16s} (0x{off:06X}) = 0x{val:08X}  # {desc}")

# Decode CFG1
cfg1 = struct.unpack_from("<I", mm, 0x9A0204)[0]
strap = (cfg1 >> 16) & 0xFF
feature = (cfg1 >> 8) & 0xFF
per_stack = {0x44: 2, 0x54: 2, 0x55: 4, 0x66: 8, 0x70: 8, 0x77: 16}.get(strap, 0)
stacks = 4 if feature == 0x00 else (5 if feature == 0x90 else 0)
print(f"\n  CFG1 decode: strap=0x{strap:02X} feature=0x{feature:02X} → {stacks} stacks × {per_stack} GB = {stacks*per_stack} GB")

lmr = struct.unpack_from("<I", mm, 0x100CE0)[0]
ram = struct.unpack_from("<I", mm, 0x9A020C)[0]
print(f"  LMR=0x{lmr:X} ({'80GB' if lmr==0x28B else '64GB' if lmr==0x20B else 'other'} range)")
print(f"  RAMAMOUNT=0x{ram:X} → {ram * 20} MiB advertised")

mm.close()
os.close(fd)
