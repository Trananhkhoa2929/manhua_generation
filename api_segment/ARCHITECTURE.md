# API ARCHITECTURE — 2-CALL ORCHESTRATION

## Tổng quan

Xử lý một chapter từ text thô → segments enriched schema thông qua 2 call LLM tuần tự:

```
Input: Chapter text (thô, không có ranh giới)
         ↓
    CALL 1: Segment Boundary Detection
    (9 rule, JSON [id + text_vi])
         ↓
    CALL 2: Attribute Enrichment
    (YAML schema, JSON [id + 30+ attribute])
         ↓
Output: Array of enriched segments (ready cho beat generator)
```

---

## Why 2 calls, not 1?

| Aspek | 1 Call | 2 Calls |
|---|---|---|
| **Task type** | hybrid (boundary + analysis) | sequential (boundary then analysis) |
| **LLM reading pattern** | scattered focus | linear then deep |
| **Attribute quality** | ⚠️ lower (split attention) | ✅ higher (full focus per task) |
| **Token efficiency** | ✅ fewer tokens | slightly more, but better output |
| **Caching benefit** | no | ✅ prefix cache on system prompt |
| **Error handling** | hard to debug | ✅ can re-run Call 2 if needed |
| **Parallelization** | N/A | nope, sequential by design |

---

## File Structure

```
api/
├── CALL_1_SEGMENT_BOUNDARY_DETECTION.md    ← system prompt + spec
├── CALL_2_ATTRIBUTE_ENRICHMENT.md           ← system prompt + spec
├── ARCHITECTURE.md                          ← this file
├── client.py                                ← Python orchestrator
└── examples/
    ├── ch01_input.txt                       ← raw chapter
    ├── ch01_call1_output.json               ← Call 1 result
    └── ch01_call2_output.json               ← Call 2 result (final)
```

---

## Call Sequence

### Step 1: Load system prompts

```
SYSTEM_PROMPT_CALL1 = read_file("CALL_1_SEGMENT_BOUNDARY_DETECTION.md")
                      .extract_section("SYSTEM PROMPT")

SYSTEM_PROMPT_CALL2 = read_file("CALL_2_ATTRIBUTE_ENRICHMENT.md")
                      .extract_section("SYSTEM PROMPT")
```

Both are **static**, can be cached.

### Step 2: Call 1 — Boundary Detection

```
response_call1 = anthropic.messages.create(
  model="claude-3-5-sonnet-20241022",
  max_tokens=4096,
  system=SYSTEM_PROMPT_CALL1,
  messages=[{
    role="user",
    content=chapter_text  # raw text
  }]
)

segments_json = json.loads(response_call1.content[0].text)
# segments_json = [{id: "ch01_seg_01", text_vi: "..."}, ...]
```

**Output:** Array of segments with `id` + `text_vi` only.

### Step 3: Call 2 — Attribute Enrichment

```
response_call2 = anthropic.messages.create(
  model="claude-3-5-sonnet-20241022",
  max_tokens=8192,
  system=SYSTEM_PROMPT_CALL2,
  messages=[{
    role="user",
    content=json.dumps(segments_json)  # JSON from Call 1
  }]
)

segments_enriched = json.loads(response_call2.content[0].text)
# segments_enriched = [{id, chapter_id, text_vi, word_count, ..., special_notes}, ...]
```

**Output:** Full schema with 30+ attributes per segment.

### Step 4: Validate + Save

```
for segment in segments_enriched:
    validate(segment, SCHEMA)  # ensure all required fields
save_to_file(segments_enriched, f"ch{N}_segments_enriched.json")
```

---

## Caching Strategy (Anthropic API)

Both system prompts are **static across chapters** → use **prefix caching**:

```
Request headers:
- Content-Type: application/json
- X-API-Key: YOUR_KEY
- anthropic-beta: prompt-caching-2024-07-16

Body:
{
  "model": "claude-3-5-sonnet-20241022",
  "system": [
    {
      "type": "text",
      "text": SYSTEM_PROMPT_CALL1,
      "cache_control": {"type": "ephemeral"}  # ← cache this
    }
  ],
  "messages": [...]
}
```

**Benefit:** First chapter pays full cost, subsequent chapters 10% cost for system prompt.

---

## Error Handling

### Call 1 fails (boundary detection broken)

**Symptom:** Output is not valid JSON, or segments don't cover full text.

**Solution:**
1. Manually validate boundaries against 9 rules
2. Fix segment boundaries
3. Proceed to Call 2 with corrected JSON

### Call 2 fails (enrichment broken)

**Symptom:** Output missing attributes, wrong enum values, or invalid JSON.

**Solution:**
1. Re-run Call 2 alone (no need to re-run Call 1)
2. Check special_notes — may need manual intervention
3. If recurring, refine SYSTEM_PROMPT_CALL2 enum definitions

### Partial success (some segments enriched, some malformed)

**Solution:**
1. Extract valid segments
2. Find malformed ones
3. Run Call 2 again with only those segments
4. Merge results

---

## Performance Metrics (估计)

For a typical chapter (3000–5000 words):

| Metric | Call 1 | Call 2 | Total |
|---|---|---|---|
| Input tokens | ~800 | ~600 | 1400 |
| Output tokens | ~400 | ~1500 | 1900 |
| **Total tokens** | 1200 | 2100 | **3300** |
| Latency | ~2–3s | ~3–4s | **5–7s** |
| Cost (Claude 3.5 Sonnet) | ~$0.02 | ~$0.04 | **~$0.06** |
| Cost w/ prefix cache (ch2+) | ~$0.002 | ~$0.004 | **~$0.006** |

---

## File Links

- **System Prompts:** [CALL_1](CALL_1_SEGMENT_BOUNDARY_DETECTION.md), [CALL_2](CALL_2_ATTRIBUTE_ENRICHMENT.md)
- **Python Client:** [client.py](client.py)
- **Example Inputs/Outputs:** [examples/](examples/)
