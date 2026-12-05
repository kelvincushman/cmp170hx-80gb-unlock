# Hard Safety Rules

**Fuse burning is physically irreversible. Violating these rules can permanently destroy your card.**

## Never Do

1. **Never burn `*_DEFECTIVE` blocks.** Factory-bad silicon cannot be revived. Clearing defective disable bits → GSP boot failure + fuse macro half-complete (§13 brick). No in-band recovery.
2. **Never burn rows 0/1.** Control fuses. All-ones bricks boot permanently.
3. **Never burn ROW_REMAP** (`0x823824 = 3`). Confirmed kill ×2 — bricked two cards.
4. **Never burn DEVID → A100 (0x20B5)** unless you have an A100 vBIOS ready to flash AND a CH341A recovery clip. POST failure = offline SPI flash only.
5. **Never write a bit5-set value in the FF region.** Bit5 = IFF terminator. Truncates the FF pool.
6. **Never drive PEX_RST high.** 1.8 V net; 3.3 V damages the buffer/GPU.
7. **Never use PCIe SBR** (secondary bus reset). Damaged a test card. Use PEX_RST.
8. **Never glitch while GFW_BOOT = 0x01.** Wedges the GSP boot sequencer.
9. **Never write PCI COMMAND/BAR0 with nvidia driver bound.** Corrupts GSP boots.
10. **Never power-cycle the host while it is booting.**

## Always Do

1. **Single-row trial first.** Burn row 297 only. Cold boot. Confirm STATUS_OPT changed. Then burn rest.
2. **Fail-stop.** Any VERIFY FAIL / ABORT / 0xBADF → STOP. No retry. Diagnose.
3. **Human GO before every irreversible burn phase.**
4. **On 0xBADF poison:** stop ALL BAR0 reads immediately (host-hang risk). Cold power-cycle (hold power 10 s). Nothing is burned by poison.
5. **Keep the card cool.** Glitch window is temperature-sensitive. Use a fan.
6. **One process at a time.** Only one tool may drive the card/serial.
7. **Leave NVVDD on stock path** after any PMBus takeover (revert or cold boot).
8. **vBIOS backup before starting.** CH341A + SOP8 clip. This is your only recovery if POST bricks.
9. **Validate placement.** Every burn row must be: blank, in FF region (222–487), ≤ dec_end, not bit5, strictly after its block's last factory record.
10. **Respect the defective floor.** `*_disable` target must be a superset of `*_defective`. Never below.

## Recovery

| Situation | Action |
|-----------|--------|
| 0xBADF poison | Stop reads. Cold power-cycle (10 s hold). Card recovers clean. |
| Card off-bus after reboot | True cold cycle (PSU off 30 s). Warm reboot doesn't drain rails. |
| Burn ABORT | Read the named failing check. Fix it. Re-arm. Partial burns resumable. |
| GSP error 0x29 | LMR/targetFbBytes mismatch. Restore 64 GB modules, reboot, fix patch. |
| POST failure after burn | CH341A → flash stock vBIOS. If DEVID changed, need A100 vBIOS. |
| Fuse macro half-complete | Full AC power removal. No stable in-band exit. May need lower-step vBIOS. |
