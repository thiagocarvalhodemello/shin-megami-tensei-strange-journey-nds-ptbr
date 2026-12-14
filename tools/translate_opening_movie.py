"""
Translate the opening MobiClip FMV (Snd/001.mods) of Shin Megami Tensei: Strange Journey (USA)
into crisp, high-legibility PT-BR:
  1. Removes the original hardcoded English captions cleanly (pure black fill on black scenes,
     tight smooth edge-interpolated delogo on animated backgrounds).
  2. Renders ultra-sharp Georgia Bold serif PT-BR captions with crisp 1px black outline,
     red metallic gradient on emphasized words ('Terra da Ruína', 'jornada'), and frame-accurate
     left-to-right wipe-in and fade-out animations matching the original video.
  3. Outputs build/op_frames_ptbr/frame_%04d.png and visual verification sheets.
"""

import os
import struct
import subprocess
from PIL import Image, ImageDraw, ImageFont

ORIG_DIR = "build/op_frames_orig"
CLEAN_DIR = "build/op_frames_clean"
OUT_DIR = "build/op_frames_ptbr"
TOTAL_FRAMES = 3060
W, H = 256, 192

FONT_BOLD = r"C:\Windows\Fonts\georgiab.ttf"

# ---------------------------------------------------------------------------
# 1. Exact English text erasure regions (x, y, w, h, f_start, f_end, mode)
#    mode = 'black' -> pure (0,0,0) fill; mode = 'delogo' -> smooth edge interpolation
# ---------------------------------------------------------------------------
ERASE_REGIONS = [
    # C1: "The outset of the 21st century..." on pure black
    (12, 86, 234, 28, 70, 236, "black"),
    # C2: "Earth is a planet" / "teeming with life."
    (44, 76, 124, 25, 272, 532, "delogo"),
    (78, 110, 126, 25, 326, 532, "delogo"),
    # C3: "Mankind, 7 billion strong," / "continued to prosper."
    (20, 74, 180, 24, 622, 1058, "delogo"),
    (36, 106, 152, 24, 745, 1058, "delogo"),
    # C4: "However..."
    (74, 84, 112, 24, 1084, 1188, "delogo"),
    # C5: 3 lines ("This prosperity had a price." / "To a species unable to halt" / "the environment's destruction...")
    (4, 45, 198, 24, 1158, 1458, "delogo"),
    (4, 81, 196, 24, 1244, 1458, "delogo"),
    (4, 117, 228, 24, 1296, 1458, "delogo"),
    # C6: "The Land of Ruin" / "would inevitably appear."
    (18, 67, 154, 27, 1492, 1885, "delogo"),
    (48, 103, 172, 24, 1610, 1885, "delogo"),
    # C7: "Even so..." on black (1918..1972), then full 2 lines on blizzard (1973..2162)
    (10, 72, 86, 25, 1918, 1972, "black"),
    (10, 72, 222, 25, 1973, 2162, "delogo"),
    (12, 100, 198, 25, 2022, 2162, "delogo"),
    # C8: "A brave few begin their mission..."
    (6, 80, 220, 25, 2172, 2365, "delogo"),
    # C9: "To the enigmatic Land of Ruin."
    (8, 87, 210, 26, 2374, 2555, "delogo"),
    # C10: "Little realizing this harsh journey" / "will decide man's fate..."
    (2, 74, 250, 33, 2572, 2948, "delogo"),
    (4, 108, 180, 26, 2680, 2948, "delogo"),
    # C10 final black screen: "Little..." faded, red "journey" on pure black (2949..3015)
    (2, 72, 252, 66, 2949, 3018, "black"),
]


def load_font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT_BOLD, size)


def measure_segments(segments: list[tuple[str, int, str]]) -> tuple[int, int]:
    """Return (total_width, max_height) for a list of (text, font_size, style) segments."""
    dummy = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    total_w = 0
    max_h = 0
    for text, fsize, _ in segments:
        f = load_font(fsize)
        adv = int(round(dummy.textlength(text, font=f)))
        bbox = dummy.textbbox((0, 0), text, font=f)
        h = bbox[3] - bbox[1]
        total_w += adv
        if h > max_h:
            max_h = h
    return total_w, max_h


