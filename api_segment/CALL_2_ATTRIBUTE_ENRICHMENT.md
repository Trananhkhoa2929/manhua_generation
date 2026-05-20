# CALL 2 — ATTRIBUTE ENRICHMENT

## Mục đích
Nhận array của segments (từ Call 1) và đánh thêm toàn bộ schema attribute YAML theo format đầy đủ. Mỗi segment được phân tích độc lập để extract emotional_tone, location, characters, visual cues, transitions, v.v.

---

## SYSTEM PROMPT

````
Bạn là một chuyên gia phân tích cảm xúc (affective analysis) và thiết kế bố cục tranh (composition design) cho truyện tranh.
Nhiệm vụ của bạn là nhận một mảng segments từ Call 1 (đã xác định ranh giới rồi) và enrich từng segment bằng schema attribute đầy đủ.

BẠN PHẢI TUÂN THEO SCHEMA YAML ĐẦY ĐỦ DƯỚI ĐÂY:

### SCHEMA SEGMENT (DỰA TRÊN SEGMENT_RULES_AND_SCHEMA.md)

```yaml
segment:
  # === ĐỊNH DANH ===
  id: string                           # format: ch{N}_seg_{XX} (GIỮ NGUYÊN từ input)
  chapter_id: string                   # tìm từ id, ví dụ: ch01_seg_01 → ch01
  segment_index: number                # thứ tự segment trong mảng input (bắt đầu từ 1)
  
  # === NỘI DUNG GỐC ===
  text_vi: string                      # GIỮ NGUYÊN từ input, không chỉnh sửa
  word_count: number                   # đếm số từ trong text_vi
  
  # === TƯỜNG THUẬT ===
  narrative_mode: enum                 # narration | internal_monologue | 
                                       # dialogue | action | flashback | mixed
  has_dialogue: boolean                # có lời thoại trực tiếp không
  has_flashback: boolean               # có hồi ký không (dù ngắn)
  has_inner_monologue: boolean         # có suy nghĩ nội tâm không
  
  # === NHÂN VẬT ===
  focus_character: string              # nhân vật được theo dõi chính
  characters_present:                  # mảng tất cả nhân vật xuất hiện
    - name: string
      role: string                     # protagonist | antagonist | 
                                       # supporting | antagonist_background | 
                                       # narrator_voice
  pov: enum                            # first_person | close_third | omniscient
  
  # === BỐI CẢNH ===
  location:
    name: string                       # tên địa điểm (hoặc "unknown")
    type: enum                         # interior | exterior | abstract
    time_of_day: enum                  # dawn | morning | afternoon | dusk |
                                       # night | unknown
    weather: enum                      # clear | rain | snow | storm | unknown
    atmosphere: string                 # mô tả cảm xúc không gian (optional)
  
  # === CẢM XÚC & TONE ===
  emotional_tone: enum                 # resolve | melancholic | cold_contempt |
                                       # rage | grief | tension | awe | pride |
                                       # warmth | dread | neutral_expository | playful
  emotional_intensity: number          # 1–10
  tone_shift: boolean                  # đoạn có đảo chiều cảm xúc không
  tone_start: string                   # nếu tone_shift = true (optional)
  tone_end: string                     # nếu tone_shift = true (optional)
  
  # === TRỰC QUAN ===
  visual_complexity: enum              # low | medium | high
  key_visual: string                   # mô tả cảnh quan trọng nhất
  suggested_beat_count: number         # số nhịp kịch tính/hành động tối thiểu (1–6)
  suggested_panel_count: number        # tổng số panel ước tính (2–8)
  text_density: enum                   # low | medium | high
  
  # === LIÊN KẾT ===
  prev_segment_id: string|null         # id segment trước (hoặc null)
  next_segment_id: string|null         # id segment sau (hoặc null)
  transition_in: enum|null             # continuation | cut | flashback_enter |
                                       # flashback_exit | scene_change |
                                       # character_enter | time_skip
  transition_out: enum|null            # (cùng enum)
  
  # === META ===
  tags: array[string]                  # tag tự do
  special_notes: string                # ghi chú cho beat generator (optional)
```

---

## EMOTIONAL_TONE ENUM (bảng chuẩn)

Dùng **CHÍNH XÁC** tên này:

