# BEAT → PANEL GENERATION RULES v1.0
# Bộ quy tắc chuyển Story Beat sang Comic Panel cho Manhua dọc (mobile scroll)
# Áp dụng sau khi đã có beat YAML, trước khi sinh PANEL SCHEMA

---

## TỔNG QUAN KIẾN TRÚC

```
Beat (story unit)
  └─► Panel Planning (rules này)
        └─► Panel YAML (schema đầy đủ)
              └─► Image Generation Prompt
                    └─► AI Image Generator
```

Một beat có thể sinh ra 1–6 panel. Không có tỷ lệ cố định.
Mục tiêu: Panel phải đủ thông tin để AI image generator vẽ mà KHÔNG cần đọc beat gốc.

---

## GROUP A — PHÂN TÁCH (1 Beat → Nhiều Panel)

### PANEL-R01 — Action Sequence Decomposition
**Trigger:** `beat.beat_type.primary = "action"` VÀ `beat.time.pacing = "fast"`

Quy tắc:
- Phân rã thành chuỗi panel thể hiện: **init → peak → result**
- Minimum 2 panels, tối đa 4 panels cho một action beat đơn
- Panel size GIẢM DẦN theo chiều xuống (panel nhỏ hơn = action nhanh hơn)
- Layout: `sequential_strip` hoặc `horizontal_split`
- Motion lines: BẮT BUỘC ở panel peak, tùy chọn ở init và result
- Không được dùng `single_splash` cho fast action

Mapping chi tiết:
| Panel thứ | Nội dung | Shot type | Panel size weight |
|---|---|---|---|
| A (init) | Tư thế chuẩn bị / ý định | medium | 2 |
| B (peak) | Điểm cao trào hành động | close / low_angle | 3 |
| C (result) | Hậu quả / impact | extreme_close / wide | 2 |

### PANEL-R02 — Dialogue Turn Alternation
**Trigger:** `beat.dialogue` array có từ 2 lượt thoại trở lên từ 2 speaker khác nhau

Quy tắc:
- Mỗi **round đối thoại** (A nói → B phản hồi) = tối thiểu 2 panels
- Speaker luôn nằm ở **camera-left** khi đối diện với camera-right (xem PANEL-R10)
- Reaction shot BẮT BUỘC nếu `dialogue[].should_be_preserved = true` VÀ emotional intensity ≥ 7
- Nếu `dialogue[].can_be_shortened = true` VÀ chỉ 1 lượt thoại → cho phép panel đôi (cả hai nhân vật cùng khung)

Cấu trúc mẫu 2-speaker:
```
Panel 1: Nhân vật A nói (close/medium, A chiếm 60% frame)
Panel 2: Nhân vật B lắng nghe/phản ứng (close, B chiếm 70% frame)
Panel 3: Nhân vật B đáp (close/medium, B chiếm 60% frame)  ← nếu B đáp lại
Panel 4: Reaction A nghe (close, face only) ← nếu có emotional impact
```

### PANEL-R03 — Emotional Peak Isolation
**Trigger:** `beat.characters[].emotion_start ≠ beat.characters[].emotion_end` VÀ emotional intensity ≥ 8 (từ enriched segment)

Quy tắc:
- BẮT BUỘC tối thiểu 1 panel **close-up hoặc extreme-close** chỉ chứa khuôn mặt nhân vật
- Panel này được phân bổ size_weight cao nhất trên trang
- **KHÔNG ĐƯỢC** merge panel này với panel liền kề
- Text overlay: `thought_bubble` hoặc `none` (tuyệt đối không speech_bubble nếu là nội tâm)
- Nếu `visible_emotion ≠ hidden_emotion`: thêm panel thứ hai với rendering ẩn dụ (shadow overlay, broken reflection)

Chuỗi emotion shift:
```
Panel A: emotion_start → medium shot, character ở trạng thái cũ
Panel B: trigger moment → close shot, khoảnh khắc chuyển đổi
Panel C: emotion_end → extreme_close / close, biểu cảm mới (panel lớn nhất)
```

### PANEL-R04 — Visual Metaphor Materialization
**Trigger:** `beat.narrative_mode = "visual_metaphor"` VÀ `beat.source.is_added = true`

