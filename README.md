# Mortal Holmesbat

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

Hold back to block, down to duck. Gamepads and touch screens work too.
Win the match, then press special on the dazed loser for a finisher.

## Files

- `index.html`: the engine (fighting, CPU, menus, finisher templates, code-drawn fallback sprites).
- `roster.yaml`: every fighter: name, size, stats, special, finisher, quotes, art. The comments at the top list every option.
- `art/<id>/sheet.png`: optional pose sheet per fighter: a 4 × 3 grid of square cells, character facing right with feet on the bottom of each cell, transparent background.
  Cells, left to right, top to bottom: idle, walk, crouch, jump / punch, kick, block, hit / knocked down, special, victory, finisher.
  Add `art: art/<id>/sheet.png` to the fighter in `roster.yaml`. Fighters without a sheet use the code-drawn sprite.
- `private/`: ignored by git; local-only notes for making art.
