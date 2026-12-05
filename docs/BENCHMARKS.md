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

---

## Test 3: Qwen4-35B-A3B-OBLITERATED Q4_K_M (35.5 GB MoE)

| Metric | Value |
|--------|-------|
| Model size | 35.5 GB (Q4_K_M, MoE 35B total / 3B active) |
| VRAM used | 21,975 MiB / 81,920 MiB |
| GPU offload | 99 layers (full) + per_layer_token_embd=CPU |
| Context | 32,768 |
| Prompt eval | **12.5 tok/s** (24 tokens, 1919 ms) |
| Decode | **54.8 tok/s** (20 tokens, 347 ms) |
| Architecture | qwen4exp (hybrid linear attention + MoE) |

Sample output:
> "Hi! 👋 How's it"

Command:
```bash
llama-server -m Qwen4-35B-A3B-OBLITERATED-Q4_K_M.gguf \
  --jinja -c 32768 -ngl 99 -ot "per_layer_token_embd=CPU" \
  --host 0.0.0.0 --port 8080 --alias qwen4-35b
```

**Note:** vLLM cannot run this model on Ampere (linear attention unsupported).
llama.cpp b13019 handles it perfectly with day-0 qwen4exp support.

---

## LAN Serving (Persistent)

All models served via systemd service `llama-server.service`:
- Endpoint: `http://192.168.55.241:8080/v1`
- API key: `sk-local-lan`
- Auto-restart on failure, enabled at boot
- Pi coding agent configured via `~/.pi/agent/models.json`
- OpenAI-compatible: works with any client (Open WebUI, LangChain, LiteLLM, etc.)

---

## Test 4: vLLM — Qwen3-Coder-30B-A3B FP8 (30 GB MoE)

| Metric | Value |
|--------|-------|
| Engine | **vLLM 0.34.0** (CUDA graphs + torch.compile + FlashInfer) |
| Model | Qwen3-Coder-30B-A3B FP8 (Qwen3MoeForCausalLM) |
| VRAM used | 57,601 MiB / 81,920 MiB |
| Context | 16,384 |
| Decode | **145.1 tok/s** (300 tokens in 2068 ms) |
| CUDA graphs | 51 piecewise + 51 full captured |
| torch.compile | 49.7s AOT compilation (cached) |

**vLLM is 2.6× faster than llama.cpp on the same hardware.**

Fix required: system nvcc was CUDA 12.0, FlashInfer JIT needs 12.8+.
Solution: set `CUDA_HOME` to torch's bundled CUDA 13.2 toolkit path.
Pre-compiled kernels via `vllm download-kernels` also works.

Command:
```bash
export CUDA_HOME=$(python3 -c "import torch.utils.cpp_extension; print(torch.utils.cpp_extension.CUDA_HOME)")
vllm serve /path/to/qwen3-coder-30b-a3b-fp8 \
  --trust-remote-code --gpu-memory-utilization 0.55 \
  --max-model-len 16384 --host 0.0.0.0 --port 8000 \
  --served-model-name qwen3-coder
```

---

## Speed Comparison Summary

| Engine | Model | Quant | Decode tok/s |
|--------|-------|-------|-------------|
| **vLLM 0.34** | **Qwen3-Coder-30B** | **FP8** | **145.1** |
| llama.cpp | Nemotron-74B | Q4_K_M | 76.6 |
| llama.cpp | Inkling-2-Mini | Q4_K | 67.2 |
| llama.cpp | Qwen4-35B | Q4_K_M | 54.8 |

vLLM wins for serving throughput (continuous batching, CUDA graphs, FP8 compute).
llama.cpp wins for compatibility (Qwen4 hybrid attention, GGUF ecosystem).

---

## Test 5: Strata — Qwen4-35B-A3B Balanced (.strata native)

| Metric | Value |
|--------|-------|
| Engine | **Strata 0.2.28** (strata-q4-lite 0.1.75.1, CUDA 12) |
| Model | Qwen4-35B-A3B Balanced.strata (22.6 GB) + PLE-Q8_0 (21.8 GB RAM) |
| VRAM used | 69,637 MiB / 81,920 MiB |
| Context | 32,768 (int8 KV) |
| Parallel slots | 4 |
| MTP | Active (spec=2, drafter 203 MiB + experts 254 MiB) |
| Decode (warm) | **43.5 tok/s** (400 tokens in 9191 ms) |
| Decode (cold) | 33.1 tok/s (first request warmup) |

Strata provides native Qwen4 sparse attention + MTP speculative decoding +
multi-user serving on Ampere. Slower per-request than llama.cpp on GA100
(engine optimized for RTX 3090 sm_86), but 4 concurrent slots for LAN serving.

Note: PLE table not memory-locked (RLIMIT_MEMLOCK) — up to 6% decode penalty.
Fix: `ulimit -l unlimited` or systemd `LimitMEMLOCK=infinity`.

Command:
```bash
strata launch --model Balanced --access lan --port 8080 \
  --api-key sk-local-lan --context 32768 --mtp auto --parallel 4 \
  --no-tui --yes --backend nvidia
```

---

## Final Speed Comparison (All Engines, Same Hardware)

| Engine | Model | Quant | Decode tok/s | Parallel | Best For |
|--------|-------|-------|-------------|----------|----------|
| **vLLM 0.34** | Qwen3-Coder-30B | FP8 | **145.1** | continuous | 🏆 Speed |
| llama.cpp | Nemotron-74B | Q4_K_M | 76.6 | 1 | Big model |
| llama.cpp | Inkling-2-Mini | Q4_K | 67.2 | 1 | Light |
| llama.cpp | Qwen4-35B | Q4_K_M | 54.8 | 1 | Uncensored |
| **Strata 0.2.28** | Qwen4-35B | Balanced | **43.5** | **4** | Multi-user LAN |
| vLLM (eager) | Gemma 4 E2B | W4A16 | 11.3 | 1 | Bug workaround |