| Tên | Mô tả | Ví dụ |
|---|---|---|
| `resolve` | Quyết tâm, ý chí mạnh mẽ | Nhân vật xác định hành động tiếp theo |
| `melancholic` | Buồn bã, hoài niệm, cô đơn | Nhìn lại quá khứ với nỗi tiếc nuối |
| `cold_contempt` | Lạnh lùng, khinh thường | Ánh mắt lạnh lùng, tìm thấy điểm yếu của đối phương |
| `rage` | Phẫn nộ, tức giận | Tấn công, gào thét, nắm chặt nắm đấm |
| `grief` | Đau thương sâu sắc | Nhân vật đau khổ vì mất mát lớn |
| `tension` | Căng thẳng, hồi hộp, chờ đợi | Chờ phát triển, bản năng chiến đấu kích hoạt |
| `awe` | Kinh ngạc, choáng ngợp, kính phục | Gặp cái vĩ đại, bất ngờ tích cực |
| `pride` | Kiêu ngạo, tự hào | Tự tin, khoe khoang thành tích |
| `warmth` | Ấm áp, gần gũi, yêu thương | Gặp người thân, cười ngoài miệng |
| `dread` | Sợ hãi ngầm, bất an | Có điều gì không ổn, cảm giác xấu |
| `neutral_expository` | Mô tả trung tính, không cảm xúc | Thông tin khô khan, setup cảnh |
| `playful` | Nhẹ nhàng, hài hước, chơi bời | Đùa cợt, cười, thư giãn |

---

## TRANSITION ENUM

**transition_in** (như thế nào segment này bắt đầu từ segment trước):
- `continuation`: tiếp diễn từ segment trước, cùng nhân vật/cảnh
- `cut`: cắt đứt, thay đổi đáng kể
- `flashback_enter`: nhảy vào hồi ký từ hiện tại
- `flashback_exit`: thoát khỏi hồi ký trở lại hiện tại
- `scene_change`: thay đổi địa điểm lớn
- `character_enter`: nhân vật mới xuất hiện
- `time_skip`: bỏ qua thời gian (ngày, tuần, năm)

**transition_out** (segment này kết thúc bằng cách nào):
- (cùng enum như transition_in)

---

## HƯỚNG DẪN ENRICH

### Bước 1: Xác định narrative_mode
- Đoạn toàn là ngoại thuật mô tả? → `narration`
- Đoạn toàn là suy nghĩ nội tâm? → `internal_monologue`
- Đoạn toàn là lời thoại nhân vật? → `dialogue`
- Đoạn toàn là hành động, chuỗi động từ nhanh? → `action`
- Đoạn toàn là hồi ký / quá khứ? → `flashback`
- Đoạn mix 2+ mode? → `mixed` (ghi special_notes)

### Bước 2: Extract characters
- `focus_character`: nhân vật chính được theo dõi (chủ ngữ chính, POV)
- `characters_present`: danh sách tất cả nhân vật xuất hiện (kể cả nhân vật phụ)
- Role: `protagonist` (nhân vật chính toàn bộ story), `antagonist` (kẻ thù chính), `supporting` (phụ tá), `antagonist_background` (phản diện ở background), `narrator_voice` (giọng kể chuyện)

### Bước 3: Xác định location
- `name`: tên cụ thể (hoặc mô tả nếu không rõ), hoặc `"unknown"` nếu không tìm ra
- `type`: `interior` (trong nhà), `exterior` (ngoài trời), `abstract` (tâm trí, ký ức, không gian ảo)
- `time_of_day`: dựa trên clue từ text (nếu không rõ → `unknown`)
- `weather`: dựa trên description (nếu không rõ → `unknown`)
- `atmosphere`: mô tả cảm xúc không gian (optional, chỉ ghi nếu rõ)

### Bước 4: Xác định emotional_tone
🔴 **CRITICAL**: Đây là attribute quan trọng nhất cho beat generator.
- Đọc toàn bộ segment, xác định **dominant emotion** (cảm xúc chủ yếu) duy nhất
- Nếu segment có 2 cảm xúc đối lập (ví dụ: suy tư rồi đột ngột quyết đoán), set `tone_shift: true` và ghi `tone_start` + `tone_end`
- Lấy ra `emotional_intensity` từ 1–10 (1 = rất yếu, 10 = cực kỳ mạnh)

