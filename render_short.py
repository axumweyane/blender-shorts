#!/usr/bin/env python3
"""Headless Blender renderer for kinetic-typography YouTube Shorts.

Run:  blender -b -P render_short.py -- --script narration.json --output out.mp4

JSON schema:
{
  "title": str,
  "snow": bool (default true),
  "snow_count": int (default 90),
  "beats": [
    {"start": s, "end": s, "text": str,
     "scale": float (cap, auto-shrinks to fit),
     "y": float (default 0),
     "color": [r, g, b] (optional),
     "hero": bool (camera zooms in during this beat),
     "impact": bool (camera shake at beat start),
     "typewriter": bool (default true — set false to disable letter-by-letter)}
  ]
}
"""
import bpy, sys, json, math, argparse, random


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--script", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--duration", type=float, default=25.0)
    p.add_argument("--fps", type=int, default=24)
    p.add_argument("--resolution", default="1080x1920")
    return p.parse_args(argv)


def clear_scene():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for block in (bpy.data.meshes, bpy.data.materials, bpy.data.curves, bpy.data.particles):
        for item in list(block):
            block.remove(item)
    # Clear any leftover frame-change handlers from previous runs
    for h in list(bpy.app.handlers.frame_change_pre):
        if getattr(h, "_typewriter", False):
            bpy.app.handlers.frame_change_pre.remove(h)


ORTHO_SCALE_WIDE = 18.0
ORTHO_SCALE_HERO = 14.5  # zoomed-in during hero beats
SAFE_WIDTH_FRACTION = 0.88


def frame_width(resolution_x, resolution_y, ortho_scale=ORTHO_SCALE_WIDE):
    return ortho_scale * (resolution_x / resolution_y)


def setup_render(fps, w, h, duration, output):
    s = bpy.context.scene
    engines = [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
    s.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in engines else "BLENDER_EEVEE"
    s.render.resolution_x, s.render.resolution_y, s.render.fps = w, h, fps
    s.frame_start, s.frame_end = 1, int(duration * fps)
    s.render.image_settings.file_format = "FFMPEG"
    s.render.ffmpeg.format = "MPEG4"
    s.render.ffmpeg.codec = "H264"
    s.render.ffmpeg.constant_rate_factor = "MEDIUM"
    s.render.filepath = output
    s.view_settings.view_transform = "Filmic"
    s.view_settings.look = "Medium High Contrast"
    return s


def setup_world_gradient():
    w = bpy.context.scene.world
    w.use_nodes = True
    nt = w.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    coord = nt.nodes.new("ShaderNodeTexCoord")
    grad = nt.nodes.new("ShaderNodeTexGradient")
    grad.gradient_type = "LINEAR"
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.003, 0.005, 0.015, 1)
    ramp.color_ramp.elements[1].color = (0.04, 0.06, 0.10, 1)
    bg = nt.nodes.new("ShaderNodeBackground")
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(coord.outputs["Generated"], grad.inputs["Vector"])
    nt.links.new(grad.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])


def setup_camera(scene):
    bpy.ops.object.camera_add(location=(0, -20, 0), rotation=(math.radians(90), 0, 0))
    cam = bpy.context.object
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = ORTHO_SCALE_WIDE
    cam.data.keyframe_insert("ortho_scale", frame=1)
    cam.data.keyframe_insert("ortho_scale", frame=scene.frame_end)
    scene.camera = cam
    return cam


