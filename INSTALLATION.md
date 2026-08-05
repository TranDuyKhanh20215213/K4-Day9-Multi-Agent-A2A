# Hướng dẫn cài đặt - Multi-Agent EC_POLICY_V2 (Plan A)

## 📋 Tóm tắt nhanh

**Project đang chạy:** PLAN A — Hybrid: LLM Agent Shell + Deterministic Tool Core

**Stack:**
- Python 3.11+
- Ollama (chạy local, không phải pip package)
- Model: `qwen2.5:7b-instruct`

**Dependencies Python (tối thiểu):**
```
requests>=2.31.0
pydantic>=2.6.0
pandas (để đọc CSV - chưa ở requirements.txt nhưng cần thiết)
```

---

## ✅ Bước 1: Kiểm tra Python

```bash
python3 --version
```

**Yêu cầu:** Python 3.11 trở lên

```bash
# Nếu chưa có Python 3.11, cài đặt
# Trên Ubuntu/Debian
sudo apt-get update
sudo apt-get install python3.11 python3.11-venv

# Trên macOS (với Homebrew)
brew install python@3.11

# Trên Windows
# Download từ https://www.python.org/downloads/
```

---

## ✅ Bước 2: Tạo Virtual Environment

```bash
cd /path/to/K4-Day9-Multi-Agent-A2A

# Tạo venv
python3.11 -m venv venv

# Kích hoạt venv
# Trên Linux/macOS
source venv/bin/activate

# Trên Windows
venv\Scripts\activate
```

**Xác nhận:** Prompt phải có `(venv)` ở đầu

---

## ✅ Bước 3: Cài đặt Python Dependencies

### Phương án A: Từ requirements.txt (tối thiểu)

```bash
pip install -r requirements.txt
```

**Cảnh báo:** File hiện tại chỉ có `requests` và `pydantic`, còn thiếu `pandas`.

### Phương án B: Cài đầy đủ (KHUYẾN NGHỊ)

```bash
# Cài requirements.txt
pip install -r requirements.txt

# Thêm pandas (để đọc CSV)
pip install pandas>=2.0.0
```

### Phương án C: Cài toàn bộ (nếu có requirements-full.txt)

```bash
pip install -r requirements.txt
pip install pandas>=2.0.0
```

---

## ✅ Bước 4: Cài đặt Ollama

Ollama là **local LLM runtime**, không phải Python package. Phải cài riêng.

### Trên Linux (Ubuntu/Debian)

```bash
# Download installer
curl -fsSL https://ollama.ai/install.sh | sh

# Hoặc cài từ repo
sudo apt-get install ollama

# Khởi động service
sudo systemctl enable ollama
sudo systemctl start ollama

# Kiểm tra
ollama --version
```

### Trên macOS

```bash
# Tải từ https://ollama.ai/download
# Hoặc dùng Homebrew
brew install ollama

# Khởi động
ollama serve
# (chạy ở background, để lại terminal mở)
```

### Trên Windows

```bash
# Tải installer từ https://ollama.ai/download/windows
# Chạy installer .exe
# Ollama sẽ tự khởi động ở background

# Kiểm tra trong PowerShell
ollama --version
```

---

## ✅ Bước 5: Pull model `qwen2.5:7b-instruct`

Sau khi Ollama chạy, pull model:

```bash
# Terminal riêng (Ollama phải chạy ở background)
ollama pull qwen2.5:7b-instruct
```

**Thời gian:** ~20 phút (tùy tốc độ mạng, model ~5GB)

**Kiểm tra đã pull:**
```bash
ollama list
```

**Expected output:**
```
NAME                      ID              SIZE      MODIFIED
qwen2.5:7b-instruct       abcd1234...     4.7GB     2 minutes ago
```

---

## ✅ Bước 6: Kiểm tra Ollama chạy được

