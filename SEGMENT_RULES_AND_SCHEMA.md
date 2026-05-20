# BỘ RULE PHÂN ĐOẠN (ĐOẠN) — PIPELINE NOVEL → MANHUA
## Giai đoạn: Chương → Đoạn (tiền xử lý trước Beat)

---

## PHẦN 1 — TRIẾT LÝ PHÂN ĐOẠN

### Định nghĩa "Đoạn" trong pipeline này

> **Đoạn** là đơn vị tường thuật nhỏ nhất có thể đứng độc lập về mặt **bối cảnh + cảm xúc + hành động**, đủ lớn để chứa 2–6 beat, đủ nhỏ để không vượt quá một "nhịp" cảm xúc duy nhất.

**Phân biệt rõ 3 cấp:**

| Cấp | Đơn vị | Vai trò |
|---|---|---|
| Macro | Chương | Cung cấp arc tổng thể |
| Meso | **Đoạn** | Đơn vị xử lý — mỗi đoạn = 1 context window cho beat generator |
| Micro | Beat / Panel | Đơn vị render hình ảnh |

---

## PHẦN 2 — 8 RULE PHÂN ĐOẠN

### RULE SEG-01 — CẮT KHI THAY ĐỔI KHÔNG GIAN VẬT LÝ

Cắt đoạn **ngay tại ranh giới** khi nhân vật di chuyển sang địa điểm mới hoặc góc máy thay đổi toàn bộ.

```
Dấu hiệu nhận biết:
- Tên địa điểm mới xuất hiện lần đầu
- Mô tả cảnh quan thay đổi hoàn toàn
- "Hắn bước ra ngoài", "cô đến trước cổng", "lúc này tại..."
```

> **Ví dụ từ text mẫu:** Cảnh "Phương Nguyên đứng bên cửa sổ" → cảnh "Phương Chính bước vào phòng" = CẮT ĐỂ TẠO 2 ĐOẠN riêng biệt, dù cùng 1 căn phòng, vì sự xuất hiện nhân vật mới tạo ra không gian tường thuật mới.

---

### RULE SEG-02 — CẮT KHI CHUYỂN CHẾ ĐỘ TƯỜNG THUẬT

Cắt đoạn khi văn bản chuyển sang một chế độ tường thuật hoàn toàn khác.

**5 chế độ tường thuật:**

| ID | Chế độ | Ký hiệu | Đặc điểm |
|---|---|---|---|
| N | Narration (ngoại thuật) | `[N]` | Người kể chuyện thứ 3, mô tả sự kiện |
| IM | Internal Monologue (nội tâm) | `[IM]` | Dòng suy nghĩ bên trong nhân vật |
| D | Dialogue (đối thoại) | `[D]` | Lời thoại trực tiếp giữa nhân vật |
| A | Action (hành động) | `[A]` | Chuỗi hành động liên tiếp, nhịp nhanh |
| FB | Flashback (hồi ký) | `[FB]` | Ký ức, quá khứ, không ở thì hiện tại |

**Khi nào cắt:**
- `[N]` → `[IM]`: cắt nếu đoạn IM dài hơn 3 câu
- `[IM]` → `[D]`: luôn cắt
- `[D]` → `[FB]`: luôn cắt
- `[FB]` → `[N]`: luôn cắt

**Không cắt:**
- `[N]` → `[IM]` nếu IM chỉ 1–2 câu phụ (ghi nhận trạng thái, không mở rộng)
- `[A]` xen kẽ `[D]` ngắn = giữ nguyên 1 đoạn (beat phân tách sau)

---

### RULE SEG-03 — CẮT KHI NHÂN VẬT FOCUSthay đổi

Cắt đoạn khi **nhân vật được theo dõi (focus character)** chuyển sang nhân vật khác.

```
Dấu hiệu nhận biết:
- Câu chủ ngữ chuyển hẳn sang nhân vật mới và giữ vị trí đó qua nhiều câu
- Tâm lý nội tâm chuyển sang nhân vật khác
- Hành động chính không còn là nhân vật cũ
```

> Lưu ý: nhân vật phụ xuất hiện ngắn trong cùng đoạn của nhân vật chính ≠ cần cắt.

---