def render_line_rgba(
    segments: list[tuple[str, int, str]],
    x_pos: int | None,
    y_baseline: int,
    outline_px: int = 1,
) -> tuple[Image.Image, int, int]:
    """Render a full 256x192 RGBA overlay layer for one line of crisp PT-BR text.
    Returns (layer_rgba, x_start, x_end) for left-to-right wipe masking.
    """
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dummy = ImageDraw.Draw(layer)

    total_w, _ = measure_segments(segments)
    if x_pos is None:
        cur_x = (W - total_w) // 2
    else:
        cur_x = x_pos
    x_start = cur_x

    # Render each segment cleanly onto the layer
    for text, fsize, style in segments:
        font = load_font(fsize)
        # Render glyph mask on a tight high-contrast alpha buffer
        seg_w = int(round(dummy.textlength(text, font=font))) + 12
        seg_h = fsize + 16
        glyph_mask = Image.new("L", (seg_w, seg_h), 0)
        gd = ImageDraw.Draw(glyph_mask)
        # Draw at baseline anchor 'ls' so mixed sizes (normal + large red) align perfectly on baseline!
        base_y = fsize + 4
        gd.text((4, base_y), text, font=font, fill=255, anchor="ls")

        # Slightly sharpen anti-aliased edges for maximum crispness on 256x192 NDS LCD
        # Boost mid-high alpha pixels so stems stay solid and crisp after MobiClip compression
        gm_px = glyph_mask.load()
        for yy in range(seg_h):
            for xx in range(seg_w):
                a = gm_px[xx, yy]
                if a > 0:
                    # Crisp gamma curve: darken faint haze (<45), solidify core (>120)
                    if a < 40:
                        gm_px[xx, yy] = int(a * 0.5)
                    elif a > 165:
                        gm_px[xx, yy] = 255
                    else:
                        gm_px[xx, yy] = min(255, int((a - 20) * 1.45))

        # Build crisp 1px 8-directional solid black outline + subtle 1px drop shadow
        outline_mask = Image.new("L", (seg_w, seg_h), 0)
        om_px = outline_mask.load()
        offsets = [
            (-1, -1), (0, -1), (1, -1),
            (-1,  0),          (1,  0),
            (-1,  1), (0,  1), (1,  1),
            (1, 2), (2, 1),  # subtle crisp drop shadow
        ]
        if outline_px >= 2:
            offsets += [(-2, 0), (2, 0), (0, -2), (0, 2)]

        for yy in range(seg_h):
            for xx in range(seg_w):
                a = gm_px[xx, yy]
                if a > 50:
                    for ox, oy in offsets:
                        nx, ny = xx + ox, yy + oy
                        if 0 <= nx < seg_w and 0 <= ny < seg_h:
                            val = 235 if (ox, oy) not in ((1, 2), (2, 1)) else 150
                            if val > om_px[nx, ny]:
                                om_px[nx, ny] = val

        # Build colored fill image
        fill_img = Image.new("RGBA", (seg_w, seg_h), (0, 0, 0, 0))
        fi_px = fill_img.load()
        # Find actual vertical glyph span for vertical gradient
        y_min, y_max = seg_h, 0
        for yy in range(seg_h):
            for xx in range(seg_w):
                if gm_px[xx, yy] > 80:
                    if yy < y_min:
                        y_min = yy
                    if yy > y_max:
                        y_max = yy
        span = max(1, y_max - y_min)

        for yy in range(seg_h):
            t = max(0.0, min(1.0, (yy - y_min) / span))
            if style == "red":
                # Vivid crimson-vermilion gradient like original "Land of Ruin" & "journey"
                r = int(255 - 35 * t)
                g = int(82 - 62 * t)
                b = int(68 - 52 * t)
            elif style == "white_bright":
                r, g, b = 255, 255, 255
            else:
                # Subtle bright silver-white top-to-bottom sheen for razor readability
                v = int(255 - 18 * t)
                r, g, b = v, v, v
            for xx in range(seg_w):
                a = gm_px[xx, yy]
                if a > 0:
                    fi_px[xx, yy] = (r, g, b, a)

        # Composite outline then fill onto a temporary segment RGBA image
        seg_rgba = Image.new("RGBA", (seg_w, seg_h), (0, 0, 0, 0))
        black_img = Image.new("RGBA", (seg_w, seg_h), (0, 0, 0, 255))
        black_img.putalpha(outline_mask)
        seg_rgba = Image.alpha_composite(seg_rgba, black_img)
        seg_rgba = Image.alpha_composite(seg_rgba, fill_img)

        paste_x = cur_x - 4
        paste_y = y_baseline - base_y
        layer.alpha_composite(seg_rgba, (paste_x, paste_y))
        cur_x += int(round(dummy.textlength(text, font=font)))

    return layer, max(0, x_start - 3), min(W, cur_x + 4)


