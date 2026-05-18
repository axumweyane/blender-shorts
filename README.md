# blender-shorts

Headless Blender pipeline for Zack D. Films-style YouTube Shorts. Renders kinetic-typography 9:16 videos from a narration JSON.

## What it does

- Vertical 1080×1920 MP4 output
- Dark navy gradient background
- Beat-by-beat text reveals with letter-by-letter typewriter, slide-up, and fade
- Drifting snow particles
- Camera zoom-in on hero beats
- Screen-shake on impact lines
- Auto-fit: text scales down if it would overflow the frame

Everything is keyframed Python — no GUI needed.

## Files

```
render_short.py    Blender Python entry point, runs headless via `blender -b -P`
mcp_server.py      MCP wrapper so Claude Code can trigger renders as a tool
dyatlov.json       Example narration — Dyatlov Pass incident
hinterkaifeck.json Example narration — Hinterkaifeck murders
```

## Setup

Blender 4.0+ and Python 3.10+ required.

```bash
python3 -m venv .venv
.venv/bin/pip install 'mcp[cli]'
```

## Render a short

```bash
blender -b -P render_short.py -- \
  --script dyatlov.json \
  --output ~/shorts/dyatlov.mp4 \
  --duration 25
```

## Narration JSON schema

```json
{
  "title": "Hinterkaifeck",
  "snow": true,
  "snow_count": 110,
  "beats": [
    {
      "start": 0.0,
      "end": 2.5,
      "text": "March 1922.",
      "scale": 3.0,
      "hero": true,
      "impact": false,
      "color": [1.0, 0.85, 0.75],
      "typewriter": true
    }
  ]
}
```

- `scale` is a cap — text auto-shrinks if it would overflow the frame width
- `hero: true` triggers an ortho-scale zoom-in during that beat
- `impact: true` triggers a half-second decaying camera shake at the beat's start
- `color` is RGB 0–1; defaults to warm white
- `typewriter: false` disables the letter-by-letter reveal for that beat

## MCP usage

Register with Claude Code:

```bash
claude mcp add blender-shorts --scope user \
  /abs/path/.venv/bin/python /abs/path/mcp_server.py
```

Then in any Claude Code session, ask Claude to render a short with inline beats — the `render_short` tool drives the same pipeline.

## Render time

EEVEE on CPU at 1080×1920 with snow particles takes ~15–25 minutes per 25-second short on a typical desktop. GPU EEVEE or a Workbench fallback would be much faster.

## Audio

The renderer does not mux voiceover. Generate audio separately (ElevenLabs, etc.) and combine:

```bash
ffmpeg -i video.mp4 -i voice.wav -c:v copy -c:a aac final.mp4
```
