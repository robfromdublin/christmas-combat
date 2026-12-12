#!/usr/bin/env python3
"""Turn raw generated images into game-ready art.

  fighter <id>          private/raw/<id>/<pose>.(png|jpg|jpeg|webp)  ->  art/<id>/sheet.webp
                        and a check image at private/raw/<id>/preview.png
  item <file> <name>    one object on a green background             ->  art/items/<name>.webp
  stage <file> <name>   one background, cropped to 16:9             ->  art/stages/<name>.webp

Fighter poses (one image each, character facing right, plain green background):
  idle walk crouch jump punch kick block hit down special win finisher
Missing poses fall back to idle. Optional fixes in private/raw/<id>/adjust.yaml, e.g.
  kick: {scale: 1.05, dx: -20, flip: true}
Run with the project venv:  .venv/bin/python tools/prep_art.py fighter rob
"""
import sys
from collections import deque
from pathlib import Path

import numpy as np
import yaml
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
POSES = "idle walk crouch jump punch kick block hit down special win finisher".split()
CELL, STAND_H, FOOT_PAD = 600, 460, 8  # cell size, idle height in the cell, space under the feet


def find(folder, stem):
    for ext in ("png", "jpg", "jpeg", "webp"):
        p = folder / f"{stem}.{ext}"
        if p.exists():
            return p
    return None