def apply_wipe_and_alpha(layer: Image.Image, x_start: int, x_end: int, wipe_t: float, alpha_t: float) -> Image.Image:
    """Apply smooth left-to-right wipe (0..1) and overall opacity (0..1) to an RGBA text layer."""
    if alpha_t <= 0.001 or wipe_t <= 0.001:
        return Image.new("RGBA", (W, H), (0, 0, 0, 0))
    if wipe_t >= 0.999 and alpha_t >= 0.999:
        return layer

    out = layer.copy()
    r, g, b, a = out.split()
    a_px = a.load()
    feather = 10.0
    wipe_x = x_start + wipe_t * (x_end - x_start + feather)
    for y in range(H):
        for x in range(W):
            av = a_px[x, y]
            if av == 0:
                continue
            if wipe_t < 0.999:
                if x >= wipe_x:
                    a_px[x, y] = 0
                    continue
                elif x > wipe_x - feather:
                    w_fac = (wipe_x - x) / feather
                else:
                    w_fac = 1.0
            else:
                w_fac = 1.0
            a_px[x, y] = int(av * w_fac * alpha_t)
    return Image.merge("RGBA", (r, g, b, a))


def build_captions():
    """Define all PT-BR caption elements with exact frame timings and pre-rendered crisp layers.
    Each item is a dict:
      segments: list[(text, font_size, style)]
      x: int | None (None = horizontally centered)
      y: int (baseline Y coordinate in 256x192)
      f_in: int (start of wipe-in)
      f_full: int (end of wipe-in; if == f_in, pop/quick-fade in)
      f_fade: int (start of fade-out)
      f_out: int (end of fade-out)
      fade_in_only: bool (optional, use alpha fade-in instead of wipe)
    """
    specs = [
        # 1. "The outset of the 21st century..." -> "No alvorecer do século XXI..."
        {
            "name": "C1",
            "segments": [("No alvorecer do século XXI...", 13, "white")],
            "x": None, "y": 103,
            "f_in": 76, "f_full": 118, "f_fade": 215, "f_out": 230,
        },
        # 2. "Earth is a planet" / "teeming with life."
        {
            "name": "C2_L1",
            "segments": [("A Terra é um planeta", 13, "white")],
            "x": 38, "y": 94,
            "f_in": 275, "f_full": 322, "f_fade": 505, "f_out": 528,
        },
        {
            "name": "C2_L2",
            "segments": [("repleto de vida.", 13, "white")],
            "x": 98, "y": 130,
            "f_in": 330, "f_full": 375, "f_fade": 505, "f_out": 528,
        },
        # 3. "Mankind, 7 billion strong," / "continued to prosper."
        {
            "name": "C3_L1",
            "segments": [("A humanidade, com 7 bilhões,", 13, "white")],
            "x": 22, "y": 91,
            "f_in": 628, "f_full": 668, "f_fade": 1054, "f_out": 1057,
        },
        {
            "name": "C3_L2",
            "segments": [("continuou a prosperar.", 13, "white")],
            "x": 44, "y": 124,
            "f_in": 750, "f_full": 798, "f_fade": 1054, "f_out": 1057,
        },
        # 4. "However..." -> "Porém..."
        {
            "name": "C4",
            "segments": [("Porém...", 15, "white")],
            "x": None, "y": 102,
            "f_in": 1087, "f_full": 1091, "f_fade": 1146, "f_out": 1180,
            "fade_in_only": True,
        },
        # 5. "This prosperity had a price." / "To a species unable to halt" / "the environment's destruction..."
        {
            "name": "C5_L1",
            "segments": [("Essa prosperidade teve um preço.", 12, "white")],
            "x": 10, "y": 62,
            "f_in": 1164, "f_full": 1210, "f_fade": 1420, "f_out": 1450,
        },
        {
            "name": "C5_L2",
            "segments": [("Para uma espécie incapaz de deter", 12, "white")],
            "x": 10, "y": 98,
            "f_in": 1250, "f_full": 1299, "f_fade": 1420, "f_out": 1450,
        },
        {
            "name": "C5_L3",
            "segments": [("a destruição do meio ambiente...", 12, "white")],
            "x": 10, "y": 134,
            "f_in": 1300, "f_full": 1365, "f_fade": 1420, "f_out": 1450,
        },
        # 6. "The Land of Ruin" / "would inevitably appear."
        {
            "name": "C6_L1",
            "segments": [("A ", 13, "white"), ("Terra da Ruína", 17, "red")],
            "x": 28, "y": 88,
            "f_in": 1498, "f_full": 1550, "f_fade": 1848, "f_out": 1878,
        },
        {
            "name": "C6_L2",
            "segments": [("inevitavelmente surgiria.", 13, "white")],
            "x": 54, "y": 122,
            "f_in": 1617, "f_full": 1700, "f_fade": 1848, "f_out": 1878,
        },
        # 7. "Even so...   mankind, desperate" / "for salvation, clung to hope."
        {
            "name": "C7_L1a",
            "segments": [("Ainda assim...", 12, "white")],
            "x": 14, "y": 92,
            "f_in": 1921, "f_full": 1945, "f_fade": 2138, "f_out": 2158,
        },
        {
            "name": "C7_L1b",
            "segments": [("a humanidade,", 12, "white")],
            "x": 116, "y": 92,
            "f_in": 1992, "f_full": 2028, "f_fade": 2138, "f_out": 2158,
        },
        {
            "name": "C7_L2",
            "segments": [("desesperada, apegou-se à esperança.", 12, "white")],
            "x": 14, "y": 118,
            "f_in": 2028, "f_full": 2068, "f_fade": 2138, "f_out": 2158,
        },
        # 8. "A brave few begin their mission..."
        {
            "name": "C8",
            "segments": [("Alguns bravos iniciam sua missão...", 12, "white")],
            "x": None, "y": 98,
            "f_in": 2178, "f_full": 2235, "f_fade": 2332, "f_out": 2358,
        },
        # 9. "To the enigmatic Land of Ruin."
        {
            "name": "C9",
            "segments": [("Rumo à enigmática Terra da Ruína.", 12, "white")],
            "x": None, "y": 105,
            "f_in": 2378, "f_full": 2442, "f_fade": 2525, "f_out": 2548,
        },
        # 10. "Little realizing this harsh journey" / "will decide man's fate..."
        # Split C10 L1 into white prefix (fades at 2925..2955) and red "jornada" (stays until 2960..3008!)
        {
            "name": "C10_L1_white",
            "segments": [("Mal sabendo que esta dura", 12, "white")],
            "x": 6, "y": 97,
            "f_in": 2578, "f_full": 2635, "f_fade": 2925, "f_out": 2955,
        },
        {
            "name": "C10_L1_red",
            "segments": [("jornada", 17, "red")],
            "x": 179, "y": 97,
            "f_in": 2635, "f_full": 2658, "f_fade": 2960, "f_out": 3008,
        },
        {
            "name": "C10_L2",
            "segments": [("decidirá o destino humano...", 12, "white")],
            "x": 8, "y": 126,
            "f_in": 2685, "f_full": 2742, "f_fade": 2925, "f_out": 2955,
        },
    ]

    # Pre-render all layers and validate pixel bounds
    built = []
    for sp in specs:
        w, h = measure_segments(sp["segments"])
        layer, xs, xe = render_line_rgba(sp["segments"], sp["x"], sp["y"])
        print(f"  {sp['name']:14s}: width={w:3d}px, x=[{xs:3d}..{xe:3d}], frames=[{sp['f_in']}..{sp['f_out']}]")
        assert xe <= W - 2, f"Caption {sp['name']} overflows right edge: xe={xe}"
        assert xs >= 0, f"Caption {sp['name']} overflows left edge: xs={xs}"
        sp2 = dict(sp)
        sp2["layer"] = layer
        sp2["xs"] = xs
        sp2["xe"] = xe
        built.append(sp2)
    return built


