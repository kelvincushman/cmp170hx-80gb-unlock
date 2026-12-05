# Full Technical Writeup: CMP 170HX → A100-80G

**Date:** 2026-12-05  
**Card:** CMP 170HX 8GB SKU, GA100 die, SN 1322821092672  
**Result:** 80 GB / 122 SM / Gen4 / media / MIG / CUDA 13.3 — fully functional

---

## 1. Background

The NVIDIA CMP 170HX is a GA100 die sold as an Ethereum mining card. Physically, it is the same silicon as the A100 datacenter GPU:

- **128 SMs** as fabbed (12 FBPs, 8 GPCs, 5 HBM2e stacks × 16 GB = 80 GB)
- Factory fuses restrict it to **70 SMs, 8 GB exposed, PCIe Gen1, no media engines, no MIG**
- The restrictions are product segmentation, not absent hardware

~90% of 8 GB SKU cards have the full 80 GB HBM physically present (Kate's sample of 10 cards: 9 had 80 GB, 1 had 64 GB). The 10 GB SKU typically has 40 GB physical.

### Two Restriction Mechanisms

| Mechanism | What it controls | How to defeat |
|-----------|-----------------|---------------|
| **OTP fuses** (rows 0–511) | Floorsweep: which FBPs/GPCs/TPCs/media/PCIe are enabled | Voltage fault injection → burn replacement FF records |
| **Runtime registers** (PLM-locked) | Memory geometry (CFG1/LMR), compute rate (SS0/SS1), ECC | Falcon BootROM exploit → patched driver writes at boot |

Software-only tools (cmpunlocker) defeat the runtime locks but cannot change fuses → max 64 GB, 70 SMs. Hardware unlock (VFI + fuse burn) defeats both → 80 GB, 122+ SMs.

---

## 2. The Fuse Controller

GA100's fuse macro contains 16,384 eFuses (512 rows × 32 bits):

- **Rows 0–221:** Regular fuses (control words, defective masks). Irreversible without RIR.
- **Rows 222–487:** Fuseless Fuses (FF). A JTAG-chain-like script: each row encodes `(chain, block, 16-bit value)`. Later records override earlier ones for the same block. **This is what we burn.**
- **Rows 488–507:** IFF (instruction format). Used for SS0/SS1 macro writes.
- **RIR (8 rows):** Repair mechanism. On 8 GB SKU: all 16 slots factory-full. Cannot override hard-row defects.

### FF Record Format

```
bits[4:0]  = chain (1 or 2)
bit[5]     = 0 for FF, 1 for IFF
bits[15:6] = block number (10-bit)
bits[31:16] = new 16-bit value for that block
```

Example: `0x80070141` = chain 1, block 5, data `0x8007` → clears FBIO_DISABLE floorsweep bits.

### Key Option Words (Chain 1)

| Field | Bits | Blocks | Effect |
|-------|------|--------|--------|
| FBIO_DISABLE | 83–106 | 5–6 | Memory I/O floorsweep |
| FBPA_DISABLE | 107–130 | 6–8 | Memory subpartition floorsweep |
| GPC_DISABLE | 131–138 | 8 | GPC floorsweep |
| TPC_GPCn_DISABLE | 187+8n | 11–15 | Per-GPC TPC masks |
| FBP_DISABLE | 307–318 | 19 | Framebuffer partition floorsweep |
| NVDEC_DISABLE | 139–143 | 8 | Video decode engines |
| SYS_PIPE_DISABLE | 372–379 | 23 | MIG pipes |
| NVLINK_DISABLE | 368–370 | 23 | NVLink |

### The Defective Floor

`*_DEFECTIVE` masks live in **hard rows** (0–221). FF records cannot reach them. Our card:
- `FBP_DEFECTIVE = 0x840` → FBP 6 and 11 permanently dead
- 3 defective TPCs (GPC2·T3, GPC5·T6, GPC7·T7)

The burn plan sets `*_DISABLE = *_DEFECTIVE` (never below). This enables all *good* hardware while respecting factory defects. **Clearing defective bits bricks the card** (GSP boot failure, fuse macro half-complete — documented in ffcalc §13).

---

## 3. Voltage Fault Injection

### Hardware

- **Pico 2 W** (RP2350) running [dalzyu/pico-ga100vfi](https://github.com/dalzyu/pico-ga100vfi) firmware (`pwmvid.uf2`)
- Intercepts PWMVID signal between GA100 and MP2888B VRM
- Commands timed voltage dips via PMBus VOUT_COMMAND (6.25 mV/LSB resolution)
- PEX_RST timing reference for glitch alignment

### The Goldilocks Window

The goal: disrupt row 0/1 control-fuse sensing so that:
- `DSOV = 0` (software override enabled)
- `CRC_STATUS = 0x55` (fuse chains parsed cleanly)
- `PRIV_MASK = 0xFFFFFFFF` (PLMs open)
- `SBFE = 0` (secured burn feature disabled → FF writes allowed)

This is a **3D search** over (v_dip, delay, pulse_width). The window is:
- **Die-specific** (varies per card)
- **Temperature-sensitive** (shifts between sessions)
- **Non-monotonic** in voltage (islands, not a simple band)

Our card hit Goldilocks at **306 mV / delay 117 µs / pw 198 µs** on 2026-12-05 (previously 375 mV on 2026-12-04). The adaptive Thompson-sampling planner found it in 6 shots.

### Critical Lessons

1. **PMBus quantization:** voltages snap to 6.25 mV grid. "352–354 mV" is physically unreachable — only codes 350.0 and 356.25 exist in that range.
2. **VRM cooldown:** back-to-back shots fatigue the VRM → readings become noise → poison. Mandatory 1–2 s inter-shot rest.
3. **Poison awareness:** `0xBADFxxxx` on FUSECTRL/DSOV = controller poisoned. Stop reads immediately (host-hang risk). Cold power-cycle recovers.
4. **EN_SW_OVERRIDE write:** the dalzyu CLI writes this every shot (poison source). The console's upgraded classify makes it opt-in/read-only.
5. **Window persistence:** once EN_SW_OVERRIDE=1 latches, the write window survives rail revert and PEX_RST. You can burn minutes later without re-glitching.

---

## 4. The Fuse Burn

### Plan Generation (ffcalc)

```bash
cd ~/cmp170hx-ffcalc
sudo bash scripts/ffscan.sh                    # capture 512 rows + registers
uv run --python 3.11 python -m ffcalc gen cards_v2/fp-*.json
uv run --python 3.11 python -m ffcalc sim cards_v2/fp-*.json plans_v2/fp-*.burn.json
uv run --python 3.11 python -m ffcalc verify plans_v2/fp-*.burn.json --dump cards_v2/fp-*.json
```

Our plan: **22 FF records + 4 IFF macros = 26 total**. All placement-validated against the card's factory layout (occupied rows 222–296, blank 297–487, dec_end=487).

### Burn Execution

Used the **console's audited `campaign_worker` headless** (no web server, no UI polling):
- Poison-aware read-only classify
- 2 s VRM cooldown
- `burn_execute`: two-step FF burn (step A: chain-cleared inert word + verify; step B: OR chain bits + verify)
- fsync journal before every write
- Fail-stop on any non-VERIFY OK

**Trial:** row 297 (`0x80070141`, FBIO_DISABLE block 5) → VERIFY OK  
**Rest:** rows 298–318 + IFF 484–487 → all 25 VERIFY OK, zero aborts

### Post-Burn Confirmation (Cold Boot)

| Register | Factory | After Burn |
|----------|---------|------------|
| STATUS_OPT_GPC | 0xA4 | **0x0** (all GPCs enabled) |
| STATUS_OPT_FBP | 0x852 | **0x840** (dead 6+11 stay off) |
| max_link_speed | 2.5 GT/s | **16.0 GT/s (Gen4)** |
| CRC_STATUS | 0x55 | 0x55 (integrity preserved) |

---

## 5. The Runtime Driver Unlock (80 GB)

### Why Fuses Alone Give Only 10 GB

Fuse burns enable the FBP *controllers*, but the **memory geometry mapping** (how much HBM the driver sees) is set by runtime registers:
- `FBPA_CFG1` (0x9a0204): HBM stack configuration
- `MMU_LMR` (0x100ce0): LOCAL_MEMORY_RANGE
- `CSTATUS_RAMAMOUNT` (0x9a020c): capacity advertisement

These are PLM-locked and rewritten every boot by the host-side unlocker. Without them, the driver uses factory geometry → 10 GB.

### The 610-Memory Kernel Patch

The `cmpunlocker-610-memory` approach patches the nvidia-open 610.43.03 driver source:

1. **GSP signature exploit:** replaces `.fwsignature_ga100` ELF section with a ROP chain that opens 4 PLM registers (WPR_CFG, FBPA, WPR, FEAT) during Falcon BootROM load
2. **Host BAR0 writes:** with PLM open, writes CFG1, LMR, SS0, SS1
3. **PMA extension:** `memmgrCmp170hxLateExtendHighPmaRegion()` extends the physical memory allocator beyond the stock 8 GB region
4. **Persistent SW state:** `NV_FLAG_PERSISTENT_SW_STATE` for device 0x20C2

### The 80 GB Fix (Two Constants)

The community "170hx-64g" bundle hardcodes:
```c
targetFbBytes = 0x0000001000000000ULL;  // 64 GB
LMR write     = 0x0000020bU;            // 64 GB memory range
```

For 80 GB, **both** must change:
```c
targetFbBytes = 0x0000001400000000ULL;  // 80 GB
LMR write     = 0x0000028bU;            // 80 GB memory range
```

**Failure mode if only targetFbBytes changed:** GSP booter error 0x29 (geometry mismatch between fb_length=80GB and LMR=64GB range). GPU fails to initialize. "No devices were found."

### Build & Install

```bash
# Extract NVIDIA source, apply patch, build for running kernel
./scripts/build_80gb.sh

# Install modules, depmod override, initramfs
sudo ./scripts/install_modules.sh

# Cold start (VM stop+start, or bare-metal power cycle)
```

### Verification

```
nvidia-smi: 81920 MiB / 1695 MHz SM / 1728 MHz HBM
CUDA: 122 SMs (cuDeviceGetAttribute MULTIPROCESSOR_COUNT)
PCIe: Device Max Gen4, x16
Media: Encoder/Decoder/OFA utilization counters present
```

---

## 6. Proxmox VE Passthrough Notes

- VM machine type: **q35** (required for PCIe passthrough)
- GPU on host: `vfio-pci` bound, blacklisted from nvidia
- Guest sees card at `0000:01:00.0` (host BDF differs)
- PCIe link trains at Gen1 x16 in VM (virtual bridge limitation); **Device Max = Gen4** confirms card capability
- VM **stop + start** (not warm reboot) gives GPU a full device reset
- BAR1 = 64 MiB (small; resizable BAR patch may improve large-transfer performance)
- MIG toggle triggers in-driver FLR → resets geometry → requires reboot

---

## 7. What the Fuse Burn Gained vs Software-Only

| Feature | cmpunlocker alone | + Fuse burn | Permanent? |
|---------|-------------------|-------------|------------|
| Memory | 64 GB | **80 GB** | Geometry is runtime; fuses enable the FBPs |
| SMs | 70 | **122** | ✅ Permanent |
| Media | 0 | **5 NVDEC + NVJPG + OFA** | ✅ Permanent |
| PCIe | Gen2 | **Gen4** | ✅ Permanent |
| MIG | No | **8 profiles** | ✅ Permanent |
| Compute rate | Volatile override | **Fused full-speed** | ✅ Independent of unlocker |

The user already had 64 GB via cmpunlocker before the fuse burn. The burn's value: **+52 SMs, media, Gen4, MIG, and independence from the volatile rate override.**

---

## 8. Session Timeline

| Time (UTC) | Event |
|------------|-------|
| 11:12 | 60-shot CLI campaign: 0 goldilocks, ended poisoned (VRM fatigue) |
| 11:27–13:18 | Failed 375 mV re-tests (poisoned card, then wedged card) |
| 13:45 | True cold cycle → card recovered |
| 13:56 | Adaptive campaign: **GOLDILOCKS at 306 mV**, shot 6 |
| 14:10 | Headless probe: burn gate OPEN (window held) |
| 14:15 | **Trial burn row 297: VERIFY OK** |
| 14:39 | **Rest burn: 25 records ALL VERIFY OK** |
| 14:50 | Cold boot: STATUS_OPT confirmed, Gen4 max |
| 17:20 | Card transferred to Proxmox server, 64 GB driver installed |
| 17:44 | 80 GB attempt #1: failed (LMR mismatch, error 0x29) |
| 18:00 | 80 GB attempt #2: **LMR=0x28B fix → 81920 MiB / 122 SMs** ✅ |

---

## 9. Key Corrections to Prior Community Knowledge

| Claim | Correction | Source |
|-------|------------|--------|
| "Sweet spot 352–354 mV" | Unreachable (6.25 mV PMBus grid). Window is 3D, adaptive. | firmware mv_to_code |
| "Lean CLI doesn't poison" | It does: EN_SW_OVERRIDE write + no cooldown → fatigue | 60-shot telemetry |
| "Console poisons via UI" | Headless worker is safe; concurrent /api/live polling was the issue | probe/trial/rest clean |
| "Dead FBPs cap at 64 GB" | Wrong: 12 FBPs fabbed, 2 dead = 10 active = 80 GB | Kate's blog, same 0x840 mask |
| "80 GB needs identity change" | No: 0x20C2 preserved, geometry registers handle capacity | ffcalc docs, measured |
| "targetFbBytes alone gives 80 GB" | Must also change LMR 0x20B→0x28B or GSP dies (0x29) | This session |