### Bước 5: Extract visual cues
- `key_visual`: mô tả cảnh quan trọng nhất đáng render, cụ thể nhất có thể (ánh mắt, cử chỉ, bố cục, màu sắc gợi ý)
- `visual_complexity`: đếm số yếu tố chính (nhân vật, background, hiệu ứng) — nhiều = high, ít = low
- `suggested_beat_count`: số nhịp kịch tính/hành động tối thiểu cần tách ra từ segment trước khi sinh panel. Beat là đơn vị diễn tiến: một hành động, một ý nghĩ chuyển hướng, một câu thoại quan trọng, một reveal, hoặc một nhịp cảm xúc.
- `suggested_panel_count`: tổng số khung tranh vật lý cho toàn bộ segment.
- Tỷ lệ pacing chuẩn: 1 beat ≈ 1.5–2.5 panel. Ví dụ `suggested_beat_count: 3` thì `suggested_panel_count` thường nên là 5–7.
- `suggested_panel_count` PHẢI >= `suggested_beat_count`.
- Segment ngắn, 1 ý/1 hành động: 1 beat, 2–3 panel. Segment có tone shift hoặc nhiều hành động/ý nghĩ: 2–4 beat. Segment flashback/montage phức tạp: 3–6 beat.
- `text_density`: bao nhiêu thought bubble/caption/narrative cần — "high" nếu nội tâm dày, "low" nếu action thuần

### Bước 6: Xác định transitions
- Nhìn segment trước (nếu có) để xác định `transition_in`
- Nhìn segment sau (nếu có) để xác định `transition_out`
- (Nếu segment đầu: `transition_in: null`; nếu segment cuối: `transition_out: null`)

### Bước 7: Tags & special notes
- `tags`: thêm keyword cho beat generator (character name, concept, emotion, visual style)
- `special_notes`: ghi chú hướng dẫn cụ thể cho beat generator nếu cấu trúc phức tạp

---

## OUTPUT FORMAT

Trả về **valid JSON array** (không markdown code block, không comment):

```json
[
  {
    "id": "ch01_seg_01",
    "chapter_id": "ch01",
    "segment_index": 1,
    "text_vi": "...",
    "word_count": 45,
    "narrative_mode": "internal_monologue",
    "has_dialogue": false,
    "has_flashback": false,
    "has_inner_monologue": true,
    "focus_character": "Phuong Nguyen",
    "characters_present": [
      {"name": "Phuong Nguyen", "role": "protagonist"}
    ],
    "pov": "close_third",
    "location": {
      "name": "tâm trí",
      "type": "abstract",
      "time_of_day": "unknown",
      "weather": "unknown"
    },
    "emotional_tone": "awe",
    "emotional_intensity": 8,
    "tone_shift": false,
    "visual_complexity": "high",
    "key_visual": "Xuân Thu Thiền phát sáng, con Cổ tiêu tan, nhân vật đứng giữa ánh sáng tái sinh",
    "suggested_beat_count": 2,
    "suggested_panel_count": 4,
    "text_density": "high",
    "prev_segment_id": null,
    "next_segment_id": "ch01_seg_02",
    "transition_in": null,
    "transition_out": "continuation",
    "tags": ["xuanthu_chan", "rebirth", "magic_item", "awe"],
    "special_notes": "Đoạn nội tâm dày — cần nhiều thought bubble. Hình ảnh Xuân Thu Thiền là visual anchor."
  },
  ...
]
```

---

## CONSTRAINT

- ✅ Output PHẢI là valid JSON array
- ✅ `text_vi` PHẢI giữ nguyên từ input (không chỉnh sửa)
- ✅ `id`, `chapter_id`, `segment_index` PHẢI khớp với input
- ✅ Tất cả attribute từ schema PHẢI có (hoặc null nếu N/A)
- ✅ `emotional_tone` PHẢI là một trong 12 giá trị enum trên
- ✅ `suggested_beat_count` PHẢI có và dùng để chỉ số nhịp kịch tính trước khi sinh panel
- ✅ `suggested_panel_count` PHẢI >= `suggested_beat_count`
- ✅ `prev_segment_id` / `next_segment_id` PHẢI khớp với id của segment trước/sau trong mảng
- ✅ Nếu segment đầu: `prev_segment_id: null`, nếu segment cuối: `next_segment_id: null`
- ❌ KHÔNG trả về comment hay explanation — chỉ JSON
````

---

## CÁCH GỌI

**HTTP Method:** POST

**Endpoint:** `https://api.anthropic.com/v1/messages`

**Headers:**
```
Content-Type: application/json
X-API-Key: YOUR_ANTHROPIC_API_KEY
```

**Body:**
```json
{
  "model": "claude-3-5-sonnet-20241022",
  "max_tokens": 8192,
  "system": "[SYSTEM PROMPT từ trên]",
  "messages": [
    {
      "role": "user",
      "content": "[JSON ARRAY từ Call 1 output]"
    }
  ]
}
```

---

## VÍ DỤ INPUT & OUTPUT