def clean_frames_with_ffmpeg():
    """Run system ffmpeg with exact per-interval delogo / drawbox filters on build/op_frames_orig -> build/op_frames_clean."""
    os.makedirs(CLEAN_DIR, exist_ok=True)
    filters = []
    for x, y, w, h, f0, f1, mode in ERASE_REGIONS:
        # ffmpeg frame index `n` is 0-based while frame_%04d.png is 1-based!
        n0 = f0 - 1
        n1 = f1 - 1
        if mode == "black":
            filters.append(f"drawbox=x={x}:y={y}:w={w}:h={h}:color=black:t=fill:enable='between(n,{n0},{n1})'")
        else:
            # Clamp delogo box strictly inside 1..W-2, 1..H-2 so ffmpeg delogo never complains about edge pixels
            dx = max(1, x)
            dy = max(1, y)
            dw = min(w, W - 2 - dx)
            dh = min(h, H - 2 - dy)
            filters.append(f"delogo=x={dx}:y={dy}:w={dw}:h={dh}:enable='between(n,{n0},{n1})'")

    vf = ",".join(filters)
    cmd = [
        "ffmpeg", "-y", "-v", "warning",
        "-framerate", "30",
        "-i", os.path.join(ORIG_DIR, "frame_%04d.png"),
        "-vf", vf,
        os.path.join(CLEAN_DIR, "frame_%04d.png"),
    ]
    print("Cleaning original English captions with ffmpeg delogo/drawbox...")
    subprocess.run(cmd, check=True)
    print("Clean plate frames generated in", CLEAN_DIR)


