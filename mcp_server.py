#!/usr/bin/env python3
"""MCP server exposing render_short. Install:  pip install 'mcp[cli]'"""
import asyncio, json, os, tempfile
from pathlib import Path
from mcp.server.fastmcp import FastMCP

BLENDER = os.environ.get("BLENDER_BIN", "blender")
SCRIPT = Path(__file__).parent / "render_short.py"
OUT_DIR = Path(os.environ.get("SHORTS_OUTPUT_DIR", Path.home() / "shorts"))
OUT_DIR.mkdir(parents=True, exist_ok=True)

mcp = FastMCP("blender-shorts")


@mcp.tool()
async def render_short(
    title: str,
    segments: list[dict],
    duration: float = 25.0,
    fps: int = 24,
    resolution: str = "1080x1920",
    flee_segment: int = 1,
    hiker_count: int = 9,
) -> dict:
    """Render a short. segments = [{start, end, text}, ...]"""
    slug = "".join(c if c.isalnum() else "_" for c in title.lower())[:40]
    out = OUT_DIR / f"{slug}.mp4"

    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump({"title": title, "segments": segments,
                   "flee_segment": flee_segment, "hiker_count": hiker_count}, f)
        cfg = f.name

    try:
        proc = await asyncio.create_subprocess_exec(
            BLENDER, "-b", "-P", str(SCRIPT), "--",
            "--script", cfg, "--output", str(out),
            "--duration", str(duration), "--fps", str(fps),
            "--resolution", resolution,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
        )
        log_bytes, _ = await proc.communicate()
        log = log_bytes.decode("utf-8", errors="replace")
        if proc.returncode != 0 or not out.exists():
            return {"ok": False, "error": f"exit {proc.returncode}", "log": log[-2000:]}
        return {"ok": True, "output": str(out), "log": log[-1000:]}
    finally:
        os.unlink(cfg)


if __name__ == "__main__":
    mcp.run()
