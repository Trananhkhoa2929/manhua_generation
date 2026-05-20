# API Beat Architecture

## Pipeline Position

```text
chapter text
  -> api_segment Call 1: boundaries
  -> api_segment Call 2: enriched segments
  -> api_beat Call 1: story beats
  -> panel generation
```

## Input Contract

`api_beat` consumes enriched segment JSON with fields such as:

- `id`
- `text_vi`
- `narrative_mode`
- `emotional_tone`
- `tone_shift`
- `suggested_beat_count`
- `suggested_panel_count`
- `transition_in/out`

## Output Contract

`api_beat` emits BEAT SCHEMA v2:

- source trace
- beat type and purpose
- character visible/hidden emotion
- location/time/conflict
- dialogue with delivery type
- visual priority, shot mapping, SFX
- adaptation hints
- cluster assignment

## Why Separate Folder

Beat generation has different rules from segmentation:

- It can merge multiple segments into one beat.
- It can split one segment into multiple beats.
- It can add visual metaphor or silent-panel beats.
- It must prepare camera/layout hints for panel generation.