def render_all_frames(captions):
    os.makedirs(OUT_DIR, exist_ok=True)
    print(f"Rendering PT-BR crisp captions across {TOTAL_FRAMES} frames...")
    for f in range(1, TOTAL_FRAMES + 1):
        active = [c for c in captions if c["f_in"] <= f <= c["f_out"]]
        src_path = os.path.join(CLEAN_DIR, f"frame_{f:04d}.png")
        dst_path = os.path.join(OUT_DIR, f"frame_{f:04d}.png")
        if not active:
            # Fast copy without re-encoding if no caption is active
            with open(src_path, "rb") as sf, open(dst_path, "wb") as df:
                df.write(sf.read())
            continue

        base = Image.open(src_path).convert("RGBA")
        for c in active:
            # Compute wipe & fade progress
            if c.get("fade_in_only"):
                wipe_t = 1.0
                if f < c["f_full"]:
                    alpha_in = (f - c["f_in"] + 1) / max(1, (c["f_full"] - c["f_in"] + 1))
                else:
                    alpha_in = 1.0
            else:
                alpha_in = 1.0
                if f < c["f_full"]:
                    wipe_t = (f - c["f_in"] + 1) / max(1, (c["f_full"] - c["f_in"] + 1))
                else:
                    wipe_t = 1.0

            if f > c["f_fade"]:
                alpha_out = max(0.0, 1.0 - (f - c["f_fade"]) / max(1, (c["f_out"] - c["f_fade"])))
            else:
                alpha_out = 1.0

            alpha_t = min(alpha_in, alpha_out)
            ov = apply_wipe_and_alpha(c["layer"], c["xs"], c["xe"], wipe_t, alpha_t)
            base = Image.alpha_composite(base, ov)

        base.convert("RGB").save(dst_path, compress_level=1)
        if f % 500 == 0:
            print(f"  rendered {f}/{TOTAL_FRAMES}...")
    print("All PT-BR frames rendered cleanly!")