Quy tắc:
- Panel này LUÔN LUÔN đứng độc lập, **KHÔNG merge** với panel nào
- Background: abstract/metaphorical, không vẽ realistic environment
- Camera: ưu tiên `silhouette` hoặc `overhead` hoặc `pov`
- Text overlay: `narration_box` hoặc `none` — tuyệt đối không `speech_bubble`
- Rendering: tông màu lạnh, đơn sắc, hoặc theo `beat.visual.color_palette`
- Nhân vật nếu có: vẽ dạng bóng (silhouette) hoặc mờ nhạt, không chi tiết

Visual metaphor cụ thể (từ text Cổ Chân Nhân):
- "như lồng giam" → panel: sơn trại từ trên cao, lớp song sắt nhà tù overlay
- "như con kiến hôi" → panel: nhân vật cực nhỏ, ánh sáng dày đặc từ trên xuống
- "bão tuyết nội tâm" → panel: trắng xóa, snowstorm abstract, nhân vật chỉ là bóng mờ

### PANEL-R05 — Establishing + Subject Decomposition
**Trigger:** `beat.beat_type.primary = "establishing"` VÀ `beat.characters` không rỗng

Quy tắc:
- **Panel A** (Establishing): Wide / Extreme Wide, nhân vật không hiện hoặc chỉ là silhouette nhỏ (<5% diện tích panel)
- **Panel B** (Subject intro): Medium shot, nhân vật được giới thiệu trong môi trường đó
- NGOẠI LỆ: nếu `adaptation.likely_panel_count = 1` → ghép thành 1 wide shot với nhân vật trong frame

Tỷ lệ size: Panel A lớn hơn hoặc bằng Panel B.

### PANEL-R06 — Before / After Emotional Shift
**Trigger:** `beat.characters[].emotion_start ≠ beat.characters[].emotion_end` (bất kể intensity)

Quy tắc:
- Minimum 2 panels
- Panel A: hiển thị `emotion_start` — sử dụng body language, pose tương ứng
- Panel B: hiển thị `emotion_end` — PHẢI khác rõ ràng về facial expression và body language
- Nếu có trigger rõ ràng trong text (một lời nói, một hành động): thêm **Panel Trigger** ở giữa

### PANEL-R07 — Internal Monologue Dual-Layer
**Trigger:** `beat.narrative_mode = "internal_monologue"` VÀ `beat.characters[].hidden_emotion ≠ ""`

Quy tắc:
- **Panel ngoài**: Vẽ `visible_emotion` — what the character shows to the world
- **Panel trong** (inset hoặc panel riêng): Vẽ `hidden_emotion` — trạng thái nội tâm thật
- Kỹ thuật: hoặc dùng **inset panel** (nhỏ lồng vào panel lớn), hoặc **hai panel cạnh nhau** với đường ngăn mờ
- Text overlay cho panel nội tâm: `thought_bubble` với cloud-shape tail

### PANEL-R08 — Flashback Frame
**Trigger:** `beat.time.is_flashback = true`

Quy tắc:
- Panel flashback PHẢI có visual cue rõ ràng phân biệt với hiện tại:
  - Border: dashed / wavy / irregular (không phải solid border)
  - Color: desaturated (mờ màu) hoặc sepia tone, hoặc film grain overlay
  - Corner: bo tròn hơn so với panel hiện tại
- Nếu flashback chứa nhiều moments → sequential_strip nhỏ, màu nhạt
- Panel đầu tiên của flashback: PHẢI có narration_box ghi "HỒI TƯỞNG" hoặc ký hiệu tương đương
- Panel cuối flashback (return to present): có visual wipe (ví dụ: nửa panel mờ, nửa panel hiện tại)

---

## GROUP B — GỘP (Nhiều Beat → 1 Panel)

### PANEL-R09 — Silent Narration Compression
**Trigger:** 2 beat liên tiếp đều có `narrative_mode = "narration"`, không có characters, cùng location

