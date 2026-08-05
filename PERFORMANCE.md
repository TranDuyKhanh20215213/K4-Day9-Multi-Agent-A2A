# Phân tích Hiệu năng: Dự kiến thời gian chạy 50 files

## 📊 Tóm tắt nhanh

| Kịch bản | Thời gian | Chi tiết |
|----------|-----------|---------|
| **Tối ưu (GPU + 4 core)** | **45–60 phút** | Nếu máy mạnh, Ollama caching tốt |
| **Bình thường (CPU + 2 core)** | **2–3 giờ** | Máy tiêu chuẩn, Ollama chạy CPU |
| **Máy yếu (2 core, 4GB RAM)** | **3–5 giờ** | Máy test hiện tại, swap disk |
| **Không song parallel** | **5–8 giờ** | Chạy tuần tự 1 case/lần |

---

## 🔍 Chi tiết tính toán

### Cấu hình hiện tại (máy test)

```
CPU: 2 cores
RAM: 3.8 GB (available: 3.4 GB)
Disk: 3.9 GB free
Model: qwen2.5:7b-instruct (~5GB)
Config: TIER1_PARALLEL = True (fan-out 4 agent song song)
```

### Số lượng agent calls mỗi case

**Plan A - Hybrid:** 
```
1 Coordinator call (parse + orchestrate)        → không gọi LLM
4 Tier-1 agents (song parallel):
  - Customer Agent                              → 1 LLM call
  - Order Agent                                 → 1 LLM call
  - Payment Agent                               → 1 LLM call
  - Delivery Agent                              → 1 LLM call
1 Policy Agent                                  → 1 LLM call
1 Verifier Agent                                → 0–2 LLM call (tùy repair loop)
─────────────────────────────────────────────────────
TỔNG: 5–7 LLM calls/case (tối đa 2 vòng repair)
```

### Thời gian mỗi LLM call

**Các yếu tố ảnh hưởng:**
1. **Model loading** (lần đầu): ~10s
2. **Inference time**: ~1–3s (phụ thuộc CPU/GPU)
3. **Network latency** (HTTP): ~0.1–0.5s
4. **JSON parse/validate**: ~0.05–0.1s

**Ước tính thời gian/call:**
```
Lần đầu (load model):    ~10–15s
Lần 2–N (cached):        ~2–4s (CPU) hoặc ~1–2s (GPU)
```

**Theo cấu hình hiện tại (2-core CPU, no GPU):**
```
Ước tính bình thường: 3–4s per call
Worst case (OOM, swap): 5–10s per call
```

### Thời gian mỗi case

**Sơ đồ:**
```
1. Load data (CSV index, done once)                    ~0.05s
2. Coordinator parse + plan                            ~0.5s
3. Tier-1 (4 agent song parallel):
   - Customer Agent                                    ~3.5s
   - Order Agent                                       ~3.5s  } chạy song song
   - Payment Agent                                     ~3.5s  } nên max(~3.5s)
   - Delivery Agent                                    ~3.5s
   = max(3.5s) = ~3.5s (do song parallel)
4. Policy Agent (sequential)                           ~3.5s
5. Verifier Agent (tầng 1)                            ~2.5s
6. Repair loop (nếu cần, tối đa 2 vòng)               ~0–7s (50% case không cần)
─────────────────────────────────────────────────────────
TỔNG/case = 0.05 + 0.5 + 3.5 + 3.5 + 2.5 + (0–7) 
         = ~10–17s (trung bình ~13s)
```

**Nhưng thực tế:** 
- **Case không có item (6 case):** nhanh hơn ~20% (bỏ qua item processing)
- **Case multi-seller (14 case):** chậm hơn ~10% (xử lý nhiều seller)
- **Repair loop:** ~40% case không cần repair (JSON valid ngay lần 1)

**Thời gian trung bình/case (thực tế):** ~12–15s

---

## ⏱️ **Dự kiến thời gian 50 cases**

### Sơ đồ timeline

**Nếu chạy TUẦN TỰ (1 case/lần):**
```
50 case × 15s/case = 750s = 12.5 phút (LLM inference)
+ 50 × 1s (I/O, parse) = 50s
+ 50 × 2s (CSV lookup) = 100s
─────────────────────────────
TỔNG ≈ 13–15 phút (chỉ LLM time, không cài model)
```

**Nhưng có overheads:**
- Model load (lần 1): +10–15s (1 lần duy nhất)
- Trace write (50 case): +5–10s
- Schema validation: +2–5s
- File I/O: +3–5s