### RULE SEG-04 — CẮT KHI CHUYỂN THỜI GIAN CÓ DỘ NHẢY

Cắt đoạn khi có **time skip rõ ràng** (không phải diễn tiến liên tục).

```
Dấu hiệu nhận biết:
- "Sáng hôm sau...", "Vài ngày sau...", "Nhớ lại năm đó..."
- Dấu "***" hoặc ngắt đoạn rõ ràng trong text gốc
- Chuyển từ hiện tại sang hồi ký / ngược lại
```

**Quan trọng — phân biệt:**
- `[FB]` dài (3+ câu về quá khứ) = đoạn riêng
- `[FB]` ngắn 1–2 câu (nhắc qua) = giữ trong đoạn hiện tại, đánh tag `has_flashback: true`

---

### RULE SEG-05 — CẮT KHI EMOTIONAL TONE ĐẢO CHIỀU

Cắt đoạn khi **tông cảm xúc chủ đạo đảo chiều** (không phải thay đổi nhỏ trong cùng một trạng thái).

```
Các đảo chiều điển hình:
- Suy tư → Quyết đoán (resolve)
- Đau khổ → Lạnh lùng
- Căng thẳng → Bình thản
- Khinh thường → Bất ngờ
- Hồi ký đau buồn → Hiện tại tỉnh táo
```

> Đây là rule quan trọng nhất cho manhua vì **mỗi đoạn nên có 1 dominant emotion** để beat generator có thể chọn màu sắc, ánh sáng và bố cục nhất quán.

---

### RULE SEG-06 — GIỚI HẠN ĐỘ DÀI ĐOẠN

| Loại đoạn | Số từ gốc | Số câu |
|---|---|---|
| Đoạn tối thiểu | ≥ 30 từ | ≥ 2 câu |
| Đoạn lý tưởng | 80–200 từ | 4–12 câu |
| Đoạn tối đa | ≤ 350 từ | ≤ 20 câu |

**Ngoại lệ:**
- Đoạn dialogue thuần: có thể ngắn hơn 30 từ nếu dialogue đó là turning point
- Đoạn action sequence: có thể ngắn 2–3 câu vì nhịp beat nhanh
- Đoạn nội tâm dày: ưu tiên cắt ở ranh giới logic hơn là đếm từ

**Khi đoạn vượt 350 từ:** Tìm điểm cắt bên trong theo thứ tự ưu tiên: SEG-05 > SEG-02 > SEG-03 > SEG-04.

---

### RULE SEG-07 — GIỮ NGUYÊN CÁC KHỐI KHÔNG CẮT ĐƯỢC

Một số cấu trúc tường thuật **không được cắt ở giữa**, dù vượt giới hạn:

| Cấu trúc | Lý do không cắt |
|---|---|
| Chuỗi hành động chiến đấu liên tiếp | Cắt giữa làm mất nhịp động |
| Lời thoại + phản ứng ngay lập tức | Cắt làm mất context đối đáp |
| Reveal / tiết lộ thông tin chấn động | Cắt trước khi nhân vật xử lý cảm xúc xong |
| Mô tả kỹ thuật/pháp thuật cụ thể | Cắt làm loãng visual của hiệu ứng |

---

### RULE SEG-08 — QUY TẮC ĐẦU VÀ CUỐI ĐOẠN

**Đầu đoạn phải xác lập được:**
- Ai đang ở đây (character)
- Đang ở đâu (location, kể cả implicit)
- Đang làm gì / đang ở trạng thái nào

**Cuối đoạn phải có:**
- Một điểm "landing" rõ ràng: quyết định, hành động, cảm xúc đạt đỉnh, hoặc câu đối thoại kết
- Đủ để beat generator biết đoạn "kết" ở đây như thế nào

> Nếu đoạn kết bằng câu tường thuật lơ lửng giữa chừng → dấu hiệu cắt sai chỗ, cần gộp với đoạn tiếp hoặc lùi điểm cắt.

---

## PHẦN 3 — SCHEMA ATTRIBUTE CỦA MỘT ĐOẠN

### 3.1 — Cấu trúc đầy đủ