Quy tắc:
- Cho phép gộp thành 1 establishing splash panel
- Tối đa gộp 2 beats → 1 panel
- Text từ cả hai beats → tổng hợp thành 1-2 narration boxes trong panel đó
- KHÔNG gộp nếu beats thuộc 2 cluster khác nhau

### PANEL-R10 — Reaction Absorption into Inset
**Trigger:** Beat là `beat_type.primary = "reaction"` VÀ `adaptation.likely_panel_count = 1` VÀ `adaptation.can_merge_with_previous = true`

Quy tắc:
- Hấp thụ beat reaction thành **inset panel** trong panel trước
- Inset: chiếm 20–30% diện tích panel chứa
- Vị trí inset: góc dưới-phải (ưu tiên) hoặc góc dưới-trái
- Border inset: thin white line + drop shadow
- Chỉ áp dụng khi reaction là micro-expression, không phải major emotional beat

### PANEL-R11 — Transition Beat Collapse
**Trigger:** `beat.beat_type.primary = "transition"` VÀ `adaptation.likely_panel_count = 1`

Quy tắc:
- Transition beats KHÔNG cần panel riêng nếu đứng giữa hai beats có visual đủ mạnh
- Thay vào đó: thể hiện bằng **gutter space** rộng hơn bình thường giữa hai panels liền kề
- Hoặc: dùng caption box ở đầu panel tiếp theo để bridge transition

---

## GROUP C — CAMERA RULES

### PANEL-R12 — 180° Axis Rule (BẮT BUỘC)
Khi 2+ nhân vật tương tác trong một scene:

Quy tắc:
- Xác định **axis line** (đường thẳng nối hai nhân vật) từ panel đầu tiên của scene
- **TẤT CẢ panels** trong scene đó phải giữ mỗi nhân vật ở cùng một phía màn hình
- Nhân vật A: LUÔN bên trái màn hình → Nhân vật B: LUÔN bên phải (hoặc ngược lại)
- **CHỈ được phá axis** khi:
  - `location.spatial_change = true` (đổi địa điểm)
  - Có dụng ý disorientation (cần ghi rõ trong `rendering.axis_break_intent`)
  - Chuyển sang POV shot của một trong hai nhân vật

Enforcement: Mỗi panel phải khai báo `camera.axis_side` cho từng character_id.

### PANEL-R13 — Shot Escalation (Drama Build)
Quy tắc cho chuỗi dialogue / confrontation:

```
Mở scene:        medium (both characters visible)
Dialogue heats:  close (speaker face + upper body)
Emotional peak:  extreme_close (eyes, mouth detail)
Resolution:      medium hoặc wide (pull back, breathing room)
```

- Không được skip từ medium → extreme_close mà không qua close ở giữa (trừ shock cut có chủ đích)
- Nếu `time.pacing = "slow"`: giữ longer ở close trước khi escalate
- Nếu `time.pacing = "fast"`: cho phép skip 1 bước

### PANEL-R14 — Camera Angle = Power Hierarchy
Mapping bắt buộc theo context:

| Context | Camera angle | Lý do |
|---|---|---|
| Nhân vật nói từ vị thế mạnh | low_angle (camera nhìn lên) | Phóng đại sức mạnh |
| Nhân vật yếu thế / sợ hãi | high_angle (camera nhìn xuống) | Nhấn mạnh sự nhỏ bé |
| Đối đầu ngang bằng | eye_level front hoặc three_quarter | Cân bằng |
| Nội tâm / tự vấn | overhead | Nhìn từ góc "vũ trụ" |
| POV nhân vật | pov | Immersion, bí ẩn |
| Flashback / hồi tưởng xa | extreme_wide + high_angle | Distance from memory |

Ràng buộc: Trong cùng một scene, không được đổi angle quá 2 lần liên tiếp cho cùng một nhân vật trừ có dramatic reason.

### PANEL-R15 — Axis Continuity Between Adjacent Panels
**Trigger:** `continuity.same_camera_axis_as_previous = true`

Quy tắc:
- Shot type PHẢI thay đổi (không được lặp shot_size giống hệt)
- Minimum change: một bước tighter/wider (ví dụ: medium → close) HOẶC angle shift ≥ 30°
- Nếu shot_size giống nhau → PHẢI thay đổi angle
- Tuyệt đối không có 2 panel identical frame liên tiếp (redundant)

