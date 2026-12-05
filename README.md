# CMP 170HX → A100-80G: Full Hardware Unlock

**Turn an $80 mining card into a functional A100-80GB.** Permanent OTP fuse burn + patched open-source driver. No vBIOS flash. Device identity preserved.

```
Before:  8 GB HBM · 70 SMs · PCIe Gen1 · no media · no MIG
After:  80 GB HBM · 122 SMs · PCIe Gen4 · 5×NVDEC + NVJPG + OFA · MIG 8
```

Verified on Proxmox VE passthrough, Ubuntu 24.04, kernel 6.8, nvidia-open 610.43.03, CUDA 13.3.

---

## What This Is

The NVIDIA CMP 170HX is a physically complete GA100 die — the same silicon as the A100 datacenter GPU — sold as an Ethereum mining card with capabilities artificially restricted via OTP fuses and firmware-enforced register locks. The HBM2e stacks are 16 GB each (5 × 16 = 80 GB physical), but factory straps expose only 8 GB.

This repo documents and provides tools for the **complete unlock**:

1. **Voltage fault injection** (VFI) to open the fuse write window
2. **OTP fuse burn** — 26 records permanently enable compute, memory controllers, media engines, PCIe Gen4, MIG
3. **Patched nvidia-open driver** — extends the physical memory allocator to expose all 80 GB at boot

The result is functionally an A100-80G with **more SMs than retail** (122 vs 108) because the CMP die has fewer yield-harvested defects.

## Results (Verified 2026-12-05)

| Metric | Factory | After Unlock |
|--------|---------|--------------|
| Framebuffer | 8192 MiB | **81920 MiB (80 GB)** |
| SMs | 70 | **122** |
| SM Clock | throttled | **1695 MHz** |
| HBM Clock | — | **1728 MHz** |
| PCIe | Gen1 x8 | **Gen4 x16 capable** |
| NVDEC | 0 | **5** |
| NVJPG / OFA | 0 | **1 / 1** |
| MIG | 1 profile | **8g / 4g / 2g / 1g** |
| Device ID | 0x20C2 | 0x20C2 (preserved) |
| CUDA | — | **13.3 functional** |