```bash
# Cửa sổ terminal riêng, đảm bảo Ollama đang serve
ollama serve
# Output: Ollama is running on http://localhost:11434

# Terminal khác, test model
curl http://localhost:11434/api/generate -d '{
  "model": "qwen2.5:7b-instruct",
  "prompt": "Hello"
}'

# Nếu thấy output dạng JSON → OK
```

**Hoặc dùng Python:**
```python
import requests
response = requests.get("http://localhost:11434/api/tags")
print(response.json())
# Phải thấy qwen2.5:7b-instruct trong danh sách
```

---

## ✅ Bước 7: Cập nhật requirements.txt

Bạn nên bổ sung `pandas` vào `requirements.txt`:

```bash
# Chỉnh sửa requirements.txt
cat > requirements.txt << 'EOF'
# Python 3.11+
# Cài: pip install -r requirements.txt
# Model chạy local qua Ollama (không phải pip package):
#   ollama pull qwen2.5:7b-instruct
#   ollama serve

requests>=2.31.0
pydantic>=2.6.0
pandas>=2.0.0
EOF

# Cài lại để chắc chắn
pip install -r requirements.txt
```

---

## ✅ Bước 8: Kiểm tra cấu hình

```bash
# Chạy lệnh kiểm tra
python3 -c "
import sys
print(f'Python: {sys.version}')
import requests
import pydantic
import pandas
print(f'requests: OK')
print(f'pydantic: {pydantic.__version__}')
print(f'pandas: {pandas.__version__}')

# Kiểm tra Ollama
response = requests.get('http://localhost:11434/api/tags')
models = response.json().get('models', [])
print(f'Ollama models: {[m[\"name\"] for m in models]}')
"
```

**Expected output:**
```
Python: 3.11.x (Python 3.11.9 ...)
requests: OK
pydantic: 2.6.x
pandas: 2.x.x
Ollama models: ['qwen2.5:7b-instruct']
```

---

## ✅ Bước 9: Chạy test đơn giản

```bash
# Chạy 1 case để kiểm tra
python run.py --case EC_001

# Output expected:
# - Thấy messages từ các agent
# - File output/EC_001.json được tạo
# - logging/trace.jsonl được ghi
```

---

## 📊 Chi tiết các Dependencies

### `requests>=2.31.0`
**Dùng cho:** Gọi Ollama HTTP API  
**Trong code:** `src/llm/client.py`
```python
import requests
response = requests.post("http://localhost:11434/api/generate", json={...})
```

### `pydantic>=2.6.0`
**Dùng cho:** Validate schema JSON output  
**Trong code:** `src/schema.py`
```python
from pydantic import BaseModel, Field

class CaseAssessment(BaseModel):
    primary_issue: str
    secondary_issues: list[str]
    ...
```

### `pandas>=2.0.0` (CẦN THÊM)
**Dùng cho:** Đọc CSV files từ `data/`  
**Trong code:** `src/data_store.py`, `src/tools/*.py`
```python
import pandas as pd
orders_df = pd.read_csv("data/olist_orders_dataset.csv")
```

---

## 🔧 Cấu hình Ollama (Tùy chọn)

Nếu muốn điều chỉnh memory hoặc performance:

### Tệp cấu hình
- **Linux:** `~/.ollama/ollama.conf` (hoặc env var `OLLAMA_*`)
- **macOS:** `~/.ollama/ollama.conf`
- **Windows:** `%APPDATA%\ollama\.env` (hoặc env var)

### Cài đặt thường dùng
```bash
# Mở model lâu hơn (không unload)
export OLLAMA_KEEP_ALIVE=10m

# Giới hạn memory (tránh OOM)
export OLLAMA_NUM_GPU=0  # Dùng CPU thay vì GPU nếu GPU không đủ

# Host không phải localhost
export OLLAMA_HOST=0.0.0.0:11434
```

### Áp dụng (ví dụ Linux/macOS)
```bash
# Thêm vào ~/.bashrc hoặc ~/.zshrc
echo 'export OLLAMA_KEEP_ALIVE=10m' >> ~/.bashrc
source ~/.bashrc

# Hoặc trực tiếp khi chạy
OLLAMA_KEEP_ALIVE=10m ollama serve
```