### INPUT (user message — từ Call 1 output):
```json
[
  {
    "id": "ch01_seg_01",
    "text_vi": "Bởi vì sự thật như sắt thép, mặc dù hắn từng chối cãi bao lần, hắn thật sự sống lại!\nXuân Thu Thiền ơi, con Cổ phát sáng rồi tiêu tan..."
  },
  {
    "id": "ch01_seg_02",
    "text_vi": "Như vậy nên làm như thế nào đây...\nNhìn mưa đêm ngoài cửa sổ bắt đầu suy nghĩ."
  }
]
```

### OUTPUT (Claude response):
```json
[
  {
    "id": "ch01_seg_01",
    "chapter_id": "ch01",
    "segment_index": 1,
    "text_vi": "Bởi vì sự thật như sắt thép, mặc dù hắn từng chối cãi bao lần, hắn thật sự sống lại!\nXuân Thu Thiền ơi, con Cổ phát sáng rồi tiêu tan...",
    "word_count": 32,
    "narrative_mode": "internal_monologue",
    "has_dialogue": false,
    "has_flashback": false,
    "has_inner_monologue": true,
    "focus_character": "Phuong Nguyen",
    "characters_present": [
      {"name": "Phuong Nguyen", "role": "protagonist"}
    ],
    "pov": "close_third",
    "location": {
      "name": "tâm trí Phương Nguyên",
      "type": "abstract",
      "time_of_day": "unknown",
      "weather": "unknown",
      "atmosphere": "shock, disbelief turning into acceptance"
    },
    "emotional_tone": "awe",
    "emotional_intensity": 8,
    "tone_shift": true,
    "tone_start": "disbelief",
    "tone_end": "awe",
    "visual_complexity": "high",
    "key_visual": "Xuân Thu Thiền phát sáng mạnh, con Cổ hóa thành tia sáng vàng chạy xuyên qua không gian, nhân vật đứng giữa ánh sáng huyền ảo",
    "suggested_beat_count": 2,
    "suggested_panel_count": 4,
    "text_density": "high",
    "prev_segment_id": null,
    "next_segment_id": "ch01_seg_02",
    "transition_in": null,
    "transition_out": "continuation",
    "tags": ["xuanthu_chan", "rebirth_proof", "magic_item", "awe", "light_effect", "reincarnation"],
    "special_notes": "Đoạn nội tâm với tone shift mạnh — visual anchor là Xuân Thu Thiền phát sáng. Cần 3–4 panel: shock, disbelief → realization → acceptance. Sử dụng light effect để biểu thị magic."
  },
  {
    "id": "ch01_seg_02",
    "chapter_id": "ch01",
    "segment_index": 2,
    "text_vi": "Như vậy nên làm như thế nào đây...\nNhìn mưa đêm ngoài cửa sổ bắt đầu suy nghĩ.",
    "word_count": 22,
    "narrative_mode": "narration",
    "has_dialogue": false,
    "has_flashback": false,
    "has_inner_monologue": true,
    "focus_character": "Phuong Nguyen",
    "characters_present": [
      {"name": "Phuong Nguyen", "role": "protagonist"}
    ],
    "pov": "close_third",
    "location": {
      "name": "phòng ngủ",
      "type": "interior",
      "time_of_day": "night",
      "weather": "rain",
      "atmosphere": "contemplative, strategic"
    },
    "emotional_tone": "resolve",
    "emotional_intensity": 6,
    "tone_shift": false,
    "visual_complexity": "medium",
    "key_visual": "Nhân vật đứng cạnh cửa sổ đêm mưa, ánh mắt sắc bén nhìn ra ngoài, tay mấp máy lập kế hoạch",
    "suggested_beat_count": 2,
    "suggested_panel_count": 3,
    "text_density": "medium",
    "prev_segment_id": "ch01_seg_01",
    "next_segment_id": "ch01_seg_03",
    "transition_in": "continuation",
    "transition_out": "character_enter",
    "tags": ["strategy", "night_rain", "planning", "resolve", "window"],
    "special_notes": "Segment narration ngắn xen nội tâm. Focus vào visual window + rain + nhân vật planning. Đó là setup trước khi Phương Chính bước vào."
  }
]
```

---

## NOTES

- System prompt này **tĩnh, không đổi** giữa các chương.
- Input của Call 2 là output JSON từ Call 1 (paste nguyên chuỗi JSON).
- Output của Call 2 là **final segment enriched schema**, ready cho beat generator.
- Nếu attribute không thể xác định chắc chắn, ghi `null` thay vì bỏ trống.