FP16 FMA throughput: ~1.18× retail A100 (per [Kate's benchmarks](https://blog.kate.land/posts/using-voltage-glitching-to-unlock-the-a100/)).

## Repository Structure

```
├── README.md              ← you are here
├── docs/
│   ├── WRITEUP.md         ← full technical narrative
│   ├── SAFETY.md          ← hard rules (irreversible operations)
│   ├── TROUBLESHOOTING.md ← failure modes and recovery
│   └── NEXT_CARD.md       ← step-by-step playbook for a new card
├── patches/
│   └── 0001-cmp170hx-61043-80gb.patch  ← the 80 GB driver patch
├── scripts/
│   ├── headless_burn.py   ← integrated glitch + fuse burn (console worker)
│   ├── validate_plan.py   ← read-only placement validation
│   ├── confirm_burn.py    ← post-burn register readback
│   ├── build_80gb.sh      ← fetch source, apply patch, build modules
│   └── install_modules.sh ← install + depmod + initramfs
└── tools/
    └── read_geometry.py   ← diagnostic: read FBPA_CFG1 / LMR / RAMAMOUNT
```

## Quick Start (Existing Fuse-Burned Card)

If your card already has the fuses burned (STATUS_OPT_FBP = 0x840, GPC = 0):

```bash
# 1. Build the 80 GB patched driver for your kernel
./scripts/build_80gb.sh

# 2. Install
sudo ./scripts/install_modules.sh

# 3. Cold start (VM: qm stop && qm start; bare metal: power cycle)

# 4. Verify
nvidia-smi --query-gpu=memory.total --format=csv,noheader
# → 81920 MiB
```

## Quick Start (Fresh Card — Full Unlock)

See **[docs/NEXT_CARD.md](docs/NEXT_CARD.md)** for the complete procedure:
1. Capture fuse state (`ffcalc`)
2. Generate & validate burn plan
3. Glitch to Goldilocks window (Pico VFI)
4. Burn trial row → cold boot → confirm
5. Burn remaining records
6. Build & install 80 GB driver patch
7. Cold boot → verify 80 GB / 122 SM

## Requirements

- **Hardware:** CMP 170HX 8GB SKU (device `10de:20c2`), Pico 2 W / RP2040 glitcher ([dalzyu/pico-ga100vfi](https://github.com/dalzyu/pico-ga100vfi))
- **Software:** Linux x86-64, kernel headers, GCC, Python 3.8+, nvidia-open **610.43.03** driver source
- **Tools:** [cmp170hx-ffcalc](https://github.com/sayhellotojungle/cmp170hx-ffcalc) (fuse plan), [pico-ga100vfi-console](https://github.com/portz3r0/pico-ga100vfi-console) (glitch + burn)
- **Recovery:** CH341A SPI programmer + SOP8 clip (vBIOS backup before starting)

## The Two-Layer Unlock

| Layer | What it does | Persistence | Tool |
|-------|-------------|-------------|------|
| **Fuse burn** | Enables FBP/GPC/TPC/media/PCIe hardware permanently | OTP — survives everything | ffcalc + VFI glitcher |
| **Driver patch** | Sets memory geometry (CFG1/LMR) + extends PMA to 80 GB | Per-boot — must reapply after FLR/power loss | Patched nvidia.ko |

**Neither alone gives 80 GB.** Fuses without the driver patch → 10 GB. Driver patch without fuses → 64 GB max (floorswept blocks reject access). Both together → 80 GB.

## Critical: The 80 GB Patch Fix

The community "170hx-64g" bundle hardcodes **two** values for 64 GB. For 80 GB, change **both**:

```c
// PMA extension target (mem_mgr.c + osinit.c)
const NvU64 targetFbBytes = 0x0000001400000000ULL;  // 80 GB (was 0x1000000000 = 64 GB)

// LMR register write (kernel_gsp.c BAR0 write table)
{ 0x00100ce0U, 0x0000028bU, "LMR" },  // 80 GB range (was 0x0000020b = 64 GB)
```

**Changing only `targetFbBytes` without LMR → GSP boot error 0x29 (fatal, GPU won't initialize).**

## Safety

⚠️ **Fuse burning is physically irreversible.** A wrong value can brick the card permanently.

- Read **[docs/SAFETY.md](docs/SAFETY.md)** before touching anything
- Never burn defective blocks (factory-bad silicon)
- Never burn rows 0/1, ROW_REMAP, or DEVID→A100
- Single-row trial first, cold-boot confirm, then remaining records
- Fail-stop on any VERIFY FAIL / ABORT / 0xBADF
- Human confirmation before every irreversible write

## Credits & References

- [Kate — Using voltage glitching to unleash the A100 in my mining card](https://blog.kate.land/posts/using-voltage-glitching-to-unlock-the-a100/) (primary research)
- [kate-land/ga100vfi](https://github.com/kate-land/ga100vfi) (original VFI resources)
- [sayhellotojungle/cmp170hx-ffcalc](https://github.com/sayhellotojungle/cmp170hx-ffcalc) (fuse plan calculator)
- [dalzyu/pico-ga100vfi](https://github.com/dalzyu/pico-ga100vfi) (RP2350 glitcher firmware + CLI)
- [portz3r0/pico-ga100vfi-console](https://github.com/portz3r0/pico-ga100vfi-console) (integrated glitch + burn)
- [amoghmunikote/cmpunlocker](https://github.com/amoghmunikote/cmpunlocker) (software-only unlock, 64 GB)
- [NVIDIA/open-gpu-kernel-modules](https://github.com/NVIDIA/open-gpu-kernel-modules) (MIT/GPL-2.0 driver source)
- Jon Pry — *A Canary in the Crypto Mine* (Falcon BootROM ROP, 2026)

## License

Documentation and original scripts: MIT.  
Patch derived from NVIDIA open-gpu-kernel-modules: MIT (NVIDIA's dual-license, MIT option selected).  
No NVIDIA firmware binaries are distributed.
