#!/bin/bash
# build_80gb.sh — Fetch NVIDIA 610.43.03 source, apply 80GB patch, build modules.
# Requires: kernel headers, gcc, make, patch, tar, sha256sum
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(dirname "$SCRIPT_DIR")"
PATCH="$REPO_DIR/patches/0001-cmp170hx-61043-80gb.patch"
WORK="$REPO_DIR/.build"
KVER="$(uname -r)"
JOBS="${JOBS:-$(nproc)}"

NVIDIA_TAG="610.43.03"
NVIDIA_URL="https://download.nvidia.com/XFree86/NVIDIA-kernel-module-source/NVIDIA-kernel-module-source-${NVIDIA_TAG}.tar.xz"
NVIDIA_SHA256="7e118923c7a23edc36114d63273a46e3e04e9af98695a42203e7ac2dfe9fc1dc"

echo "=== CMP 170HX 80GB Driver Build ==="
echo "Kernel: $KVER | Jobs: $JOBS"

# Check prerequisites
[[ -d "/lib/modules/$KVER/build" ]] || { echo "ERROR: kernel headers missing for $KVER"; exit 1; }
command -v gcc >/dev/null || { echo "ERROR: gcc not found"; exit 1; }
command -v patch >/dev/null || { echo "ERROR: patch not found"; exit 1; }
[[ -f "$PATCH" ]] || { echo "ERROR: patch not found at $PATCH"; exit 1; }

mkdir -p "$WORK"
cd "$WORK"

# Fetch source if not present
TARBALL="NVIDIA-kernel-module-source-${NVIDIA_TAG}.tar.xz"
if [[ ! -f "$TARBALL" ]]; then
    echo ">>> Downloading NVIDIA source ($NVIDIA_TAG)..."
    curl -fSL -o "$TARBALL" "$NVIDIA_URL"
fi
echo ">>> Verifying source hash..."
echo "$NVIDIA_SHA256  $TARBALL" | sha256sum -c - || { echo "ERROR: hash mismatch"; exit 1; }

# Extract
SRCDIR="NVIDIA-kernel-module-source-${NVIDIA_TAG}"
if [[ ! -d "$SRCDIR" ]]; then
    echo ">>> Extracting..."
    tar xf "$TARBALL"
fi

# Apply patch
cd "$SRCDIR"
if ! grep -q "0x0000001400000000" src/nvidia/src/kernel/gpu/mem_mgr/mem_mgr.c 2>/dev/null; then
    echo ">>> Applying 80GB patch..."
    patch -p1 < "$PATCH"
else
    echo ">>> Patch already applied."
fi

# Build
echo ">>> Building kernel modules ($JOBS jobs)..."
cd kernel-open
make -j"$JOBS" modules KERNEL_UNAME="$KVER" 2>&1 | tail -5

echo ""
echo "=== BUILD COMPLETE ==="
echo "Modules: $WORK/$SRCDIR/kernel-open/*.ko"
echo ""
echo "Next: sudo $SCRIPT_DIR/install_modules.sh"
