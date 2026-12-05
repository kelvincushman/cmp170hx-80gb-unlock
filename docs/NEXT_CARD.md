# Next Card Playbook — Step by Step

Complete procedure for unlocking a fresh CMP 170HX 8GB to A100-80G.

---

## Prerequisites Checklist

- [ ] Card installed, host boots on separate display GPU
- [ ] nvidia driver **unloaded + blacklisted** on the glitch host
- [ ] Pico 2 W connected → `/dev/ttyACM0`, firmware `pwmvid.uf2` (dalzyu)
- [ ] CH341A vBIOS backup taken (recovery net)
- [ ] Fan on card, card cold
- [ ] Repos: `cmp170hx-ffcalc`, `pico-ga100vfi`, `pico-ga100vfi-console`
- [ ] Console fail-stop patch verified (line 3077 = `else:` not `elif`)
- [ ] Python 3.11 via uv (ffcalc breaks on 3.14)
- [ ] Kernel headers installed (for driver build later)

---

## Phase 0: Capture & Plan (read-only)

```bash
cd ~/cmp170hx-ffcalc
sudo bash scripts/ffscan.sh
# If kernel rejects resource0 mmap (7.2+): uses ffprobe.ko automatically
# Extract FF rows from collected/probe_*.txt if needed:
uv run --python 3.11 python -m ffcalc mergeff cards_v2/fp-*.json collected/ffrows.txt
uv run --python 3.11 python -m ffcalc gen cards_v2/fp-*.json
uv run --python 3.11 python -m ffcalc sim cards_v2/fp-*.json plans_v2/fp-*.burn.json
uv run --python 3.11 python -m ffcalc verify plans_v2/fp-*.burn.json --dump cards_v2/fp-*.json
```

**Gate:** SIMULATION OK + verify OK. If defects differ from our example card, plan VALUES differ (rate_select, TPC reconfig are per-card). Never reuse another card's plan.

---

## Phase 1: Placement Validation (read-only)

```bash
python3 scripts/validate_plan.py --dump <card_dump.json> --plan <plan.burn.json>
```

Confirm: dec_end from card's rows, all records blank + after block's last factory record, IFF targets not on kill list. **0 refused = proceed.**

---

## Phase 2: Headless Probe (glitch, NO burn)

```bash
cd ~/pico-ga100vfi-console
sudo .venv/bin/python scripts/headless_burn.py --phase probe --bdf <BDF> --serial <CARD_SERIAL>
```

- Adaptive 280–380 mV, 2 s cooldown, poison-aware, max 30 attempts
- Expect `<< GOLDILOCKS` then revert
- If poison streak (5×) → stops safely
- If no convergence: cool card, retry. Don't hammer.

**Gate:** goldilocks=true in output.

---

## Phase 3: Trial Burn (row 297 ONLY)

**⚠️ Requires explicit human GO. Irreversible.**

```bash
sudo .venv/bin/python scripts/headless_burn.py --phase trial --go BURN-TRIAL --bdf <BDF> --serial <SERIAL>
```

- If window held from probe: burns immediately, no glitch
- If closed: re-glitches adaptively, then burns
- Expect: `row 297: VERIFY OK`, `burn_aborts: 0`

**Gate:** VERIFY OK. Any ABORT → STOP, diagnose.

---

## Phase 4: Cold Boot + Functional Confirmation

```bash
cd ~/pico-ga100vfi && sudo .venv/bin/python -m ga100vfi revert
# Cold boot: shutdown → hold power 10 s → boot fully
# After boot:
sudo .venv/bin/python -m ga100vfi classify --bdf <BDF>
sudo python3 scripts/confirm_burn.py --bdf <BDF>
lspci -nn -s <BDF>   # device ID unchanged
```

**Gate:** STATUS_OPT_FBP changed (0x852→0x840), STATUS_OPT_GPC changed (0xA4→0x0), max_link_speed increased, CRC=0x55, no poison. **Only then proceed.**

---

## Phase 5: Burn Remaining Records

**⚠️ Requires fresh human GO.**

```bash
sudo .venv/bin/python scripts/headless_burn.py --phase rest --go BURN-REST --bdf <BDF> --serial <SERIAL>
```

- 21 FF (ascending) + 4 IFF (last). Fail-stop armed.
- Expect: all VERIFY OK, burn_aborts=0.

---

## Phase 6: Build & Install 80 GB Driver

On the target machine (where the card will run):

```bash
# Ensure nvidia-open 610.43.03 source is available
./scripts/build_80gb.sh

# Install patched modules
sudo ./scripts/install_modules.sh

# Cold start (VM: qm stop && qm start; bare metal: power cycle)
```

---

## Phase 7: Final Verification

```bash
nvidia-smi --query-gpu=memory.total,clocks.max.sm --format=csv,noheader
# → 81920 MiB, 1695 MHz

python3 -c "import ctypes; l=ctypes.CDLL('libcuda.so.1'); l.cuInit(0); d=ctypes.c_int(); l.cuDeviceGet(ctypes.byref(d),0); s=ctypes.c_int(); l.cuDeviceGetAttribute(ctypes.byref(s),16,d); print('SMs:',s.value)"
# → 122 (or card's defect-adjusted ceiling)

nvidia-smi -q | grep -A12 'GPU Link Info'
# → Device Max: 4 (Gen4)

# Optional: enable MIG
sudo nvidia-smi -mig 1   # then reboot
nvidia-smi -lgip          # → 8g/4g/2g/1g profiles
```

**Definition of Done:**
- [ ] 80 GB (81920 MiB)
- [ ] 122 SM (or defect-adjusted)
- [ ] 1695 MHz SM clock
- [ ] Media engines present
- [ ] PCIe Gen4 capable (Device Max: 4)
- [ ] MIG 8 profiles (after enable + reboot)
- [ ] Device ID 0x20C2
- [ ] CUDA functional
- [ ] Stable under load (run a memory stress test)

---

## Notes

- The fuse burn is permanent. The driver patch is per-boot (survives reboot, resets on FLR).
- If you change identity to A100 (0x20B5), the unlocker's devId gate stops matching → rate/ECC/RECONFIG overrides cease. Our plan burns rate_select + tpc_reconfig to make those permanent regardless.
- 10 GB SKU cards typically have 40 GB physical (not 80). Check `fb_declared_fbp` and RIR state before planning.
- Always run a full framebuffer write/read stress test after unlock (Kate used pseudorandom words + L2 invalidation, vLLM, SGLang).