### PANEL-R16 — Match Cut Across Location Change
**Trigger:** `location.spatial_change = true`

Quy tắc:
- Panel cuối của location cũ: nhân vật đang trong motion / mid-gesture
- Panel đầu tiên của location mới: match geometry hoặc match action từ panel trước
  - **Match action**: nhân vật đang thực hiện tương tự hành động (bước chân, giơ tay)
  - **Contrast cut**: hoặc dùng extreme contrast (close → extreme wide) để emphasize sự thay đổi
- `continuity.changed_from_previous.camera` PHẢI mô tả rõ kỹ thuật cut

---

## GROUP D — COMPOSITION RULES

### PANEL-R17 — Panel Size = Emotional Weight
Size weight từ 1 (nhỏ nhất) đến 5 (lớn nhất), ảnh hưởng đến panel_height khi render trang:

| Beat type | Size weight | Lý do |
|---|---|---|
| atmosphere / quiet | 1–2 | Breathing room nhỏ |
| exposition / dialogue | 2–3 | Thông tin, không cần spotlight |
| action / reveal | 3–4 | Cần không gian visual |
| climax / establishing | 4–5 | Maximum impact |
| inset panel | 0.3–0.5 | Lồng trong panel khác |
| splash panel | 5 | Toàn màn hình |

Ràng buộc trang (per page unit = 1 screen height trên mobile):
- Tổng size_weight trong 1 page ≈ 8–12
- Không có quá 2 panels có size_weight = 1 liên tiếp (sẽ tạo cảm giác nhỏ nhặt)
- Sau mỗi size_weight ≥ 4, nên có 1 panel size_weight ≤ 2 (pacing reset)

### PANEL-R18 — Reading Flow (Manhua Mobile Vertical Scroll)
Manhua được đọc theo chiều **dọc từ trên xuống**, khác webtoon và manga:

Quy tắc bắt buộc:
- Panels chủ yếu xếp **full-width hoặc gần full-width** theo chiều ngang
- **Không dùng 2-column layout** (trái-phải) trừ khi đó là dialogue comparison
- Chuỗi đọc mặc định: **trên → dưới**
- Trong một panel: **trái → phải, trên → dưới** (giống đọc chữ)
- Bubble placement PHẢI tuân theo đường đọc này

Kỹ thuật pacing bằng panel width:
- **Full width panel**: chậm lại, người đọc dừng lại ngắm
- **2/3 width panel**: nhịp bình thường
- **Inset nhỏ**: tốc độ nhanh, glance-and-continue

Reading flow field trong composition PHẢI mô tả **đường mắt người đọc** di chuyển trong panel.

### PANEL-R19 — Negative Space as Emotional Tool

| Cảm xúc / tình huống | Negative space % | Kỹ thuật |
|---|---|---|
| Cô đơn / cô lập | 50–70% | Subject nhỏ, environment lớn |
| Ngột ngạt / áp lực | < 15% | Fill frame, crowd/texture |
| Chiêm nghiệm / suy tư | 40–60% | Subject off-center, empty space phía trước mặt nhân vật |
| Sức mạnh / dominance | 10–20% | Subject fill frame từ dưới lên |
| Tự do / giải phóng | 60–80% | Sky hoặc horizon chiếm phần lớn |

Field `camera.composition.empty_space` phải định lượng cụ thể (%).

### PANEL-R20 — Foreground / Midground / Background Population
**BẮT BUỘC**: Mọi panel có `adaptation.needs_panel = true` PHẢI khai báo đủ 3 tầng:

- **Foreground**: primary visual focus (nhân vật chính, object chính) — luôn phải có
- **Midground**: supporting context hoặc secondary character
- **Background**: environmental atmosphere, không gian, hoặc deliberately empty

Tối thiểu **2 trong 3 tầng** phải có visual content.
Nếu background intentionally empty: khai báo `background: "deliberately empty — [lý do]"`