**Thực tế với overheads: 13–15 phút + 30–50s = ~14–16 phút**

---

## 🎯 **Các kịch bản khác nhau**

### ✅ Kịch bản 1: Máy tối ưu (GPU + 4-8 cores)

**Cấu hình:**
```
CPU: 8 cores (hoặc 4 cores + hyperthreading)
RAM: 16GB+
GPU: NVIDIA CUDA (hoặc Apple Metal)
Ollama: GPU acceleration enabled
```

**Thời gian/LLM call:** 1–2s (GPU inference nhanh)  
**Thời gian/case:** 6–10s  
**50 cases:** 
```
50 × 8s = 400s ≈ 6–7 phút (LLM)
+ overhead 1–2 phút
───────────────
TỔNG: 8–10 phút
```

**Nếu chạy song parallel (4–8 cases cùng lúc):**
```
50 / 4 = 12.5 lượt × 8s = 100s ≈ 2 phút (LLM)
+ sequential overhead (coordinator, verifier)
───────────────
TỔNG: 5–8 phút
```

---

### ⚠️ Kịch bản 2: Máy bình thường (2–4 cores, CPU only)

**Cấu hình:**
```
CPU: 2–4 cores
RAM: 8–16GB
No GPU
Ollama: CPU mode
```

**Thời gian/LLM call:** 3–4s  
**Thời gian/case:** 12–18s  
**50 cases:**
```
50 × 15s = 750s = 12.5 phút (LLM)
+ 1 phút overhead
+ 20–30% penalty (lỗi rate, retry)
───────────────
TỔNG: 15–20 phút
```

**Nếu chạy tuần tự (không song parallel):**
```
Thời gian sẽ tăng gấp ~3-4x vì không có parallelism lợi thế
TỔNG: 45–60 phút
```

---

### 😰 Kịch bản 3: Máy yếu (2 cores, 4GB RAM, như hiện tại)

**Cấu hình (hiện tại):**
```
CPU: 2 cores
RAM: 3.8 GB (used: 0.4GB cho hệ)
Disk: 3.9 GB free (không đủ cho swap nếu cần)
Ollama: CPU mode, có thể OOM
```

**Thời gian/LLM call:** 5–10s (slow CPU + potential swap)  
**Thời gian/case:** 20–40s  
**50 cases:**
```
50 × 30s = 1500s = 25 phút (LLM)
+ 3–5 phút overhead
+ 30% penalty (potential OOM, slow swap)
───────────────
TỔNG: 35–45 phút
```

**⚠️ CẢNH BÁO:** Nếu Ollama cần swap disk, chậm gấp 5–10x:
```
Worst case: 50 × 60s = 3000s = 50 phút
TỔNG: 1–2 giờ
```

---

### 🚀 Kịch bản 4: Chạy baseline deterministic (không LLM)

Nếu chỉ chạy phiên bản **không LLM** (--no-llm):
```
Mỗi case chỉ chạy deterministic tools:
  - CSV lookups: 0.5–1s
  - Pandas operations: 1–2s
  - JSON generation: 0.1–0.5s
─────────────────
Time/case: ~2–4s
50 cases: 100–200s = 1.5–3.5 phút
```

**Mục đích:** Kiểm tra nhanh xem logic đúng không, trước khi bật LLM.

---

## 📈 **Công thức tính nhanh**

Để ước tính thời gian của máy của bạn:

```
Total Time = (50 cases × time_per_case) + overhead

Trong đó:
  time_per_case = (n_llm_calls × llm_latency) + tool_latency
  n_llm_calls ≈ 6 (trung bình, có repair loop)
  llm_latency = ? (phụ thuộc máy)
  tool_latency ≈ 1–2s (CSV lookup, pandas)
  overhead ≈ 30–60s (model load, I/O, traces)
```

**Ví dụ:** Máy có LLM latency ~3s
```
Total = (50 × (6 × 3 + 2)) + 60
      = (50 × 20) + 60
      = 1000 + 60
      = 1060s
      ≈ 17–18 phút
```

---

## ⚡ **Cách tối ưu hóa**

### 1. **Dùng Ollama caching** (TỰ ĐỘNG)

```bash
# Ollama tự cache model sau lần đầu
# Lần 1: ~10–15s (load từ disk)
# Lần 2–50: ~2–4s (từ memory cache)

# Thiết lập keep-alive (model ở trong RAM lâu hơn)
export OLLAMA_KEEP_ALIVE=10m
ollama serve
```

