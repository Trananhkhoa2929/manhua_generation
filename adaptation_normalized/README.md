# Normalized Adaptation Dataset

Nguồn chính: `Gemini_analysis`

Nguồn đối chiếu phụ: `chatGPT_analysis`

Các file đã chuẩn hóa:

- `01_source_text.yaml`
- `02_story_beats.yaml`
- `03_panel_mapping.yaml`
- `04_dialogue_mapping.yaml`
- `05_adaptation_rules.yaml`
- `normalization_report.json`

Quy ước quan trọng:

- `panel_id` là ID canonical mới, đánh tuần tự từ `m001_p001`.
- `original_panel_id` giữ ID gốc từ Gemini để truy ngược.
- `origin.cluster` cho biết dữ liệu đến từ `gemini_cụm_X.yaml`.
- `manhua_image` chỉ dùng khi có liên kết ảnh trực tiếp đủ chắc.
- `manhua_image_candidate_by_page` là gợi ý từ `page_number`, chưa xem là liên kết đã xác nhận.
- `image_manifest` trong `03_panel_mapping.yaml` liệt kê toàn bộ ảnh có trong dataset.

Kết quả hiện tại:

- Source segments: 44
- Story beats: 36
- Panels: 60
- Dialogue mappings: 49
- Adaptation rules: 28
- Images: 42
- YAML parse warnings: 0
- Duplicate canonical panel IDs: 0
