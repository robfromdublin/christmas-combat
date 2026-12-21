# Christmas Combat

A browser fighting game starring the family. No build step and no installs: plain HTML and JavaScript.

## Play

Online: GitHub Pages (see the repo's About box).

Locally, browsers block a page opened straight from disk from reading `roster.yaml`, so serve the folder:

```bash
python3 -m http.server
# open http://localhost:8000
```

| | Move | Punch | Kick | Special |
|---|---|---|---|---|
| Player 1 | W A S D | F | G | H |
| Player 2 | Arrows | K | L | ; |
| Controller | D-pad or left stick | X or LB | A or LT | B, Y, RB or RT |

Hold back to block, down to duck. Touch screens work too.

Controllers: press any button to wake them. In a 2-player game the first is Player 1 and the second is Player 2; against the CPU any of them works.
In menus A or Start confirms and B goes back. Back/Select returns to the title screen, like Esc.
On PlayStation pads read X as Square, A as Cross, B as Circle and Y as Triangle.

Win the match, then press special when it says FINISH HIM to perform your finisher.

## Files

- `index.html`: the engine (fighting, CPU, menus, finisher templates, code-drawn fallback sprites).
  `ZOOM` near the top sets how large the fighters are against the background (1 = original size; the arena narrows to match).
  `ZOOM` near the top sets how large the fighters are against the background (1 = original size; the arena narrows to match).
- `roster.yaml`: every fighter: name, size, stats, special, finisher, quotes, art. The comments at the top list every option.
- `art/<id>/sheet.webp`: optional pose sheet per fighter: a 4 × 3 grid of square cells, character facing right with feet on the bottom of each cell, transparent background.
  Cells, left to right, top to bottom: idle, walk, crouch, jump / punch, kick, block, hit / knocked down, special, victory, finisher.
  Add `art: art/<id>/sheet.webp` to the fighter in `roster.yaml`. Fighters without a sheet use the code-drawn sprite.
- `art/items/<name>.webp`: painted objects for specials and finishers, used in place of the built-in pixel sprite of the same name.
- `tools/prep_art.py`: turns generated images (one per pose, plain background) into `art/<id>/sheet.webp`, and cleans up item and stage images. Setup: `python3 -m venv .venv && .venv/bin/pip install -r tools/requirements.txt`. Run it with no arguments for usage.
- `roster.yaml` `stages:`: arenas, as 16:9 images in `art/stages/` or the built-in code-drawn ones.
- `private/`: ignored by git; local-only notes for making art.
