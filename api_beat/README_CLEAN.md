# API Beat Pipeline

`api_beat` là tầng sau `api_segment`.

Input:
- `*_step2_enriched.json` từ `api_segment`

Output:
- `*_step3_beats.yaml`
- `*_step3_beats_raw.txt` nếu dùng Web UI

## Files

```text
api_beat/
├── CALL_1_BEAT_GENERATION.md
├── CALL_1_SCHEMA.yaml
├── run_beat_generation.py
├── run_chapter_beats.py
├── repair_webui_beat_output.py
├── README_CLEAN.md
├── ARCHITECTURE.md
└── DESIGN_DECISIONS.md
```

## Run

From `D:\Create_Image\api_beat`:

```powershell
python run_chapter_beats.py --input ..\output\co_chan_nhan\chuong_1\ch_1_step2_enriched.json --provider webui-gemini
```

From repo root:

```powershell
python api_beat\run_chapter_beats.py --input output\co_chan_nhan\chuong_1\ch_1_step2_enriched.json --provider webui-gemini
```

## Repair Raw Web UI Output

```powershell
python api_beat\repair_webui_beat_output.py output\co_chan_nhan\chuong_1\ch_1_step3_beats_raw.txt
```

## Concept

```text
Segment -> Beat -> Panel
```

- Segment: đơn vị nội dung logic có tone/location/focus.
- Beat: nhịp hành động, cảm xúc, thoại, reaction, visual metaphor.
- Panel: khung tranh vật lý.

Beat schema có:
- `source.verbatim_text_vi` để trace text thật sự dùng.
- `source.is_added` để đánh dấu beat sáng tác thêm.
- `characters.visible_emotion` và `characters.hidden_emotion`.
- `visual.shot_mapping` thay vì camera list rời.
- `visual.sfx` dạng object.
- `adaptation.panel_layout_hint`.
