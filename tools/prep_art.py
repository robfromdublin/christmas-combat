#!/usr/bin/env python3
"""Turn raw generated images into game-ready art.

  fighter <id>          private/raw/<id>/<pose>.(png|jpg|jpeg|webp)  ->  art/<id>/sheet.webp
                        and a check image at private/raw/<id>/preview.png
  split <id> <file> <cols>x<rows> <pose,pose,...>
                        a grid of poses in one image -> one private/raw/<id>/<pose>.png each ('-' = empty cell)
  item <file> <name>    one object on a green background             ->  art/items/<name>.webp
  stage <file> <name>   one background, cropped to 16:9             ->  art/stages/<name>.webp

Fighter poses (one image each, character facing right, plain green background):
  idle walk crouch jump punch kick block hit down special win finisher
Missing poses fall back to idle. Optional fixes in private/raw/<id>/adjust.yaml, e.g.
  kick: {scale: 1.05, dx: -20, flip: true}
  special: {erase: [470,0, 600,0, 600,400, 470,400]}   # outline (600-pixel cell) to remove, e.g. a painted-in thrown object
  no_green: true      # nothing the character wears is green, so remove all green tint (thin props, loose hair)
  no_green: 15        # same, but keep faint green up to this strength (dark green trim on a kit)
Run with the project venv:  .venv/bin/python tools/prep_art.py fighter rob
"""
import sys
from collections import deque
from pathlib import Path

import numpy as np
import yaml
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
POSES = "idle walk crouch jump punch kick block hit down special win finisher".split()
CELL, STAND_H, FOOT_PAD = 600, 460, 8  # cell size, idle height in the cell, space under the feet


def find(folder, stem):
    for ext in ("png", "jpg", "jpeg", "webp"):
        p = folder / f"{stem}.{ext}"
        if p.exists():
            return p
    return None


def blobs(im):
    """Background colour, soft alpha, and connected blobs on a coarse grid (labels, sizes, grid factor)."""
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
    return bg, alpha, lab, sizes, f


