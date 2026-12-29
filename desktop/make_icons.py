# -*- coding: utf-8 -*-
"""生成高级质感应用图标：深邃星曜黑金/冰蓝渐变 + 唱片光环 + 音符播放徽章 + 下居中篆刻 yx 水印。"""

import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
EN_FONT_PATH = ROOT / "tracker" / "fonts" / "hp-en.woff2"


def _load_watermark_font(px_size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        EN_FONT_PATH,
        Path(r"C:\Windows\Fonts\georgia.ttf"),
        Path(r"C:\Windows\Fonts\times.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"),
    ]
    for p in candidates:
        if p.exists():
            try:
                return ImageFont.truetype(str(p), px_size)
            except Exception:
                continue
    return ImageFont.load_default()


def _lerp_color(c1, c2, t: float):
    t = max(0.0, min(1.0, t))
    return tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(len(c1)))


def draw_icon(size: int = 1024) -> Image.Image:
    """以 2x 超采样绘制高精质感图标，再缩放至目标尺寸。"""
    s = size * 2
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))

    pad = int(s * 0.045)
    radius = int(s * 0.225)
    cx = s * 0.50
    cy = s * 0.455  # 视觉中心略微上移，为下居中 yx 印记留出呼吸感

    # 1. 高级深邃黑蓝紫对角渐变底座
    bg = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    px = bg.load()
    c_tl = (13, 18, 30)
    c_mid = (22, 33, 58)
    c_br = (44, 30, 68)
    for y in range(s):
        ty = y / max(1, s - 1)
        for x in range(s):
            tx = x / max(1, s - 1)
            t = 0.45 * tx + 0.55 * ty
            if t < 0.55:
                r, g, b = _lerp_color(c_tl, c_mid, t / 0.55)
            else:
                r, g, b = _lerp_color(c_mid, c_br, (t - 0.55) / 0.45)
            px[x, y] = (r, g, b, 255)

    mask = Image.new("L", (s, s), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        [pad, pad, s - pad, s - pad], radius=radius, fill=255
    )
    img.paste(bg, (0, 0), mask)

    # 2. 多层环境氛围光晕（顶部冰蓝微光 + 中央暖金光晕）
    glow = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    # 冰蓝上光晕
    gdraw.ellipse(
        [cx - s * 0.34, cy - s * 0.36, cx + s * 0.34, cy + s * 0.24],
        fill=(88, 152, 245, 58),
    )
    # 暖金中心光晕
    gdraw.ellipse(
        [cx - s * 0.24, cy - s * 0.22, cx + s * 0.26, cy + s * 0.26],
        fill=(248, 194, 96, 46),
    )
    glow = glow.filter(ImageFilter.GaussianBlur(radius=int(s * 0.095)))
    glow_masked = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    glow_masked.paste(glow, (0, 0), mask)
    img = Image.alpha_composite(img, glow_masked)

    # 3. 金属倒角边框（外暗边 + 内铂金细线 + 顶部高光）
    border_layer = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    bdraw = ImageDraw.Draw(border_layer)
    bdraw.rounded_rectangle(
        [pad + 2, pad + 2, s - pad - 2, s - pad - 2],
        radius=radius,
        outline=(232, 206, 152, 115),
        width=max(3, int(s * 0.006)),
    )
    bdraw.rounded_rectangle(
        [pad + int(s * 0.012), pad + int(s * 0.012), s - pad - int(s * 0.012), s - pad - int(s * 0.012)],
        radius=int(radius * 0.96),
        outline=(180, 210, 255, 42),
        width=max(2, int(s * 0.003)),
    )
    img = Image.alpha_composite(img, border_layer)

    # 4. 精密黑胶星盘同心圆环 + 刻度点
    ring_layer = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    rdraw = ImageDraw.Draw(ring_layer)
    # 中心暗玻璃圆盘底
    disc_r = s * 0.305
    rdraw.ellipse(
        [cx - disc_r, cy - disc_r, cx + disc_r, cy + disc_r],
        fill=(12, 16, 28, 165),
        outline=(235, 205, 145, 130),
        width=max(3, int(s * 0.0055)),
    )
    # 唱片细纹同心圆
    for frac, alpha in [(0.265, 40), (0.228, 32), (0.190, 24)]:
        rr = s * frac
        rdraw.ellipse(
            [cx - rr, cy - rr, cx + rr, cy + rr],
            outline=(210, 226, 255, alpha),
            width=max(2, int(s * 0.0025)),
        )
    # 星盘四向微星芒刻度
    tick_r_in = s * 0.280
    tick_r_out = s * 0.302
    for deg in range(0, 360, 30):
        rad = math.radians(deg)
        is_major = (deg % 90 == 0)
        x1 = cx + math.cos(rad) * (tick_r_in if is_major else s * 0.288)
        y1 = cy + math.sin(rad) * (tick_r_in if is_major else s * 0.288)
        x2 = cx + math.cos(rad) * tick_r_out
        y2 = cy + math.sin(rad) * tick_r_out
        col = (255, 219, 138, 185) if is_major else (190, 212, 255, 95)
        rdraw.line([(x1, y1), (x2, y2)], fill=col, width=max(2, int(s * (0.0045 if is_major else 0.0025))))
    img = Image.alpha_composite(img, ring_layer)

    # 5. 中央徽章：投影 + 铂银播放棱镜 + 鎏金音符
    sym_shadow = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(sym_shadow)

    # 播放棱镜坐标（圆润三角感）
    play_pts = [
        (cx - s * 0.145, cy - s * 0.145),
        (cx - s * 0.145, cy + s * 0.145),
        (cx + s * 0.075, cy),
    ]
    # 音符坐标
    stem_w = int(s * 0.036)
    note_x = cx + s * 0.125
    note_top = cy - s * 0.155
    note_bot = cy + s * 0.105
    flag_pts = [
        (note_x + stem_w * 0.2, note_top),
        (note_x + s * 0.098, note_top + s * 0.056),
        (note_x + s * 0.092, note_top + s * 0.122),
        (note_x + stem_w * 0.2, note_top + s * 0.068),
    ]
    head_rx = s * 0.070
    head_ry = s * 0.052
    head_cx = note_x - s * 0.038
    head_cy = note_bot + s * 0.006

    # 绘制阴影层
    dy_sh = int(s * 0.012)
    sdraw.polygon([(x, y + dy_sh) for x, y in play_pts], fill=(0, 0, 0, 150))
    sdraw.rounded_rectangle(
        [note_x - stem_w // 2, note_top + dy_sh, note_x + stem_w // 2, note_bot + dy_sh],
        radius=stem_w // 2,
        fill=(0, 0, 0, 150),
    )
    sdraw.polygon([(x, y + dy_sh) for x, y in flag_pts], fill=(0, 0, 0, 150))
    sdraw.ellipse(
        [head_cx - head_rx, head_cy - head_ry + dy_sh, head_cx + head_rx, head_cy + head_ry + dy_sh],
        fill=(0, 0, 0, 150),
    )
    sym_shadow = sym_shadow.filter(ImageFilter.GaussianBlur(radius=int(s * 0.014)))
    img = Image.alpha_composite(img, sym_shadow)

    # 徽章本体渐变（播放棱镜为铂银冰白，音符为香槟鎏金）
    sym = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    sym_draw = ImageDraw.Draw(sym)

    # 铂银渐变掩膜
    play_mask = Image.new("L", (s, s), 0)
    ImageDraw.Draw(play_mask).polygon(play_pts, fill=255)
    play_grad = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    pg_draw = ImageDraw.Draw(play_grad)
    y0, y1 = int(cy - s * 0.15), int(cy + s * 0.15)
    for y in range(y0, y1 + 1):
        t = (y - y0) / max(1, y1 - y0)
        col = _lerp_color((250, 253, 255, 255), (176, 204, 244, 255), t)
        pg_draw.line([(0, y), (s, y)], fill=col)
    sym.paste(play_grad, (0, 0), play_mask)

    # 鎏金渐变音符
    note_mask = Image.new("L", (s, s), 0)
    nm_draw = ImageDraw.Draw(note_mask)
    nm_draw.rounded_rectangle(
        [note_x - stem_w // 2, note_top, note_x + stem_w // 2, note_bot],
        radius=stem_w // 2,
        fill=255,
    )
    nm_draw.polygon(flag_pts, fill=255)
    nm_draw.ellipse(
        [head_cx - head_rx, head_cy - head_ry, head_cx + head_rx, head_cy + head_ry],
        fill=255,
    )
    gold_grad = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    gg_draw = ImageDraw.Draw(gold_grad)
    gy0, gy1 = int(note_top), int(head_cy + head_ry + 4)
    for y in range(gy0, gy1 + 1):
        t = (y - gy0) / max(1, gy1 - gy0)
        col = _lerp_color((255, 236, 172, 255), (218, 152, 56, 255), t)
        gg_draw.line([(0, y), (s, y)], fill=col)
    note_layer = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    note_layer.paste(gold_grad, (0, 0), note_mask)
    sym = Image.alpha_composite(sym, note_layer)
    img = Image.alpha_composite(img, sym)

    # 6. 下居中刻字水印：yx（金属铭牌凹刻质感 + 两侧细装饰线）
    wm_layer = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    wdraw = ImageDraw.Draw(wm_layer)
    wm_font = _load_watermark_font(int(s * 0.088))
    wm_text = "yx"
    bbox = wdraw.textbbox((0, 0), wm_text, font=wm_font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    wm_x = (s - tw) / 2 - bbox[0]
    wm_y = s * 0.838 - th / 2 - bbox[1]

    # 下方微弧铭文底衬与左右细金线
    line_y = s * 0.838
    gap = tw * 0.72 + s * 0.025
    line_len = s * 0.075
    wdraw.line(
        [(s * 0.5 - gap - line_len, line_y), (s * 0.5 - gap, line_y)],
        fill=(228, 198, 132, 115),
        width=max(2, int(s * 0.0028)),
    )
    wdraw.line(
        [(s * 0.5 + gap, line_y), (s * 0.5 + gap + line_len, line_y)],
        fill=(228, 198, 132, 115),
        width=max(2, int(s * 0.0028)),
    )

    # 凹刻三层：上沿暗刻槽 + 下沿微亮倒角 + 主体淡金水印
    off = max(2, int(s * 0.0022))
    wdraw.text((wm_x, wm_y - off), wm_text, font=wm_font, fill=(4, 6, 12, 220))
    wdraw.text((wm_x, wm_y + off), wm_text, font=wm_font, fill=(255, 240, 200, 125))
    wdraw.text((wm_x, wm_y), wm_text, font=wm_font, fill=(224, 195, 136, 205))

    img = Image.alpha_composite(img, wm_layer)

    return img.resize((size, size), Image.LANCZOS)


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
