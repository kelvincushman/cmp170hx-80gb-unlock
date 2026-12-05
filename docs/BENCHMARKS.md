# Inference Benchmark Results

**Hardware:** CMP 170HX → A100-80G unlock (GA100, 122 SMs, 80 GB HBM2e)  
**Driver:** nvidia-open 610.43.03 patched (cmpunlocker-610-memory, 80 GB LMR=0x28B)  
**Platform:** Proxmox VE 8 passthrough, Ubuntu 24.04, kernel 6.8.0-151-generic  
**Engine:** llama.cpp b13019 (CUDA sm_80, built from source)  
**Date:** 2026-12-05

---

## Test 1: Inkling-2-Mini-Uncensored Q4_K (16 GB)

| Metric | Value |
|--------|-------|
| Model size | 16 GB (Q4_K) |
| VRAM used | 17,009 MiB / 81,920 MiB |
| GPU offload | 99 layers (full) |
| Context | 8192 |
| Prompt eval | **37.7 tok/s** (28 tokens, 742 ms) |
| Decode | **67.2 tok/s** (150 tokens, 2217 ms) |
| Total | 178 tokens in 2.96 s |

Sample output (reasoning model):
> "Voltage glitching is a brief, unintended disturbance in a..."

Command:
```bash
llama-server -m Inkling-2-Mini-Uncensored-AD-Q4_K.gguf -ngl 99 -c 8192 --port 8080
```

---

## Test 2: Nemotron-3.5-Bolt-74B-A9B Q4_K_M (46 GB MoE)

| Metric | Value |
|--------|-------|
| Model size | 46 GB (Q4_K_M, MoE 74B total / 9B active) |
| VRAM used | 47,085 MiB / 81,920 MiB |
| GPU offload | 99 layers (full) |
| Context | 4096 |
| Prompt eval | **17.8 tok/s** (26 tokens, 1459 ms) |
| Decode | **76.6 tok/s** (100 tokens, 1293 ms) |
| Total | 126 tokens in 2.75 s |
| Temperature | 46°C |

Sample output (reasoning → haiku):
> *Silicon lock breaks free / Cores awaken in the dark / Parallel light flows*

Command:
```bash
llama-server -m NVIDIA-Nemotron-3.5-Bolt-74B-A9B-Q4_K_M-static.gguf -ngl 99 -c 4096 --port 8080
```

**A 74B-parameter MoE model at 76 tok/s on hardware sold as an 8 GB mining card.**

---

## Test 3: Qwen4-35B-A3B-OBLITERATED Q4_K_M (35.5 GB MoE)

*Pending — download in progress (35.5 GB)...*

---

## GPU Verification During Inference

```
nvidia-smi:
  Memory: 17009 MiB / 81920 MiB (Inkling test)
  SMs: 122 (CUDA cuDeviceGetAttribute)
  Arch: 8.0 (Ampere GA100)
  SM Clock: 1695 MHz
  HBM Clock: 1728 MHz
  PCIe: Device Max Gen4, x16
  CUDA: 13.3
```

## Notes

- vLLM 0.34.0 does NOT support Qwen4's hybrid linear attention on Ampere (sm_80).
  Day-0 support is Blackwell/Hopper only. Use llama.cpp for Qwen4 on GA100.
- FP8 Marlin kernels in vLLM also failed on sm_80 for this model.
- llama.cpp GGUF path works perfectly — full GPU offload, no issues.
- The 80 GB unlock allows 46 GB+ MoE models fully resident in VRAM (impossible on stock 8 GB card).