**Tiết kiệm:** ~8–12s × 49 case = 6–10 phút 🎉

### 2. **Chạy song parallel (nếu CPU đủ)**

Code đã có `TIER1_PARALLEL = True`:
```python
# 4 agent tier-1 chạy song parallel = max(time) thay vì sum(time)
# Tiết kiệm: ~10s/case × 50 case = 8–10 phút
```

**Nhưng:** Song parallel có memory overhead. Nếu RAM <4GB, tắt:
```python
# Trong config.py
TIER1_PARALLEL = False
```

### 3. **Giảm timeout cho LLM** (CẨN THẬN!)

```python
# config.py
LLM_TIMEOUT_S = 60  # Thay vì 180 (3 phút)
```

**Lợi:** Các call chậm bị timeout sớm, fallback deterministic  
**Hại:** Một số case có item phức tạp cần >60s

### 4. **Chạy trong nền + monitor**

```bash
# Terminal 1: Ollama
export OLLAMA_KEEP_ALIVE=10m
ollama serve

# Terminal 2: Chạy và monitor
python run.py --all 2>&1 | tee run.log &
tail -f run.log  # Monitor từ terminal 3
```

### 5. **Chạy baseline trước (nếu lo LLM chậm)**

```bash
# Kiểm tra logic đúng không (2–3 phút)
python run.py --all --no-llm
ls -la output/  # 50 file JSON tạo được = OK

# Sau đó bật LLM layer
python run.py --all
```

---

## 🎯 **Khuyến nghị cho máy hiện tại**

**Máy test (2 core, 3.8GB RAM):**

### ✅ Kế hoạch an toàn

```bash
# 1. Chuẩn bị (~5 phút)
ollama serve &           # Terminal 1, background
sleep 10

# 2. Test 1 case (~20 phút)
time python run.py --case EC_001
# Ước tính: 15–30s (tùy model load)
# Nếu >60s: máy không đủ tốc độ

# 3. Chạy baseline (deterministic, ~2–3 phút)
time python run.py --all --no-llm
# Nếu OK → logic đúng

# 4. Chạy thực tế (~30–50 phút dự kiến)
time python run.py --all
# Ghi log: python run.py --all 2>&1 | tee run.log

# 5. Monitor
tail -f run.log  # Từ terminal khác
watch 'ls -l output/ | wc -l'  # Đếm file
```

### ⚠️ Nếu chậm quá (>2 giờ)

```bash
# Option A: Tắt song parallel
# Trong config.py
TIER1_PARALLEL = False
python run.py --all

# Option B: Giảm timeout
# Trong config.py
LLM_TIMEOUT_S = 60
python run.py --all

# Option C: Dùng model nhỏ
ollama pull qwen2.5:3b-instruct  # 3B thay vì 7B
# Trong config.py
MODEL_NAME = "qwen2.5:3b-instruct"
python run.py --all
```

---

## 📝 **Checklist chạy 50 files**

- [ ] Ollama chạy: `ollama serve` (Terminal 1)
- [ ] Model đã pull: `ollama list` (có qwen2.5:7b-instruct)
- [ ] Venv activated: `source venv/bin/activate`
- [ ] Test 1 case: `python run.py --case EC_001` (<60s)
- [ ] Kiểm tra output: `ls -la output/EC_001.json` (phải có)
- [ ] Chạy baseline: `python run.py --all --no-llm` (2–3 phút)
- [ ] Chạy chính thức: `time python run.py --all 2>&1 | tee run.log`
- [ ] Chờ hoàn thành (dự kiến 30–50 phút, xem kịch bản)
- [ ] Kiểm tra output: `ls -la output/ | wc -l` (phải có 50 files)
- [ ] Kiểm tra trace: `wc -l logging/trace.jsonl` (phải có ~700+ dòng)

---

## 🔗 **Liên kết thêm**

- **Ollama performance tuning:** https://github.com/ollama/ollama/blob/main/docs/faq.md
- **Qwen2.5 vs Qwen2.5:3b:** Qwen2.5:3b chỉ ~30% chính xác dưới, nhưng nhanh gấp 2x
- **Monitor tài nguyên:** `watch -n 1 'free -h; ps aux | grep ollama'`

**Kết luận:** Dự kiến **30–50 phút** cho 50 files trên máy hiện tại, nhưng có thể lên **1–2 giờ** nếu có vấn đề về RAM/disk swap.