def make_preview_sheets():
    """Generate a high-res showcase sheet of all 10 captions + final red 'jornada'."""
    sample_frames = [
        150,   # C1
        420,   # C2
        840,   # C3
        1120,  # C4
        1390,  # C5
        1740,  # C6
        1955,  # C7a (black)
        2100,  # C7 full
        2280,  # C8
        2460,  # C9
        2800,  # C10 full
        2965,  # C10 red jornada on black
    ]
    cols = 4
    rows = (len(sample_frames) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * W, rows * H), (0, 0, 0))
    draw = ImageDraw.Draw(sheet)
    for i, f in enumerate(sample_frames):
        im = Image.open(os.path.join(OUT_DIR, f"frame_{f:04d}.png"))
        x = (i % cols) * W
        y = (i // cols) * H
        sheet.paste(im, (x, y))
        draw.rectangle([x, y, x + 50, y + 13], fill=(0, 0, 0))
        draw.text((x + 2, y + 1), f"f={f}", fill=(255, 255, 0))
    out_p = "build/op_ptbr_preview.png"
    sheet.save(out_p)
    print("Saved visual preview sheet:", out_p)


def calc_vfield(vid: bytes) -> bytes:
    """Compute exact 16-bit aligned MobiClip video field boundary (from RBSP stop bit,
    matching mobipeg/libavformat/modsenc.c and retail DS MobiClip decoder stop offset).
    """
    e = len(vid)
    while e > 0 and vid[e - 1] == 0:
        e -= 1
    if e == 0:
        vfield = 0
    else:
        lb = vid[e - 1]
        kk = 0
        while not ((lb >> kk) & 1):
            kk += 1
        mb_bits = (e - 1) * 8 + (7 - kk)
        vfield = ((mb_bits + 1 + 15) // 16) * 2
    if vfield <= len(vid):
        return vid[:vfield]
    return vid + b"\x00" * (vfield - len(vid))


def _probe_stream_packet_sizes(ffprobe_exe: str, mods_path: str) -> tuple[list[int], list[int]]:
    r = subprocess.run(
        [ffprobe_exe, "-v", "error", "-show_entries", "packet=stream_index,size", "-of", "csv=p=0", mods_path],
        capture_output=True, text=True, check=True,
    )
    v_sizes, a_sizes = [], []
    for line in r.stdout.splitlines():
        if not line.strip():
            continue
        si, sz = line.split(",")
        if si == "0":
            v_sizes.append(int(sz))
        else:
            a_sizes.append(int(sz))
    return v_sizes, a_sizes


def encode_mods(
    orig_mods: str = "build/001_orig.mods",
    out_mods: str = "build/001_ptbr.mods",
    mobipeg_ffmpeg: str = "build/mobipeg/ffmpeg.exe",
    mobipeg_ffprobe: str = "build/mobipeg/ffprobe.exe",
    qp: int = 18,
    preset: str | None = None,
    x264_params: str | None = None,
):
    """Encode build/op_frames_ptbr/ into DS MobiClip MODSN3 (YCgCo) using mobipeg's own
    real MobiClip decoder (`mods_enc_video_split` via 4-byte suffix) for exact video-end
    boundaries, then splice 100% bit-exact original vx_audio packets + 6,248-byte SX codebook.
    """
    vtmp_mods = out_mods + ".vtmp.mods"
    cmd = [
        mobipeg_ffmpeg, "-y", "-v", "warning",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", "30", "-i", "pipe:0",
        "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
        "-map", "0:v:0", "-map", "1:a:0",
        "-vf", "format=gbrp,ycgco,mergeplanes=0x000102:yuv444p,format=yuv420p",
        "-c:v", "mobiclip", "-mobiclip", "2", "-moflex", "0", "-qp", str(qp),
    ]
    if preset:
        cmd += ["-preset", preset]
    if x264_params:
        cmd += ["-x264-params", x264_params]
    cmd += [
        "-g", "100000", "-sc_threshold", "0",
        "-c:a", "pcm_s16le", "-shortest",
        "-f", "mods", "-mo_audio", "fastaudio",
        vtmp_mods,
    ]
    print(f"Encoding {vtmp_mods} via mobipeg (QP={qp}, YCgCo, 1 keyframe, exact mods_enc_video_split)...")
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for f in range(1, TOTAL_FRAMES + 1):
        im = Image.open(os.path.join(OUT_DIR, f"frame_{f:04d}.png")).convert("RGB")
        proc.stdin.write(im.tobytes())
    proc.stdin.close()
    proc.wait()
    assert proc.returncode == 0, f"mobipeg video encode failed with rc={proc.returncode}"

    # 1. Extract bit-exact audio chunks + SX codebook from orig_mods
    orig_data = open(orig_mods, "rb").read()
    orig_hdr = list(struct.unpack_from("<13I", orig_data, 0))
    orig_nb = orig_hdr[2]
    orig_cb_off, orig_kf_off = orig_hdr[9], orig_hdr[10]
    assert orig_nb == TOTAL_FRAMES, f"Unexpected orig frame count: {orig_nb}"
    orig_codebook = orig_data[orig_cb_off:orig_kf_off]
    orig_vsz, orig_asz = _probe_stream_packet_sizes(mobipeg_ffprobe, orig_mods)
    assert len(orig_vsz) == TOTAL_FRAMES and len(orig_asz) == TOTAL_FRAMES

    orig_audio_chunks = []
    pos = 52
    for i in range(TOTAL_FRAMES):
        tag = struct.unpack_from("<I", orig_data, pos)[0]
        sz = tag >> 14
        ac = tag & 0x3FFF
        chunk = orig_data[pos + 4 : pos + 4 + sz]
        # Exact tail after original video bitstream (on frame 0 includes 4-byte keyframe audio sync word)
        aud_bytes = chunk[orig_vsz[i] :]
        orig_audio_chunks.append((ac, aud_bytes))
        pos += 4 + sz
    assert pos == orig_cb_off, f"orig walk mismatch: {pos} != {orig_cb_off}"

    # 2. Extract exact decoder-verified PT-BR video payloads from vtmp_mods using its 4-byte suffix:
    #    chunk = [exact_vid][dummy_audio][pad][u8 pad][u8 0][u16 asize]
    vtmp_data = open(vtmp_mods, "rb").read()
    ptbr_exact_vids = []
    pos = 52
    for i in range(TOTAL_FRAMES):
        tag = struct.unpack_from("<I", vtmp_data, pos)[0]
        sz = tag >> 14
        chunk = vtmp_data[pos + 4 : pos + 4 + sz]
        pad = chunk[-4]
        asize = struct.unpack_from("<H", chunk, len(chunk) - 2)[0]
        vfield_len = len(chunk) - 4 - pad - asize
        assert 0 < vfield_len <= len(chunk) - 4, f"Bad vfield_len={vfield_len} at frame {i}"
        ptbr_exact_vids.append(chunk[:vfield_len])
        pos += 4 + sz

    # 3. Splice [exact_vid][orig_audio] with 4-byte chunk alignment, exact codebook & keyframe table
    out = bytearray(52)
    max_chunk = 0
    for i in range(TOTAL_FRAMES):
        vid = ptbr_exact_vids[i]
        ac, aud = orig_audio_chunks[i]
        payload = vid + aud
        pad = (-len(payload)) & 3
        if pad:
            payload += b"\x00" * pad
        if len(payload) > max_chunk:
            max_chunk = len(payload)
        out += struct.pack("<I", (len(payload) << 14) | ac)
        out += payload

    cb_off = len(out)
    out += orig_codebook
    kf_off = len(out)
    out += struct.pack("<2I", 0, 52)  # 1 keyframe at frame 0, offset 0x34

    new_hdr = list(orig_hdr)
    new_hdr[8] = max_chunk + 4
    new_hdr[9] = cb_off
    new_hdr[10] = kf_off
    new_hdr[11] = 1
    struct.pack_into("<13I", out, 0, *new_hdr)

    with open(out_mods, "wb") as f:
        f.write(out)
    os.remove(vtmp_mods)
    print(f"Spliced {out_mods} ({len(out)} bytes, max_pkt={max_chunk+4}, codebook={len(orig_codebook)} bytes)")


def main():
    import sys
    print("Building crisp PT-BR caption layers...")
    captions = build_captions()
    clean_frames_with_ffmpeg()
    render_all_frames(captions)
    make_preview_sheets()
    if "--encode" in sys.argv:
        encode_mods()


if __name__ == "__main__":
    main()
