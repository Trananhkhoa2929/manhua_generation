# API Panel Architecture

`api_panel` consumes the canonical beat YAML from Step 3 and produces Step 4 panel YAML.

```text
input *_step3_beats.yaml
  -> run_panel_generation.py
  -> Web UI LLM
  -> *_step4_panels_raw.txt
  -> canonical *_step4_panels.yaml
```

The runner injects three pieces of context into the model:
- `CALL_1_PANEL_GENERATION.md`: task and hard output contract.
- `BEAT_TO_PANEL_RULES.md`: Beat -> Panel transformation rules.
- `CALL_1_SCHEMA.yaml`: required output schema.

The repair script is intentionally conservative: it normalizes valid YAML/JSON output and fixes panel sequencing, but it does not invent missing panel content.
