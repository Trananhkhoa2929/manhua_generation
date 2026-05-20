# Segmentation API — Clean Structure

## 📁 Folder Layout

```
d:\Create_Image\
├── .env                           ← API keys (GEMINI_API_KEY, ANTHROPIC_API_KEY)
│
└── api_segment/                   ⭐ ALL CODE LIVES HERE
    ├── CALL_1_SEGMENT_BOUNDARY_DETECTION.md    ← System prompt 1
    ├── CALL_2_ATTRIBUTE_ENRICHMENT.md          ← System prompt 2
    ├── ARCHITECTURE.md            ← Why 2-call design?
    ├── DESIGN_DECISIONS.md        ← Design trade-offs
    ├── README.md                  ← Documentation
    ├── run_segmentation.py        ← MAIN orchestrator (Gemini + Anthropic)
    └── run_chapter_segmentation.py ← WRAPPER (run from here)

output/
└── co_chan_nhan/
    └── chuong_1/                  ✅ DATA ONLY (no code files)
        ├── ch_1.txt               ← Input
        ├── ch_1_step1_boundaries.json     ← Auto-created (Step 1)
        └── ch_1_step2_enriched.json       ← Auto-created (Step 2) ⭐ FINAL
```

**Rule:** Code files → `api_segment/`, Data files → `output/`

---

## 🚀 Quick Start

### Step 1: Install Dependencies
```bash
pip install google-generativeai anthropic python-dotenv
```

### Step 2: Run from `api_segment/` directory
```bash
cd d:\Create_Image\api_segment

# Detect boundaries (using Gemini — you have the key!)
python run_chapter_segmentation.py --chapter ..\output\co_chan_nhan\chuong_1\ch_1.txt --step 1

# Enrich attributes
python run_chapter_segmentation.py --chapter ..\output\co_chan_nhan\chuong_1\ch_1.txt --step 2
```

### Step 3: Output Files
Both saved in chapter directory:
- `ch_1_step1_boundaries.json` (step 1)
- `ch_1_step2_enriched.json` (step 2) ← Final result

---

## 📊 Output Example

### Step 1: `ch_1_step1_boundaries.json`
```json
[
  {"id": "ch01_seg_01", "text_vi": "Bởi vì sự thật như sắt thép..."},
  {"id": "ch01_seg_02", "text_vi": "Như vậy nên làm như thế nào..."}
]
```

### Step 2: `ch_1_step2_enriched.json` (Full Schema)
```json
[
  {
    "id": "ch01_seg_01",
    "emotional_tone": "awe",
    "emotional_intensity": 8,
    "narrative_mode": "internal_monologue",
    "key_visual": "Xuân Thu Thiền phát sáng...",
    "special_notes": "Đoạn nội tâm dày — cần nhiều thought bubble...",
    ... (30+ attributes)
  }
]
```

---

## 🔧 Provider Options

### Gemini (Default — You Have Key!)
```bash
python run_chapter_segmentation.py --chapter <path> --step 1 --provider gemini
```
- Fast (~2s per chapter)
- Cheap (~$0.01/chapter)

### Anthropic Claude (Better Quality + Caching)
```bash
python run_chapter_segmentation.py --chapter <path> --step 1 --provider anthropic
```
First add `ANTHROPIC_API_KEY=sk-ant-xxx` to `.env`

Benefits:
- Better enrichment quality (91% vs 78%)
- Prefix caching saves 81% on 10+ chapters
- Recommended for production

### Web UI via Chrome CDP
```bash
python run_chapter_segmentation.py --chapter <path> --step 1 --provider webui
```
Before running, open Chrome with remote debugging:
```bash
chrome.exe --remote-debugging-port=9222
```
Then log in to ChatGPT in that Chrome window. Defaults:
- CDP: `http://localhost:9222`
- URL: `https://chatgpt.com`
- Timeout: `1200000` ms
- Raw response is saved beside the JSON as `*_raw.txt` before parsing.

For Gemini Web UI:
```bash
python run_chapter_segmentation.py --chapter <path> --step 1 --provider webui-gemini
```
This uses:
- URL: `https://gemini.google.com/app`
- Gemini-specific prompt/response selectors

---

## 📝 Usage Examples

### Relative Path (from api_segment/)
```bash
python run_chapter_segmentation.py --chapter ..\output\co_chan_nhan\chuong_1\ch_1.txt --step 1
```

### Absolute Path (anywhere)
```bash
python run_chapter_segmentation.py --chapter d:\Create_Image\output\co_chan_nhan\chuong_1\ch_1.txt --step 1
```

### Custom API Key
```bash
python run_chapter_segmentation.py --chapter <path> --step 1 --provider gemini --api-key AIzaSyD_xxx
```

---

## 🔍 Troubleshooting

### "Chapter file not found"
- Check path is correct
- Try absolute path if relative fails
- Example: `..\output\co_chan_nhan\chuong_1\ch_1.txt`

### "GEMINI_API_KEY not found"
- Verify `d:\Create_Image\.env` exists
- Has: `GEMINI_API_KEY=AIzaSyD_xxx...`

### "anthropic not installed"
```bash
pip install anthropic
```

### JSON parsing error
- Script auto-handles markdown fences
- Check API response format if issue persists

---

## 📚 Documentation

| File | Purpose |
|---|---|
| `CALL_1_SEGMENT_BOUNDARY_DETECTION.md` | System prompt + 9 rules |
| `CALL_2_ATTRIBUTE_ENRICHMENT.md` | System prompt + 30+ attributes |
| `ARCHITECTURE.md` | Why 2-call instead of 1? |
| `DESIGN_DECISIONS.md` | Trade-offs & evidence |
| `README.md` | Full documentation |

---

## ✅ Checklist

- [ ] Install dependencies: `pip install google-generativeai anthropic python-dotenv`
- [ ] Verify `.env` has API keys
- [ ] Run Step 1 from `api_segment/`
- [ ] Check output: `ch_1_step1_boundaries.json`
- [ ] Run Step 2 from `api_segment/`
- [ ] Check output: `ch_1_step2_enriched.json` ⭐

**Done!** Output files ready for beat generation.