---

## 🆘 Troubleshooting

### ❌ Lỗi: `ModuleNotFoundError: No module named 'pandas'`

```bash
# Cài pandas
pip install pandas>=2.0.0

# Hoặc update requirements.txt và cài lại
pip install -r requirements.txt
```

### ❌ Lỗi: `Connection refused http://localhost:11434`

```bash
# Kiểm tra Ollama có chạy không
ollama serve
# (để terminal này mở ở background)

# Terminal khác, test
curl http://localhost:11434/api/tags
```

### ❌ Lỗi: `Model 'qwen2.5:7b-instruct' not found`

```bash
# Pull model
ollama pull qwen2.5:7b-instruct

# Kiểm tra
ollama list
```

### ❌ Lỗi: `Python version < 3.11`

```bash
# Check version
python3 --version

# Cài Python 3.11 (xem Bước 1)
```

### ❌ Lỗi: Ollama chạy chậm (>5s mỗi call)

**Nguyên nhân:** GPU không được sử dụng, hoặc máy yếu  
**Cách khắc phục:**
```bash
# Nếu có GPU (NVIDIA)
export CUDA_VISIBLE_DEVICES=0

# Hoặc dùng CPU, nhưng tăng timeout
export LLM_TIMEOUT_S=300  # 5 phút

# Hoặc chạy model nhỏ hơn (kém chính xác)
ollama pull qwen2.5:3b-instruct
# Sau đó chỉnh config.py: MODEL_NAME = "qwen2.5:3b-instruct"
```

---

## 📁 Cấu trúc thư mục sau cài đặt

```
K4-Day9-Multi-Agent-A2A/
├── venv/                    # Virtual environment
├── data/                    # 9 CSV files (đã có)
├── input/                   # 50 input case JSON (chờ generate)
├── output/                  # Output JSON (sẽ tạo sau chạy)
├── output_baseline/         # Baseline deterministic (optional)
├── logging/
│   ├── trace.jsonl          # Sẽ tạo sau chạy
│   └── metadata.json        # Sẽ tạo sau chạy
├── src/
│   ├── agents/              # 7 agent files
│   ├── tools/               # Tool implementations
│   ├── llm/                 # Ollama client
│   ├── config.py
│   ├── data_store.py
│   ├── bus.py
│   └── schema.py
├── requirements.txt         # (cần update)
├── run.py                   # CLI entry point
└── README.md
```

---

## 🚀 Chạy lần đầu

```bash
# 1. Kích hoạt venv
source venv/bin/activate  # Linux/macOS
# hoặc
venv\Scripts\activate     # Windows

# 2. Đảm bảo Ollama chạy (terminal khác)
ollama serve

# 3. Test 1 case
python run.py --case EC_001

# 4. Nếu thành công, chạy tất cả 50 case
python run.py --all

# 5. Tạo baseline (để đo drift)
python run.py --all --baseline

# 6. So sánh drift
python run.py --compare
```

---

## 📝 Checklist cài đặt hoàn chỉnh

- [ ] Python 3.11+ cài đặt
- [ ] Virtual environment tạo + kích hoạt
- [ ] requirements.txt cập nhật (thêm pandas)
- [ ] `pip install -r requirements.txt` chạy xong
- [ ] Ollama cài đặt + chạy
- [ ] `qwen2.5:7b-instruct` pull xong
- [ ] Test `ollama list` thấy model
- [ ] Test Python `requests.get('http://localhost:11434/api/tags')` thành công
- [ ] Chạy `python run.py --case EC_001` thành công
- [ ] Kiểm tra `output/EC_001.json` và `logging/trace.jsonl` được tạo

---

## 🔗 Các liên kết hữu ích

- **Python download:** https://www.python.org/downloads/
- **Ollama download:** https://ollama.ai/download
- **Ollama docs:** https://github.com/ollama/ollama
- **Qwen model card:** https://huggingface.co/Qwen/Qwen2.5-7B-Instruct