def cutout(path):
    """Remove the plain background, keep the figure (and anything near it), crop to it."""
    im = np.asarray(Image.open(path).convert("RGB")).astype(np.float32)
    h, w, _ = im.shape
    b = max(4, min(h, w) // 50)
    border = np.concatenate([im[:b].reshape(-1, 3), im[-b:].reshape(-1, 3), im[:, :b].reshape(-1, 3), im[:, -b:].reshape(-1, 3)])
    bg = np.median(border, axis=0)
    dist = np.linalg.norm(im - bg, axis=2)
    alpha = np.clip((dist - 45) / 50, 0, 1)

    # Keep the main figure: connected blobs on a coarse grid, dropping specks and corner logos.
    f = 4
    small = alpha[: h // f * f, : w // f * f].reshape(h // f, f, w // f, f).max(axis=(1, 3)) > 0.5
    lab = np.zeros(small.shape, np.int32)
    sizes = [0]
    for y, x in zip(*np.nonzero(small)):
        if lab[y, x]:
            continue
        n = len(sizes)
        lab[y, x] = n
        q, size = deque([(y, x)]), 0
        while q:
            cy, cx = q.popleft()
            size += 1
            for ny, nx in ((cy + 1, cx), (cy - 1, cx), (cy, cx + 1), (cy, cx - 1)):
                if 0 <= ny < small.shape[0] and 0 <= nx < small.shape[1] and small[ny, nx] and not lab[ny, nx]:
                    lab[ny, nx] = n
                    q.append((ny, nx))
        sizes.append(size)
    if len(sizes) == 1:
        raise SystemExit(f"{path.name}: no figure found. Is the background one plain colour?")
    big = max(sizes)
    keep = np.zeros(len(sizes), bool)
    dropped = 0
    for i, s in enumerate(sizes[1:], 1):
        ys, xs = np.nonzero(lab == i)
        in_corner = ys.min() > small.shape[0] * 0.85 and xs.min() > small.shape[1] * 0.85
        # Props (a ball, a cup) are small; a second figure (an opponent Gemini added) is not.
        second_figure = s != big and s >= big * 0.3
        dropped += second_figure
        keep[i] = s >= big * 0.01 and not in_corner and not second_figure
    if dropped:
        print(f"  {path.name}: removed {dropped} other figure(s), probably an opponent. Check the preview; "
              "if they were touching, regenerate or ask Gemini to remove them.")
    mask = np.kron(keep[lab], np.ones((f, f), bool))
    full = np.zeros((h, w), bool)
    full[: mask.shape[0], : mask.shape[1]] = mask
    alpha = alpha * full

    # Remove background colour bleeding into the edges.
    edge = alpha < 0.99
    for sh in ((0, 2), (0, -2), (2, 0), (-2, 0)):
        edge |= np.roll(alpha < 0.5, sh, axis=(0, 1))
    ch = int(np.argmax(bg))
    others = [c for c in range(3) if c != ch]
    cap = np.maximum(im[..., others[0]], im[..., others[1]])
    im[..., ch] = np.where(edge, np.minimum(im[..., ch], cap), im[..., ch])

    ys, xs = np.nonzero(alpha > 0.1)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    rgba = np.dstack([im, alpha * 255]).astype(np.uint8)[y0:y1, x0:x1]
    return Image.fromarray(rgba, "RGBA")


def anchor_x(img, lying):
    """Horizontal body centre: middle of the head/upper body (or of the whole figure when lying)."""
    a = np.asarray(img)[..., 3] > 25
    rows = a if lying else a[: max(1, int(a.shape[0] * 0.3))]
    xs = np.nonzero(rows)[1]
    return float(xs.mean()) if len(xs) else img.width / 2


def fighter(fid):
    raw = ROOT / "private" / "raw" / fid
    idle = find(raw, "idle")
    if not idle:
        raise SystemExit(f"Need at least {raw}/idle.png")
    adj = yaml.safe_load((raw / "adjust.yaml").read_text()) if (raw / "adjust.yaml").exists() else {}
    adj = adj or {}
    base = cutout(idle)
    k = STAND_H / base.height
    sheet = Image.new("RGBA", (CELL * 4, CELL * 3))
    for i, pose in enumerate(POSES):
        src = find(raw, pose)
        img = cutout(src) if src and pose != "idle" else base
        a = adj.get(pose) or {}
        if a.get("flip"):
            img = img.transpose(Image.FLIP_LEFT_RIGHT)
        s = k * float(a.get("scale", 1))
        img = img.resize((max(1, round(img.width * s)), max(1, round(img.height * s))), Image.LANCZOS)
        if img.width > CELL or img.height > CELL - FOOT_PAD:
            fit = min(CELL / img.width, (CELL - FOOT_PAD) / img.height)
            print(f"  {pose}: too big for its cell, shrunk to {fit:.0%}")
            img = img.resize((round(img.width * fit), round(img.height * fit)), Image.LANCZOS)
        ax = anchor_x(img, pose == "down")
        x = round(CELL / 2 - ax + float(a.get("dx", 0)))
        x = min(max(x, 0), CELL - img.width)
        y = CELL - FOOT_PAD - img.height + int(a.get("dy", 0))
        sheet.alpha_composite(img, ((i % 4) * CELL + x, (i // 4) * CELL + y))
        print(f"  {pose:9} {'from ' + src.name if src else 'missing, using idle'}  ({img.width}x{img.height})")
    out = ROOT / "art" / fid / "sheet.webp"
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out, quality=90, method=6)

    # Check image: checkerboard, cell borders and the floor line.
    pv = Image.new("RGBA", sheet.size, (200, 200, 200, 255))
    chk = np.indices((sheet.height // 20, sheet.width // 20)).sum(axis=0) % 2
    pv.paste(Image.fromarray(np.kron(chk * 40 + 180, np.ones((20, 20))).astype(np.uint8)).convert("RGBA"), (0, 0))
    pv.alpha_composite(sheet)
    px = pv.load()
    for r in range(3):
        for xx in range(sheet.width):
            px[xx, r * CELL + CELL - FOOT_PAD] = (255, 0, 0, 255)
    for c in range(1, 4):
        for yy in range(sheet.height):
            px[c * CELL, yy] = (0, 0, 255, 255)
    pv.resize((sheet.width // 2, sheet.height // 2)).save(raw / "preview.png")
    print(f"Saved {out.relative_to(ROOT)} ({out.stat().st_size // 1024} KB). Check {(raw / 'preview.png').relative_to(ROOT)}")
    print(f"Then add to roster.yaml under {fid}:  art: art/{fid}/sheet.webp")


def item(src, name):
    img = cutout(Path(src))
    img.thumbnail((256, 256), Image.LANCZOS)
    out = ROOT / "art" / "items" / f"{name}.webp"
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, quality=90, method=6)
    print(f"Saved {out.relative_to(ROOT)}. Use it in roster.yaml with:  image: art/items/{name}.webp")


def stage(src, name):
    img = Image.open(src).convert("RGB")
    w, h = img.size
    if w / h > 16 / 9:
        nw = round(h * 16 / 9)
        img = img.crop(((w - nw) // 2, 0, (w - nw) // 2 + nw, h))
    else:
        nh = round(w * 9 / 16)
        img = img.crop((0, h - nh, w, h))  # keep the floor
    img = img.resize((1920, 1080), Image.LANCZOS)
    out = ROOT / "art" / "stages" / f"{name}.webp"
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, quality=88, method=6)
    print(f"Saved {out.relative_to(ROOT)}. Add under stages: in roster.yaml:  - {{name: \"...\", image: art/stages/{name}.webp}}")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["fighter"] and len(a) == 2:
        fighter(a[1])
    elif a[:1] == ["item"] and len(a) == 3:
        item(a[1], a[2])
    elif a[:1] == ["stage"] and len(a) == 3:
        stage(a[1], a[2])
    else:
        print(__doc__)
