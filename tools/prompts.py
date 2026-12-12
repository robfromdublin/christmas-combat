#!/usr/bin/env python3
"""Print one fighter's Gemini prompts, with every [BRACKET] in private/ART_GUIDE.md filled in.

  .venv/bin/python tools/prompts.py <id> [--magenta]

Uses the prompt text from private/ART_GUIDE.md, name/special/finisher from roster.yaml, and
age/notes/ideas from private/people.yaml. Also saves the result to private/raw/<id>/prompts.md.
The "match the art style of the second image" line is included once private/style_reference.png exists.
--magenta swaps the green background for magenta (for people wearing green).
"""
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
GUIDE = ROOT / "private" / "ART_GUIDE.md"

SPECIAL_LOOKS = {
    "projectile": "throwing it hard straight forward, arm fully extended",
    "lob": "lobbing it high overhead in an arc",
    "dash": "charging forward low and fast, shoulder first",
    "uppercut": "a huge rising uppercut, leaping upward, fist high above the head",
    "spin": "spinning attack, arms out, mid-twirl",
}


def quote_after(text, marker):
    """The '>' blockquote that follows the first line containing marker, joined into one string."""
    lines = text[text.index(marker):].splitlines()[1:]
    out, started = [], False
    for ln in lines:
        if ln.startswith(">"):
            started = True
            out.append(ln[1:].strip())
        elif started:
            break
    return " ".join(out)


def main(fid, magenta):
    guide = GUIDE.read_text()
    people = yaml.safe_load((ROOT / "private" / "people.yaml").read_text())["people"]
    roster = {f["id"]: f for f in yaml.safe_load((ROOT / "roster.yaml").read_text())["fighters"]}
    if fid not in people or fid not in roster:
        sys.exit(f"Unknown id '{fid}'. Choose from: {', '.join(roster)}")
    p, r = people[fid], roster[fid]

    style = quote_after(guide, "**STYLE**")
    bg = quote_after(guide, "**BACKGROUND RULE**")
    idle = quote_after(guide, "4. Paste")
    prefix = quote_after(guide, "Starting each one")
    poses = re.findall(r"^\| (\w+) \| (.+?) \|$", guide, re.M)
    poses = [(f, d) for f, d in poses if f != "file" and not set(f) <= {"-"}]

    if magenta:
        bg = bg.replace("bright green (#00FF00)", "bright magenta (#FF00FF)")
        prefix = prefix.replace("green", "magenta")

    has_ref = (ROOT / "private" / "style_reference.png").exists()
    second = "Match the art style of the second image exactly." if has_ref else ""
    idle = re.sub(r"\s*\[Second image only:.*?\]", " " + second if second else "", idle, flags=re.S)
    notes = p.get("notes") or "[NOTES: describe hair, glasses, beard, build, usual clothes]"
    idle = (idle.replace("[STYLE]", style).replace("[BG]", bg).replace("[FIRST NAME]", r["name"])
                .replace("[AGE]", str(p.get("age", ""))).replace("[NOTES]", notes))

    sp, fin = r.get("special", {}), r.get("finisher", {})
    sp_look = p.get("special_pose") or p.get("special_idea") or SPECIAL_LOOKS.get(sp.get("type"), "")
    fin_look = p.get("finisher_pose") or p.get("finisher_idea") or fin.get("text", "")
    fills = {"[SPECIAL NAME]": sp.get("name", ""), "[FINISHER NAME]": fin.get("name", "")}

    out = [f"# Gemini prompts for {r['name']}  (save into private/raw/{fid}/)", "",
           "Upload: 1-2 photos" + (" + private/style_reference.png" if has_ref else "") + ".", "",
           "## idle.png", "", idle, ""]
    for f, d in poses:
        d = d.replace("**", "")
        for k, v in fills.items():
            d = d.replace(k, v)
        d = re.sub(r"\[one line on what it looks like\]",
                   sp_look if f == "special" else fin_look, d)
        out += [f"## {f}.png", "", f"{prefix.replace('[POSE]', d).replace('**', '')}", ""]

    text = "\n".join(out)
    dest = ROOT / "private" / "raw" / fid / "prompts.md"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(text)
    print(text)
    print(f"(Saved to {dest.relative_to(ROOT)})")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 1:
        sys.exit(__doc__)
    main(args[0], "--magenta" in sys.argv)
