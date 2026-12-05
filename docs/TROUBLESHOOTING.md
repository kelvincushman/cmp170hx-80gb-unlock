# Troubleshooting

## Glitch / Fuse Burn Issues

### Card poisoned (0xBADF on FUSECTRL/DSOV)
**Symptom:** BAR0 reads return 0xBADFxxxx. Host may hang on further reads.  
**Cause:** Over-glitching, VRM fatigue (no cooldown), EN_SW_OVERRIDE accumulation.  
**Fix:** Stop ALL reads. Cold power-cycle (hold power 10 s). Nothing burned. Verify with `classify` after.

### Card off-bus (lspci shows nothing)
**Symptom:** GA100 absent from lspci/sysfs after reboot.  
**Cause:** Warm reboot doesn't drain card rails. Wedged PCIe island.  
**Fix:** True cold cycle — PSU switch off 30 s, or hold power 10 s. Check PCIe power connectors seated.

### Goldilocks not reached
**Symptom:** Adaptive campaign exhausts budget without goldilocks=true.  
**Causes:**
- Voltage range too narrow (PMBus quantization: only 2 codes in 348–360)
- VRM fatigue from back-to-back shots (use 2 s cooldown)
- Card warm (window shifts with temperature)
- Wrong timing seed

**Fix:** Wide bounds (280–380 mV), adaptive 3D, 2 s cooldown, cold card, budget 15–30. Don't pin a voltage.

### Single-shot campaign wedges card on `lost`
**Symptom:** Budget-1 campaign gets `lost`, card stays down.  
**Cause:** No follow-up reset after link-down. Multi-shot campaigns self-recover.  
**Fix:** Never use budget-1 for exploration. Use multi-shot (≥10).

### Burn ABORT — guard failure
**Symptom:** `ABORT — guard failure (no Goldilocks window): DSOV(got 1 want 0)`  
**Cause:** Window closed between glitch and burn.  
**Fix:** Re-glitch (headless worker does this automatically). Or burn in held window immediately.

### Burn ABORT — row occupied
**Symptom:** `ABORT — row N reads 0xXXXX, expected old 0x0`  
**Cause:** Row already burned (previous attempt) or wrong placement.  
**Fix:** If value matches target → ALREADY BURNED (safe skip). Otherwise re-validate placement.

## Driver / Memory Issues

### nvidia-smi shows 10 GB after fuse burn
**Cause:** Runtime geometry unlock not applied. Fuses enable hardware but don't set memory mapping.  
**Fix:** Install patched 610-memory driver (see scripts/build_80gb.sh).

### nvidia-smi shows 64 GB instead of 80 GB
**Cause:** Patch has `targetFbBytes = 0x1000000000` (64 GB hardcoded).  
**Fix:** Change to `0x1400000000` AND change LMR from `0x20b` to `0x28b`. Rebuild.

### "No devices were found" after 80 GB patch
**Cause:** GSP booter error 0x29 — LMR still at 0x20B (64 GB range) while fb_length claims 80 GB.  
**Fix:** Both constants must change together. Restore 64 GB modules, reboot, fix LMR in patch, rebuild.

### Stock module loads instead of patched
**Symptom:** `/sys/module/nvidia/srcversion` = F9594124BDD9B20293DA033 (stock).  
**Cause:** DKMS stock modules compete in depmod resolution.  
**Fix:** Move stock modules aside: `mv /lib/modules/$(uname -r)/updates/dkms/nvidia*.ko.zst /tmp/`. Run `depmod -a`. Reboot.

### Build fails: "cannot resolve nvidia.ko"
**Cause:** depmod database stale after module changes.  
**Fix:** `sudo depmod -a $(uname -r)` then retry.

### Build fails: "nvidia-smi reports No devices"
**Cause:** GPU down from failed attempt; build preflight requires working GPU.  
**Fix:** Bypass preflight: comment out `require_installed_stack` in build.sh (add `:` no-op in loop body). Or restore working modules first.

### MIG toggle resets memory to 8192 MiB
**Cause:** In-driver FLR reverts volatile geometry registers.  
**Fix:** Reboot after MIG toggle. Patched driver reapplies geometry at boot.

### PCIe shows Gen1/Gen3 in VM
**Cause:** Proxmox q35 virtual PCIe bridge caps training speed.  
**Note:** `Device Max: 4` confirms card is Gen4-capable. On bare metal it trains Gen4. Not a card issue.

## Diagnostic Commands

```bash
# Which module is loaded?
cat /sys/module/nvidia/srcversion
# E22BC541D494ABF7CA13B18 = patched (64GB build)
# F9594124BDD9B20293DA033 = stock

# Memory geometry registers
sudo python3 tools/read_geometry.py --bdf 0000:01:00.0

# GSP boot status
sudo python3 -c "
import os,mmap,struct
fd=os.open('/sys/bus/pci/devices/0000:01:00.0/resource0',os.O_RDWR|os.O_SYNC)
mm=mmap.mmap(fd,16<<20,mmap.MAP_SHARED,mmap.PROT_READ|mmap.PROT_WRITE)
print('GFW_BOOT =',hex(struct.unpack_from('<I',mm,0x118234)[0]))
mm.close();os.close(fd)"
# 0x3FF = all boot steps complete

# dmesg for driver errors
sudo dmesg | grep -iE 'cmpunlock|NVRM.*fail|Booter|0x29|0x31'
```
