#!/bin/bash
# install_modules.sh — Install patched nvidia modules + depmod override + initramfs.
# Run as root. Does NOT unload running modules or reboot.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(dirname "$SCRIPT_DIR")"
KVER="$(uname -r)"
WORK="$REPO_DIR/.build/NVIDIA-kernel-module-source-610.43.03/kernel-open"
DST="/lib/modules/$KVER/updates/cmpunlocker-610-memory"
STOCK="/lib/modules/$KVER/updates/dkms"

[[ $EUID -eq 0 ]] || { echo "Run as root: sudo $0"; exit 1; }
[[ -f "$WORK/nvidia.ko" ]] || { echo "ERROR: built modules not found. Run build_80gb.sh first."; exit 1; }

echo "=== Installing 80GB patched modules for $KVER ==="

# Move stock DKMS modules aside (prevent depmod competition)
if ls "$STOCK"/nvidia*.ko.zst &>/dev/null; then
    echo ">>> Moving stock DKMS modules aside..."
    mkdir -p "$STOCK-disabled"
    mv "$STOCK"/nvidia*.ko.zst "$STOCK-disabled/" 2>/dev/null || true
fi

# Install patched modules
echo ">>> Installing to $DST..."
mkdir -p "$DST"
cp "$WORK/nvidia.ko" "$WORK/nvidia-modeset.ko" "$WORK/nvidia-uvm.ko" \
   "$WORK/nvidia-drm.ko" "$WORK/nvidia-peermem.ko" "$DST/"

# Depmod override
echo ">>> Setting depmod override..."
cat > /etc/depmod.d/zz-cmpunlocker-610-memory.conf <<EOF
override nvidia ^${KVER//./\\.}$ updates/cmpunlocker-610-memory
override nvidia-modeset ^${KVER//./\\.}$ updates/cmpunlocker-610-memory
override nvidia-uvm ^${KVER//./\\.}$ updates/cmpunlocker-610-memory
override nvidia-drm ^${KVER//./\\.}$ updates/cmpunlocker-610-memory
override nvidia-peermem ^${KVER//./\\.}$ updates/cmpunlocker-610-memory
EOF

depmod -a "$KVER"
echo ">>> Updating initramfs..."
update-initramfs -u -k "$KVER" 2>/dev/null || dracut -f 2>/dev/null || true

echo ""
echo "=== INSTALLED ==="
echo "Module resolves to: $(modinfo -n nvidia)"
echo ""
echo "NEXT: Cold start the machine."
echo "  VM:  qm stop <id> && qm start <id>  (from Proxmox host)"
echo "  Bare metal: shutdown → hold power 10s → boot"
echo ""
echo "VERIFY after boot:"
echo "  nvidia-smi --query-gpu=memory.total --format=csv,noheader"
echo "  # expect: 81920 MiB"