def emissive_material(name, color, emit=4.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    if "Emission Color" in b.inputs:
        b.inputs["Emission Color"].default_value = (*color, 1)
    else:
        b.inputs["Emission"].default_value = (*color, 1)
    b.inputs["Emission Strength"].default_value = emit
    m.blend_method = "BLEND"
    return m


def add_text_beat(content, frame_in, frame_out, scale=1.0, y_offset=0,
                  color=(1, 0.97, 0.90), fps=24, max_width=9.0,
                  typewriter=True):
    bpy.ops.object.text_add(location=(0, 0, y_offset))
    o = bpy.context.object
    o.data.body = content
    o.data.align_x = "CENTER"
    o.data.align_y = "CENTER"
    o.data.extrude = 0.0
    o.rotation_euler = (math.radians(90), 0, 0)

    o.scale = (1, 1, 1)
    bpy.context.view_layer.update()
    natural_w = max(o.dimensions.x, 0.001)
    final_scale = min(scale, max_width / natural_w)
    o.scale = (final_scale,) * 3

    mat = emissive_material(f"TM_{content[:6]}", color)
    o.data.materials.append(mat)
    alpha = mat.node_tree.nodes["Principled BSDF"].inputs["Alpha"]

    fade = max(3, int(fps * 0.18))
    slide = 0.6

    o.location.z = y_offset - slide
    o.keyframe_insert("location", frame=frame_in)
    o.location.z = y_offset
    o.keyframe_insert("location", frame=frame_in + fade)
    o.keyframe_insert("location", frame=frame_out - fade)
    o.location.z = y_offset + slide * 0.4
    o.keyframe_insert("location", frame=frame_out)

    for f, v in [(max(1, frame_in - 1), 0), (frame_in, 0),
                 (frame_in + fade, 1),
                 (frame_out - fade, 1), (frame_out, 0)]:
        alpha.default_value = v
        alpha.keyframe_insert("default_value", frame=f)

    if typewriter and len(content) > 1:
        # Reveal duration: ~0.4 frames per character, min 6, capped at half the beat hold
        reveal_frames = min(max(6, int(len(content) * 0.4)),
                            max(6, (frame_out - frame_in) // 2))
        o["tw_target"] = content
        o["tw_start"] = frame_in
        o["tw_end"] = frame_in + reveal_frames
        # Stash the original body so we can restore on cleanup
        o.data.body = ""

    return o


def install_typewriter_handler():
    def update_typewriter(scene):
        f = scene.frame_current
        for obj in scene.objects:
            if obj.type != "FONT":
                continue
            target = obj.get("tw_target")
            if target is None:
                continue
            tw_start = obj.get("tw_start", 0)
            tw_end = obj.get("tw_end", 0)
            if f < tw_start:
                obj.data.body = ""
            elif f >= tw_end or tw_end <= tw_start:
                obj.data.body = target
            else:
                progress = (f - tw_start) / (tw_end - tw_start)
                n = max(1, int(round(len(target) * progress)))
                obj.data.body = target[:n]

    update_typewriter._typewriter = True
    bpy.app.handlers.frame_change_pre.append(update_typewriter)


def animate_hero_zoom(cam, frame_in, frame_out, fps):
    """Push ortho_scale from wide → tight → wide over the beat."""
    settle = max(4, int(fps * 0.2))
    cam.data.ortho_scale = ORTHO_SCALE_WIDE
    cam.data.keyframe_insert("ortho_scale", frame=frame_in)
    cam.data.ortho_scale = ORTHO_SCALE_HERO
    cam.data.keyframe_insert("ortho_scale", frame=frame_in + settle)
    cam.data.keyframe_insert("ortho_scale", frame=frame_out - settle)
    cam.data.ortho_scale = ORTHO_SCALE_WIDE
    cam.data.keyframe_insert("ortho_scale", frame=frame_out)


def animate_impact_shake(cam, start_frame, fps, magnitude=0.22, seed=0):
    """Decaying random shake at the impact moment."""
    frames = int(fps * 0.5)  # 0.5s of shake
    rng = random.Random(seed)
    cam.location.x = 0
    cam.location.z = 0
    cam.keyframe_insert("location", frame=max(1, start_frame - 1))
    for i in range(frames):
        decay = (1 - i / frames) ** 2
        cam.location.x = rng.uniform(-magnitude, magnitude) * decay
        cam.location.z = rng.uniform(-magnitude, magnitude) * decay
        cam.keyframe_insert("location", frame=start_frame + i)
    cam.location.x = 0
    cam.location.z = 0
    cam.keyframe_insert("location", frame=start_frame + frames)


def add_snow_field(scene, count=90, seed=42, fall_speed_range=(1.2, 2.4)):
    rng = random.Random(seed)
    fps = scene.render.fps
    duration_frames = scene.frame_end
    duration_s = duration_frames / fps

    snow_mat = emissive_material("SnowMat", (1, 1, 1), emit=1.2)

    for i in range(count):
        x = rng.uniform(-5.5, 5.5)
        y = rng.uniform(-1, 4)
        size = rng.uniform(0.04, 0.10)
        # Wider z_start range to keep field populated as faster snow exits frame
        z_start = rng.uniform(-9, 40)
        fall = rng.uniform(*fall_speed_range)
        sway = rng.uniform(-0.4, 0.4)

        bpy.ops.mesh.primitive_ico_sphere_add(radius=size, subdivisions=1, location=(x, y, z_start))
        sf = bpy.context.object
        sf.name = f"S{i:03d}"
        sf.data.materials.append(snow_mat)
        sf.keyframe_insert("location", frame=1)
        sf.location.z -= fall * duration_s
        sf.location.x += sway
        sf.keyframe_insert("location", frame=duration_frames)


def main():
    a = parse_args()
    w, h = map(int, a.resolution.split("x"))
    with open(a.script) as f:
        data = json.load(f)

    clear_scene()
    scene = setup_render(a.fps, w, h, a.duration, a.output)
    setup_world_gradient()
    cam = setup_camera(scene)

    bpy.ops.object.light_add(type="SUN", location=(0, -5, 10))
    bpy.context.object.data.energy = 0.6
    bpy.context.object.data.color = (0.7, 0.8, 1.0)

    if data.get("snow", True):
        add_snow_field(scene, count=data.get("snow_count", 90))

    wide_max = frame_width(w, h, ORTHO_SCALE_WIDE) * SAFE_WIDTH_FRACTION
    hero_max = frame_width(w, h, ORTHO_SCALE_HERO) * SAFE_WIDTH_FRACTION

    shake_seed = 0
    for beat in data["beats"]:
        frame_in = int(beat["start"] * a.fps)
        frame_out = int(beat["end"] * a.fps)
        beat_max = hero_max if beat.get("hero") else wide_max
        if beat.get("impact"):
            beat_max -= 0.5  # leave margin for camera shake offsets
        add_text_beat(
            beat["text"], frame_in, frame_out,
            scale=beat.get("scale", 1.0),
            y_offset=beat.get("y", 0),
            color=tuple(beat.get("color", [1, 0.97, 0.90])),
            fps=a.fps, max_width=beat_max,
            typewriter=beat.get("typewriter", True),
        )
        if beat.get("hero"):
            animate_hero_zoom(cam, frame_in, frame_out, a.fps)
        if beat.get("impact"):
            shake_seed += 1
            animate_impact_shake(cam, frame_in, a.fps, seed=shake_seed)

    install_typewriter_handler()

    bpy.ops.render.render(animation=True)
    print(f"[render_short] wrote {a.output}")


if __name__ == "__main__":
    main()