```yaml
segment:
  # === ĐỊNH DANH ===
  id: "ch01_seg_03"                    # format: ch{N}_seg_{XX}
  chapter_id: "ch01"
  segment_index: 3                     # thứ tự trong chương, bắt đầu từ 1
  
  # === NỘI DUNG GỐC ===
  text_vi: |                           # văn bản gốc tiếng Việt
    "Chẳng qua hiện tại, Phương Nguyên..."
  word_count: 120                      # tự đếm
  
  # === TƯỜNG THUẬT ===
  narrative_mode: "internal_monologue" # narration | internal_monologue |
                                       # dialogue | action | flashback | mixed
  has_dialogue: false                  # có lời thoại trực tiếp không
  has_flashback: false                 # có đoạn hồi ký không (dù ngắn)
  has_inner_monologue: true            # có suy nghĩ nội tâm không
  
  # === NHÂN VẬT ===
  focus_character: "Phuong Nguyen"     # nhân vật được theo dõi chính
  characters_present:                  # tất cả nhân vật xuất hiện
    - name: "Phuong Nguyen"
      role: "protagonist"
    - name: "Phuong Chinh"
      role: "supporting"
  pov: "close_third"                   # first_person | close_third | omniscient
  
  # === BỐI CẢNH ===
  location:
    name: "Phòng ngủ Phương Nguyên"
    type: "interior"                   # interior | exterior | abstract
    time_of_day: "night"               # dawn | morning | afternoon | dusk |
                                       # night | unknown
    weather: "rain"                    # clear | rain | snow | storm | unknown
    atmosphere: "isolated, contemplative"
  
  # === CẢM XÚC & TONE ===
  emotional_tone: "resolve"            # xem bảng tông cảm xúc bên dưới
  emotional_intensity: 7               # 1–10
  tone_shift: false                    # đoạn này có đảo chiều cảm xúc không
  tone_start: "melancholic"            # nếu tone_shift = true
  tone_end: "resolve"                  # nếu tone_shift = true
  
  # === TRỰC QUAN ===
  visual_complexity: "medium"          # low | medium | high
  key_visual: |                        # cảnh quan trọng nhất đáng render nhất
    "Phương Nguyên đứng cạnh cửa sổ đêm mưa,
    ánh mắt lạnh lùng nhìn ra ngoài, nắm chặt
    kế hoạch tái sinh trong đầu"
  suggested_beat_count: 2              # số nhịp kịch tính/hành động trước khi sinh panel
  suggested_panel_count: 3             # tổng số panel ước tính
  text_density: "high"                 # low | medium | high
                                       # (bao nhiêu thought bubble / caption cần)

  # Beat → Panel pacing:
  # - Beat là nhịp kịch tính/hành động/ý nghĩ cần tách trước khi sinh panel.
  # - Panel là khung tranh vật lý.
  # - Tỷ lệ tham khảo: 1 beat ≈ 1.5–2.5 panel.
  # - suggested_panel_count phải >= suggested_beat_count.
  
  # === LIÊN KẾT ===
  prev_segment_id: "ch01_seg_02"
  next_segment_id: "ch01_seg_04"
  transition_in: "continuation"        # continuation | cut | flashback_enter |
                                       # flashback_exit | scene_change |
                                       # character_enter | time_skip
  transition_out: "character_enter"    # cùng enum
  
  # === META ===
  tags:                                # tag tự do thêm vào
    - "rebirth_reflection"
    - "power_scaling"
    - "night_rain"
  special_notes: |                     # ghi chú cho beat generator
    "Đoạn nội tâm nặng — cần nhiều thought bubble.
    Không có action. Visual focus là biểu cảm + cửa sổ mưa."
```

---

### 3.2 — Bảng Emotional Tone chuẩn

Dùng đúng tên này trong attribute `emotional_tone`:

