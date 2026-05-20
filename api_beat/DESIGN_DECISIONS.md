# Beat Design Decisions

## Segment Is Not Beat

The expected ratio is not 1:1. A reference chapter may have 38 segments and 30 beats.

## Added Beats

Added beats are allowed when:

- an abstract idea needs a visual metaphor,
- an emotional peak needs a silent panel,
- a scene closure needs physical breathing room.

Every added beat must set:

- `source.is_added: true`
- `source.verbatim_text_vi: ""`
- `source.added_reason` with a concrete reason.

## Text Traceability

`source.verbatim_text_vi` exists because a split segment may produce multiple beats. The next call needs to know exactly which text belongs to each beat.

## Visible vs Hidden Emotion

`visible_emotion` is for drawing. It must be observable in face/body/gesture.

`hidden_emotion` is subtext. If there is no subtext, use an empty string.

## Visual Mapping

Camera is object-based:

```yaml
shot_mapping:
  - target: "Cận cảnh mắt Phương Nguyên"
    shot_type: "extreme_close"
    angle: "front"
```

This is more parseable than a loose camera list.

## Overlay Rules

- narration -> narration_box
- internal_monologue -> thought_bubble or caption
- dialogue -> speech_bubble
- visual_metaphor -> caption, narration_box, or none
- mixed -> mixed

