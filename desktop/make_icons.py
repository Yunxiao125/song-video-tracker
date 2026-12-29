# -*- coding: utf-8 -*-
"""生成应用图标：PWA PNG、Windows ICO、Android mipmap PNG。"""

from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent


def draw_icon(size: int = 512) -> Image.Image:
    """绘制深色圆角渐变背景 + 发光音符与播放符号图标。"""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    pad = int(size * 0.04)
    radius = int(size * 0.22)

    # 渐变背景（绘制到遮罩内）
    bg = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    bdraw = ImageDraw.Draw(bg)
    c1 = (18, 24, 38)
    c2 = (38, 62, 110)
    c3 = (118, 72, 168)
    for y in range(size):
        t = y / max(1, size - 1)
        if t < 0.55:
            k = t / 0.55
            r = int(c1[0] + (c2[0] - c1[0]) * k)
            g = int(c1[1] + (c2[1] - c1[1]) * k)
            b = int(c1[2] + (c2[2] - c1[2]) * k)
        else:
            k = (t - 0.55) / 0.45
            r = int(c2[0] + (c3[0] - c2[0]) * k)
            g = int(c2[1] + (c3[1] - c2[1]) * k)
            b = int(c2[2] + (c3[2] - c2[2]) * k)
        bdraw.line([(0, y), (size, y)], fill=(r, g, b, 255))

    mask = Image.new("L", (size, size), 0)
    mdraw = ImageDraw.Draw(mask)
    mdraw.rounded_rectangle([pad, pad, size - pad, size - pad], radius=radius, fill=255)
    img.paste(bg, (0, 0), mask)

    # 外圈细高光描边
    draw.rounded_rectangle(
        [pad + 2, pad + 2, size - pad - 2, size - pad - 2],
        radius=radius,
        outline=(210, 225, 255, 95),
        width=max(2, size // 96),
    )

    # 柔和光晕圆
    glow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    cx, cy = size * 0.50, size * 0.50
    gr = size * 0.30
    gdraw.ellipse([cx - gr, cy - gr, cx + gr, cy + gr], fill=(120, 175, 255, 48))
    img = Image.alpha_composite(img, glow)
    draw = ImageDraw.Draw(img)

    # 中央圆环唱片底座
    ring_r = size * 0.32
    draw.ellipse(
        [cx - ring_r, cy - ring_r, cx + ring_r, cy + ring_r],
        outline=(255, 255, 255, 65),
        width=max(2, size // 64),
    )

    # 音符 + 播放符号组合（金色/银白对比）
    gold = (255, 214, 122, 255)
    white = (242, 246, 255, 255)

    # 左侧播放三角形
    play_pts = [
        (size * 0.33, size * 0.33),
        (size * 0.33, size * 0.67),
        (size * 0.58, size * 0.50),
    ]
    draw.polygon(play_pts, fill=white)

    # 右侧金色音符
    stem_w = max(3, int(size * 0.042))
    note_x = size * 0.66
    note_top = size * 0.30
    note_bot = size * 0.64
    draw.rounded_rectangle(
        [note_x - stem_w // 2, note_top, note_x + stem_w // 2, note_bot],
        radius=stem_w // 2,
        fill=gold,
    )
    # 符尾
    flag_pts = [
        (note_x + stem_w * 0.3, note_top),
        (note_x + size * 0.12, note_top + size * 0.07),
        (note_x + size * 0.11, note_top + size * 0.15),
        (note_x + stem_w * 0.3, note_top + size * 0.085),
    ]
    draw.polygon(flag_pts, fill=gold)
    # 符头
    head_rx = size * 0.085
    head_ry = size * 0.064
    head_cx = note_x - size * 0.048
    head_cy = note_bot + size * 0.005
    draw.ellipse(
        [head_cx - head_rx, head_cy - head_ry, head_cx + head_rx, head_cy + head_ry],
        fill=gold,
    )

    return img


def main() -> None:
    base_img = draw_icon(1024)

    # PWA icons
    pwa_dir = ROOT / "tracker" / "icons"
    pwa_dir.mkdir(parents=True, exist_ok=True)
    for sz in (192, 512):
        out = pwa_dir / f"icon-{sz}.png"
        base_img.resize((sz, sz), Image.LANCZOS).save(out, format="PNG")
        print(f"wrote {out}")

    # Windows ICO
    ico_path = ROOT / "desktop" / "app.ico"
    ico_path.parent.mkdir(parents=True, exist_ok=True)
    base_img.save(
        ico_path,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print(f"wrote {ico_path}")

    # Android mipmap icons
    res_dir = ROOT / "mobile" / "android" / "app" / "src" / "main" / "res"
    android_sizes = {
        "mipmap-mdpi": 48,
        "mipmap-hdpi": 72,
        "mipmap-xhdpi": 96,
        "mipmap-xxhdpi": 144,
        "mipmap-xxxhdpi": 192,
    }
    for folder, sz in android_sizes.items():
        d = res_dir / folder
        d.mkdir(parents=True, exist_ok=True)
        out = d / "ic_launcher.png"
        base_img.resize((sz, sz), Image.LANCZOS).save(out, format="PNG")
        print(f"wrote {out}")


if __name__ == "__main__":
    main()