| Tên | Mô tả | Màu gợi ý cho beat |
|---|---|---|
| `resolve` | Quyết tâm, ý chí mạnh mẽ | Xanh đậm, vàng gold |
| `melancholic` | Buồn bã, hoài niệm, cô đơn | Xám lam, tím nhạt |
| `cold_contempt` | Lạnh lùng, khinh thường | Xanh băng, đen |
| `rage` | Phẫn nộ, tức giận | Đỏ, cam tối |
| `grief` | Đau thương sâu sắc | Xám tối, xanh đêm |
| `tension` | Căng thẳng, hồi hộp | Vàng xanh, tương phản cao |
| `awe` | Kinh ngạc, choáng ngợp | Trắng sáng, tím huyền ảo |
| `pride` | Kiêu ngạo, tự hào | Vàng, trắng sáng |
| `warmth` | Ấm áp, gần gũi | Cam ấm, nâu vàng |
| `dread` | Sợ hãi ngầm, bất an | Xanh tối, nâu đất |
| `neutral_expository` | Mô tả trung tính, không cảm xúc mạnh | Trắng, xám nhạt |
| `playful` | Nhẹ nhàng, hài hước | Cam nhạt, xanh lá |

---

### 3.3 — Attribute ưu tiên cho từng loại đoạn

Không phải attribute nào cũng quan trọng như nhau. Đây là những attribute **bắt buộc đầy đủ** cho từng narrative_mode:

| narrative_mode | Attribute bắt buộc |
|---|---|
| `narration` | location, emotional_tone, key_visual, visual_complexity |
| `internal_monologue` | focus_character, emotional_tone, emotional_intensity, text_density |
| `dialogue` | characters_present, has_dialogue=true, emotional_tone, key_visual |
| `action` | characters_present, key_visual, visual_complexity=high, suggested_beat_count, suggested_panel_count |
| `flashback` | focus_character, has_flashback=true, location (past), transition_in/out |
| `mixed` | Tất cả bắt buộc + special_notes giải thích cấu trúc |

---

## PHẦN 4 — VÍ DỤ PHÂN ĐOẠN TRÊN TEXT MẪU

Từ đoạn văn mẫu, đây là cách chia và attribute mẫu:

### Đoạn 1: Nội tâm về Xuân Thu Thiền
```yaml
id: "ch01_seg_01"
text_vi: "Bởi vì sự thật như sắt thép... Hắn thật sự sống lại!"
narrative_mode: "internal_monologue"
focus_character: "Phuong Nguyen"
characters_present: [{name: "Phuong Nguyen", role: "protagonist"}]
location: {name: "không gian tâm trí", type: "abstract", time_of_day: "unknown"}
emotional_tone: "awe"
emotional_intensity: 8
tone_shift: true
tone_start: "disbelief"
tone_end: "awe"
key_visual: "Hình ảnh Xuân Thu Thiền — con Cổ phát sáng rồi tiêu tan, nhân vật đứng giữa ánh sáng tái sinh"
text_density: "high"
visual_complexity: "high"
suggested_beat_count: 2
suggested_panel_count: 4
tags: ["xuanthu_chan", "rebirth", "magic_item"]
```

### Đoạn 2: Suy tính kế hoạch
```yaml
id: "ch01_seg_02"
text_vi: "Như vậy nên làm như thế nào đây... nhìn mưa đêm ngoài cửa sổ bắt đầu suy nghĩ."
narrative_mode: "narration"
focus_character: "Phuong Nguyen"
location: {name: "phòng ngủ", type: "interior", time_of_day: "night", weather: "rain"}
emotional_tone: "resolve"
emotional_intensity: 6
key_visual: "Nhân vật đứng cạnh cửa sổ đêm mưa, lông mày nhíu lại, đang tính toán"
text_density: "medium"
visual_complexity: "medium"
suggested_beat_count: 2
suggested_panel_count: 3
tags: ["strategy", "night_rain", "planning"]
```

### Đoạn 3: Hồi ký — cậu mợ và quá khứ
```yaml
id: "ch01_seg_03"
text_vi: "Nghĩ đến cậu mợ... Cậu mợ cũng thường dạy mình..."
narrative_mode: "flashback"
has_flashback: true
focus_character: "Phuong Nguyen"
characters_present:
  - {name: "Phuong Nguyen", role: "protagonist"}
  - {name: "Phuong Chinh", role: "supporting"}
  - {name: "Cau Mo", role: "antagonist_background"}
location: {name: "ký ức — nhà cậu mợ", type: "interior", time_of_day: "unknown"}
emotional_tone: "cold_contempt"
emotional_intensity: 5
key_visual: "Phương Chính cúi đầu nhìn mũi giày, bóng hai anh em nhỏ bé trong nhà cậu mợ"
text_density: "high"
visual_complexity: "medium"
suggested_beat_count: 3
suggested_panel_count: 5
transition_in: "flashback_enter"
transition_out: "flashback_exit"
tags: ["backstory", "family_conflict", "orphan"]
special_notes: "Đoạn hồi ký dài — nên dùng visual khác biệt (tông màu sepia hoặc desaturated) để báo hiệu flashback"
```