def cutout(path, no_green=None):
    """Remove the plain background, keep the figure (and anything near it), crop to it."""
    im = np.asarray(Image.open(path).convert("RGB")).astype(np.float32)
    h, w, _ = im.shape
    bg, alpha, lab, sizes, f = blobs(im)
    if len(sizes) == 1:
        raise SystemExit(f"{path.name}: no figure found. Is the background one plain colour?")
    big = max(sizes)
    keep = np.zeros(len(sizes), bool)
    dropped = 0
    for i, s in enumerate(sizes[1:], 1):
        ys, xs = np.nonzero(lab == i)
        in_corner = ys.min() > lab.shape[0] * 0.85 and xs.min() > lab.shape[1] * 0.85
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

    if no_green is not None:  # any green stronger than this is background showing through
        cap = np.maximum(im[..., 0], im[..., 2]) + no_green
        through = np.clip((im[..., 1] - cap) / max(1, bg[1] - max(bg[0], bg[2])), 0, 1)
        alpha = np.minimum(alpha, np.clip((1 - through) / 0.9, 0, 1))
        im[..., 1] = np.minimum(im[..., 1], cap)
        im = np.clip(im / np.maximum(1 - through, 0.2)[..., None], 0, 255)

    # Remove background colour bleeding into the edges.
    edge = alpha < 0.99
    for sh in ((0, 2), (0, -2), (2, 0), (-2, 0)):
        edge |= np.roll(alpha < 0.5, sh, axis=(0, 1))
    ch = int(np.argmax(bg))
    others = [c for c in range(3) if c != ch]
    cap = np.maximum(im[..., others[0]], im[..., others[1]])
    magenta = bg[0] > 180 and bg[2] > 180 and bg[1] < 90
    if not magenta:
        im[..., ch] = np.where(edge, np.minimum(im[..., ch], cap), im[..., ch])
    if magenta:  # it bleeds into red and blue together
        over = np.where(edge, np.clip(np.minimum(im[..., 0], im[..., 2]) - im[..., 1], 0, None), 0)
        im[..., 0] -= over
        im[..., 2] -= over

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
    no_green = adj.get("no_green") or None
    if no_green is True:
        no_green = 0
    base = cutout(idle, no_green)
    k = STAND_H / base.height
    sheet = Image.new("RGBA", (CELL * 4, CELL * 3))
    for i, pose in enumerate(POSES):
        src = find(raw, pose)
        img = cutout(src, no_green) if src and pose != "idle" else base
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
        tile = Image.new("RGBA", (CELL, CELL))
        tile.alpha_composite(img, (x, y))
        if a.get("erase"):
            gone = Image.new("L", tile.size)
            ImageDraw.Draw(gone).polygon(a["erase"], fill=255)
            tile.paste((0, 0, 0, 0), (0, 0), gone)
        sheet.alpha_composite(tile, ((i % 4) * CELL, (i // 4) * CELL))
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


def split(fid, src, layout, poses):
    """Cut a grid image (several poses in one Gemini image) into one file per pose.
    Each blob goes to the grid cell its centre is in; '-' marks an empty cell. If the grid has an idle,
    every pose is scaled so that idle matches the existing idle.png (the grids come out at different sizes)."""
    raw = ROOT / "private" / "raw" / fid
    src = Path(src)
    cols, rows = (int(v) for v in layout.lower().split("x"))
    poses = poses.split(",")
    im = np.asarray(Image.open(src).convert("RGB")).astype(np.float32)
    h, w, _ = im.shape
    bg, alpha, lab, sizes, f = blobs(im)
    if len(sizes) == 1:
        raise SystemExit(f"{src.name}: no figures found. Is the background one plain colour?")
    big = max(sizes)
    cells = {}
    for i, n in enumerate(sizes[1:], 1):
        if n < big * 0.01:
            continue
        ys, xs = np.nonzero(lab == i)
        c = min(cols - 1, int(xs.mean() * f / (w / cols))) + cols * min(rows - 1, int(ys.mean() * f / (h / rows)))
        cells.setdefault(c, []).append(i)
    crops = {}
    for c, ids in sorted(cells.items()):
        pose = poses[c] if c < len(poses) else "-"
        if pose == "-":
            continue
        m = np.kron(np.isin(lab, ids), np.ones((f, f), bool))
        full = np.zeros((h, w), bool)
        full[: m.shape[0], : m.shape[1]] = m
        ys, xs = np.nonzero(full)
        pad = 3 * f
        y0, y1, x0, x1 = max(0, ys.min() - pad), min(h, ys.max() + pad), max(0, xs.min() - pad), min(w, xs.max() + pad)
        out = np.where(full[..., None], im, bg)[y0:y1, x0:x1]
        fig_h = ys.max() - ys.min() + 1
        crops[pose] = (Image.fromarray(out.astype(np.uint8)), fig_h)
    missing = [p for p in poses if p != "-" and p not in crops]
    if missing:
        print(f"  No figure found for: {', '.join(missing)}. Check the grid layout ({layout}) and order.")
    s = 1.0
    if "idle" in crops:
        old = find(raw, "idle")
        if old:
            s = cutout(old).height / crops["idle"][1]
        else:
            print("  No idle.png yet: using this grid's idle.")
    raw.mkdir(parents=True, exist_ok=True)
    for pose, (img, _) in crops.items():
        if pose == "idle" and find(raw, "idle"):
            continue
        if s != 1:
            img = img.resize((round(img.width * s), round(img.height * s)), Image.LANCZOS)
        img.save(raw / f"{pose}.png")
        print(f"  {pose:9} -> {(raw / (pose + '.png')).relative_to(ROOT)}")
    print(f"Done. Now run:  .venv/bin/python tools/prep_art.py fighter {fid}")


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
    elif a[:1] == ["split"] and len(a) == 5:
        split(a[1], a[2], a[3], a[4])
    elif a[:1] == ["item"] and len(a) == 3:
        item(a[1], a[2])
    elif a[:1] == ["stage"] and len(a) == 3:
        stage(a[1], a[2])
    else:
        print(__doc__)