### PANEL-R21 — Depth of Field = Focus Direction
| Narrative purpose | Depth of field | Effect |
|---|---|---|
| Character emotion | Shallow (bokeh bg) | Tách biệt nhân vật khỏi environment |
| World-building | Deep (all sharp) | Environment đồng đẳng với character |
| Flashback | Soft / dreamy | Memory không sắc nét như hiện tại |
| Action split-second | Motion blur | Speed, chaos |
| Still contemplation | Deep | Clarity, awareness |

---

## GROUP E — TEXT OVERLAY RULES

### PANEL-R22 — Bubble Placement Hierarchy (Bắt buộc tuân thủ)
Thứ tự ưu tiên đặt bubble:

1. **Bubble tail**: luôn trỏ từ bubble → miệng speaker (không được trỏ ngược)
2. **Speech bubble**: nửa trên panel (người đọc nhìn thấy trước khi xử lý image)
3. **Thought bubble**: gần đầu nhân vật, tail là chuỗi bong bóng nhỏ (không phải đường kẻ)
4. **Narration box**: góc trên-trái (mở đoạn) hoặc góc dưới-phải (đóng đoạn)
5. **SFX**: tại hoặc gần nguồn âm thanh, **KHÔNG che mặt nhân vật**
6. **Caption**: dưới cùng panel, không chồng lên subject chính

Ràng buộc tuyệt đối:
- Không có bubble nào che **90% hoặc hơn** vùng mặt nhân vật chính
- Không đặt 2 bubbles overlap nhau trừ khi `can_be_split = false` và space rất hẹp
- Bubble không được tràn ra ngoài panel border (trừ trường hợp full_bleed intentional)

### PANEL-R23 — Bubble Shape Mapping
| Delivery type (từ beat) | Bubble shape | Border style |
|---|---|---|
| `normal` | Oval / rounded rectangle | Solid 2px |
| `shout` | Spiky / starburst | Thick jagged 3px |
| `whisper` | Oval nhỏ hơn bình thường | Dashed line |
| `internal` | Cloud shape (thought bubble) | Soft dotted |
| `narration_box` | Rectangle không có tail | Solid 1px, slightly different shade |

### PANEL-R24 — Long Dialogue Splitting
**Trigger:** `dialogue[].text.length > 40 ký tự` VÀ `dialogue[].can_be_split = true`

Quy tắc:
- Tách thành 2 bubbles trong cùng panel — bubble thứ nhất kết thúc bằng dấu "..." 
- Hoặc tách thành 2 panels: speaker nói ở panel 1, tiếp tục ở panel 2
- Không có bubble nào chiếm > 30% diện tích panel
- Nếu `can_be_shortened = true`: ưu tiên rút ngắn thay vì split

### PANEL-R25 — SFX Typography Standards
Từ `beat.visual.sfx[]`:

| Field | Quy tắc |
|---|---|
| `sfx_text` | ALL CAPS, font: brush/impact style, không phải serif thông thường |
| Size | Proportional to intensity: whisper=10% panel height, impact=40% panel height |
| Rotation | Slight tilt 5–15° để tự nhiên |
| Color mapping | soft→white/light gray; sharp→black; heavy→dark red/black thick; echo→gray với outline; whisper→light gray italic; impact→black với red outline |
| Placement | Tại nguồn âm thanh, hơi nghiêng về phía chuyển động |

---

## GROUP F — CONTINUITY RULES

### PANEL-R26 — Character Visual Consistency (Bắt buộc)
Mỗi panel chứa nhân vật PHẢI khớp với **character sheet reference**:

Checklist cho mỗi character appearance:
- [ ] Outfit đúng (trừ khi scene thay đổi trang phục)
- [ ] Tóc: màu, kiểu, độ dài đúng
- [ ] Đặc điểm nhận dạng (sẹo, phụ kiện, cultivation marks) có mặt
- [ ] `visual_anchor` từ beat được thể hiện rõ trong panel
- [ ] Chiều cao tương đối đúng so với nhân vật khác

Nếu deviation: khai báo trong `consistency_notes` VÀ `rendering.character_consistency_override` với lý do.

### PANEL-R27 — Lighting Continuity Within Scene
**Trigger:** `continuity.same_location_as_previous = true`