### Đoạn 4: Dialogue — Phương Chính vào phòng
```yaml
id: "ch01_seg_04"
text_vi: "Ca ca, ngươi sao lại đứng bên cửa sổ... Lập tức không dám nói nhiều..."
narrative_mode: "dialogue"
has_dialogue: true
focus_character: "Phuong Nguyen"
characters_present:
  - {name: "Phuong Nguyen", role: "protagonist"}
  - {name: "Phuong Chinh", role: "supporting"}
location: {name: "phòng ngủ", type: "interior", time_of_day: "night", weather: "rain"}
emotional_tone: "cold_contempt"
emotional_intensity: 7
key_visual: "Phương Nguyên quay lại nhìn em trai bằng ánh mắt như lưỡi dao — Phương Chính chùn bước, cúi đầu"
text_density: "low"
visual_complexity: "medium"
suggested_beat_count: 2
suggested_panel_count: 4
transition_in: "character_enter"
transition_out: "cut"
tags: ["twin_brothers", "power_dynamic", "eye_contact", "night"]
special_notes: "Điểm nhấn là eye contact — ánh mắt Phương Nguyên cần được render cận mặt"
```

---

## PHẦN 5 — CHECKLIST KIỂM TRA ĐOẠN

Sau khi phân đoạn, kiểm tra từng đoạn theo checklist:

```
KIỂM TRA ĐỘ HOÀN CHỈNH:
□ Đoạn có xác lập được ai + ở đâu + trạng thái gì không?
□ Đoạn có kết thúc tại một điểm "landing" rõ ràng không?
□ Narrative mode có nhất quán trong suốt đoạn không?
  (nếu mixed: có ghi special_notes chưa?)
□ emotional_tone có thực sự là dominant tone của đoạn không?
□ key_visual có đủ cụ thể để viết được 1 panel không?

KIỂM TRA RANH GIỚI:
□ Có đoạn nào > 350 từ chưa? → tìm điểm cắt
□ Có đoạn nào < 30 từ không phải dialogue turning point? → gộp
□ Transition_in/out có khớp với đoạn liền kề không?
  (đoạn A transition_out == đoạn B transition_in)

KIỂM TRA CHO BEAT GENERATOR:
□ Đoạn flashback có tag transition flashback_enter/exit chưa?
□ Đoạn dialogue có ghi rõ characters_present chưa?
□ Đoạn action có suggested_beat_count + suggested_panel_count chưa?
□ Đoạn nặng text (text_density: high) có special_notes hướng dẫn chưa?
```

---

## PHẦN 6 — QUICK REFERENCE

### Khi nào CẮT đoạn

| Điều kiện | Rule | Độ ưu tiên |
|---|---|---|
| Đảo chiều cảm xúc lớn | SEG-05 | 🔴 Cao nhất |
| Chuyển dialogue ↔ flashback | SEG-02 | 🔴 Cao nhất |
| Nhân vật focus thay đổi | SEG-03 | 🟠 Cao |
| Địa điểm thay đổi | SEG-01 | 🟠 Cao |
| Time skip rõ ràng | SEG-04 | 🟠 Cao |
| Đoạn vượt 350 từ | SEG-06 | 🟡 Trung bình |
| Chuyển narration → IM dài | SEG-02 | 🟡 Trung bình |

### Khi nào KHÔNG CẮT

| Điều kiện | Lý do |
|---|---|
| IM ngắn 1–2 câu xen vào narration | Ghi tag, không cắt |
| Action + dialogue ngắn xen kẽ | Beat sẽ phân tách sau |
| Flashback ngắn 1–2 câu | Ghi has_flashback: true, không cắt |
| Giữa lời thoại và phản ứng ngay lập tức | Cắt làm mất context |
| Giữa chuỗi action chiến đấu | Cắt làm mất nhịp |
