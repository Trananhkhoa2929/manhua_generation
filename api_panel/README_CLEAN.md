# API Panel Pipeline

`api_panel` là tầng sau `api_beat`.

Input:
- `*_step3_beats.yaml` từ `api_beat`

Output:
- `*_step4_panels.yaml`
- `*_step4_panels_raw.txt` nếu dùng Web UI

## Files

```text
api_panel/
├── CALL_1_PANEL_GENERATION.md
├── CALL_1_SCHEMA.yaml
├── BEAT_TO_PANEL_RULES.md
├── run_panel_generation.py
├── run_chapter_panels.py
├── repair_webui_panel_output.py
└── README_CLEAN.md
```

## Run

From repo root:

```powershell
python api_panel\run_chapter_panels.py --input output\co_chan_nhan\chuong_1\ch_1_step3_beats.yaml --provider webui-gemini
```

From `D:\Create_Image\api_panel`:

```powershell
python .\run_chapter_panels.py --input ..\output\co_chan_nhan\chuong_1\ch_1_step3_beats.yaml --provider webui-gemini
```

## Repair Raw Web UI Output

```powershell
python api_panel\repair_webui_panel_output.py output\co_chan_nhan\chuong_1\ch_1_step4_panels_raw.txt
```

## Concept

```text
Segment -> Beat -> Panel -> Image Generation Prompt
```

- Beat: nhịp hành động/cảm xúc/thoại.
- Panel: khung tranh vật lý, camera, layout, text overlay, prompt image generation.
- Output panel phải tự đủ nghĩa để image generator không cần đọc beat gốc.