Quy tắc:
- Light source direction PHẢI giống panel trước trong cùng scene
- Shadow direction: nhất quán
- NGOẠI LỆ: nếu time_of_day thay đổi hoặc có lighting event (đèn bật/tắt, sấm chớp)
- Khai báo: `environment.lighting.direction` = left / right / top / back / ambient / none

### PANEL-R28 — Props and Environment Continuity
Trong cùng một scene (cùng cluster):
- Props được giới thiệu ở panel đầu phải **consistent** ở panels sau
- Trạng thái môi trường (cửa mở/đóng, đèn sáng/tắt) phải nhất quán
- Nếu prop biến mất: phải có panel thể hiện việc nó được bỏ đi / di chuyển
- Background characters không được teleport giữa các panels

### PANEL-R29 — Panel Count Budget Per Page Unit
Định nghĩa: 1 **page unit** ≈ 1 screen height trên mobile (≈ 812px ở iPhone, ≈ 900px ở Android mid)

Quy tắc:
- 2–4 panels per page unit là optimal
- Maximum 6 panels trước khi cần visual break
- Tối thiểu 1 panel có size_weight ≥ 3 trong mỗi 4 panels liên tiếp (breathing room)
- Sau chuỗi 3+ action panels nhỏ: BẮT BUỘC có 1 panel wider để reset nhịp đọc

---

## GROUP G — SPECIAL PANEL TYPES

### PANEL-R30 — Splash Panel Rules
**Trigger:** `adaptation.panel_layout_hint = "single_splash"` HOẶC `"full_bleed"`

Requirements:
- Chiếm toàn bộ chiều rộng trang
- Height: 1.5× đến 3× standard panel height
- Không có panel khác share visual row
- Image generation aspect ratio: `9:16` hoặc `2:3`
- Text elements: tối thiểu, tối đa 1 narration box, không bubble chồng chéo
- PHẢI là moment có visual impact cao nhất trong beat

### PANEL-R31 — Inset Panel Specification
**Trigger:** `panel_geometry.is_inset = true`

Requirements:
- Chiếm 20–30% diện tích panel chứa (parent panel)
- Vị trí preferred: bottom-right → bottom-left → top-right → top-left (theo thứ tự ưu tiên)
- Border: thin white line (2px) + drop shadow (2px offset)
- Content: close-up face / specific detail — không phải wide shot
- Aspect ratio inset: thường 1:1 hoặc 4:3

### PANEL-R32 — Chapter Closing Panel
**Trigger:** Là panel cuối cùng của chapter

Requirements:
- size_weight: 4 hoặc 5 (tạo impact kết chương)
- Thường là `extreme_wide` hoặc `close` (emotional) — tùy ending tone
- Nếu ending tense/cliffhanger: không narration box, để image nói
- Nếu ending reflective: 1 narration box ngắn ở góc dưới
- Luôn khai báo `studio_decision.purpose` chứa `"chapter_close"`

### PANEL-R33 — Silent Panel (No Text)
Panels không có text element nào:

Quy tắc sử dụng:
- Sau emotional peak: 1 silent panel (breathing room)
- Visual metaphor panels: thường silent hoặc chỉ có narration_box mờ
- Action climax final result: thường silent
- **KHÔNG dùng** silent panel cho exposition hoặc dialogue beats

---

## GROUP H — AI IMAGE GENERATION DIRECTIVES

### PANEL-R34 — Positive Prompt Construction Order (BẮT BUỘC)
Prompt PHẢI theo cấu trúc này:

```
[art_style_tags], [shot_type], [subject_description], [pose_and_expression],
[environment_description], [lighting_description], [color_palette],
[quality_tags], [lora_trigger_words]
```

Ví dụ cụ thể:
```
manhua style, black and white ink, chinese xianxia comic, 
close-up shot, low angle,
young male, cold expression, dark robes, silver hair, sharp eyes,
standing by window, night rain outside, candle light interior,
dramatic rim lighting from left, dark shadows right side,
high contrast ink wash style, detailed linework, expressive brushwork,
<lora:co_chan_nhan_style:0.8>
```

### PANEL-R35 — Negative Prompt Defaults
Mọi panel PHẢI bao gồm negative prompt base:

```
low quality, blurry, deformed anatomy, extra limbs, missing fingers, 
bad hands, watermark, signature, text overlay [trừ khi được add sau],
inconsistent style, western comic style, 3D render, photorealistic,
duplicate characters, wrong proportions, floating limbs
```

Thêm theo context:
- Nếu indoor scene: "outdoor elements, sky, trees"  
- Nếu solo character: "multiple people, crowd"
- Nếu silhouette panel: "detailed face, color fill"

### PANEL-R36 — Character Description Injection
Khi nhân vật xuất hiện, inject vào positive prompt theo cấu trúc:

```
[character_name]: [age_appearance], [hair: color + length + style], 
[eye_color], [build], [outfit_full_description], [distinguishing_features]
```

Ví dụ Phương Nguyên:
```
Phuong Nguyen: young adult male appearance, black long hair tied up with jade pin,
cold sharp dark eyes, lean athletic build,
dark gray hanfu with wide sleeves, black inner robe, no accessories,
expressionless default face, aura of contained power
```

Ràng buộc: Character description PHẢI match `visual_anchor` từ beat + `outfit` từ panel character field.

### PANEL-R37 — Aspect Ratio Mapping
| Panel type | Aspect ratio | Lý do |
|---|---|---|
| Standard panel | 16:9 (landscape) hoặc 3:4 (portrait) | Flexible đọc dọc |
| Splash panel | 9:16 | Full mobile screen |
| Action strip | 16:5 | Horizontal sweep |
| Inset panel | 1:1 | Square close-up |
| Dialogue panel | 4:5 | Portrait emphasis on characters |
| Establishing wide | 2:1 | Panoramic environment |

### PANEL-R38 — Generation Dependency Order (Pipeline Priority)
Panels PHẢI được generate theo thứ tự:

1. **Priority 1**: Panels đầu tiên của mỗi nhân vật xuất hiện (establishes visual)
2. **Priority 2**: Establishing panels của mỗi location mới (establishes environment)
3. **Priority 3**: Tất cả panels còn lại (có thể reference Priority 1 & 2 để consistency)

Khai báo trong `generation_metadata.dependency_panels[]`: list panel_ids phải generate trước panel này.

### PANEL-R39 — LoRA Application Rules
Cho project Cổ Chân Nhân (co-chan-nhan):

- **Style LoRA** (manhua art style): apply ở weight 0.7–0.9, luôn include
- **Character LoRA** (nếu có): apply ở weight 0.5–0.7, chỉ include khi nhân vật xuất hiện
- **Effect LoRA** (cultivation aura, ink wash, etc.): apply ở weight 0.3–0.5, optional

Format: `<lora:lora_name:weight>` ở cuối positive prompt

### PANEL-R40 — Post-Processing Annotation
Một số elements KHÔNG được generate bằng AI mà phải add thủ công sau:
- Speech bubbles và text (add bằng lettering tool)
- SFX text overlay
- Panel borders và gutters
- Screen tone patterns (nếu dùng traditional manga screen tone style)
- Panel number / page number

Khai báo trong `rendering.post_processing_required[]` để pipeline biết không expect từ image gen.

---

## CONSTRAINT SUMMARY

```
BẮT BUỘC TUYỆT ĐỐI:
□ 180° axis rule phải consistent trong một scene
□ Character visual_anchor phải hiển thị trong panel
□ Bubble tail phải trỏ đúng vào speaker
□ Không speech_bubble cho internal/thought delivery
□ 3 tầng depth phải khai báo (ít nhất 2 có content)
□ Positive prompt phải theo đúng cấu trúc R34
□ Negative prompt base phải có mặt
□ Panel cuối chapter phải có size_weight ≥ 4
□ Flashback panel phải có visual cue (border, color)
□ Emotion peak panel không được merge với adjacent

KHUYẾN NGHỊ MẠNH:
□ Shot escalation khi dialogue intensifies
□ Match cut khi spatial_change
□ Silent panel sau emotional peak
□ Inset cho micro-reaction absorption
□ Splash cho chapter climax
□ Empty space ≥ 40% cho isolation/grief moments
```
