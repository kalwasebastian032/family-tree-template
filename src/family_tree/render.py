"""Render the tree to Graphviz DOT and SVG (via the `dot` binary)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from .dates import try_parse
from .tree import Tree

COLORS = {"M": "#dbe8f6", "F": "#f8dfe6", "U": "#eeeeee"}


def _esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"')


def _life(tree: Tree, indi) -> str:
    parts = []
    for tag, sym in (("BIRT", "*"), ("DEAT", "†")):
        ev = indi.first(tag)
        if ev is None:
            continue
        raw = ev.get("DATE")
        r = try_parse(raw)
        when = raw if raw and r is None else (raw.replace("ABT ", "ok. ").replace("BEF ", "przed ")
                                               .replace("AFT ", "po ").replace("BET ", "") if raw else "")
        place = ev.get("PLAC")
        txt = " ".join(p for p in (when, place) if p)
        if txt or tag == "DEAT":
            parts.append(f"{sym} {txt}".strip())
    return "\\n".join(_esc(p) for p in parts)


def to_dot(tree: Tree) -> str:
    out = ["digraph family {", '  graph [rankdir=TB, charset="UTF-8", splines=ortho, nodesep=0.4, ranksep=0.5];',
           '  node [shape=box, style="rounded,filled", fontname="Helvetica", fontsize=10];',
           "  edge [arrowhead=none];"]
    for indi in tree.people:
        name = tree.name_of(indi)
        label = _esc(name.full)
        if name.married:
            label += "\\n" + _esc("(" + ", ".join(name.married) + ")")
        life = _life(tree, indi)
        if life:
            label += "\\n" + life
        sex = indi.get("SEX") or "U"
        out.append(f'  "{indi.xref}" [label="{label}", fillcolor="{COLORS.get(sex, COLORS["U"])}"];')
    for fam in tree.families:
        f = fam.xref
        marr = fam.first("MARR")
        lbl = ""
        if marr is not None:
            d = marr.get("DATE")
            txt = " ".join(p for p in ("∞", d and d.replace("ABT ", "ok. ")) if p)
            lbl = "\\n".join(_esc(p) for p in (txt, marr.get("PLAC")) if p)
        out.append(f'  "{f}" [shape=point, width=0.08, xlabel="{lbl}", fontsize=8];' if lbl
                   else f'  "{f}" [shape=point, width=0.08];')
        partners = [x for x in (fam.get("HUSB"), fam.get("WIFE")) if x and tree.find(x)]
        for p in partners:
            out.append(f'  "{p}" -> "{f}";')
        if len(partners) == 2:
            out.append(f'  {{ rank=same; "{partners[0]}"; "{partners[1]}"; }}')
        for c in fam.all("CHIL"):
            if tree.find(c.value):
                out.append(f'  "{f}" -> "{c.value}";')
    out.append("}")
    return "\n".join(out) + "\n"


def render(tree: Tree, out_svg: str | Path) -> Path:
    out_svg = Path(out_svg)
    out_svg.parent.mkdir(parents=True, exist_ok=True)
    dot_src = to_dot(tree)
    out_svg.with_suffix(".dot").write_text(dot_src, encoding="utf-8")
    exe = shutil.which("dot")
    if exe is None:
        raise RuntimeError("Graphviz `dot` not found; install it (macOS: brew install graphviz)")
    subprocess.run([exe, "-Tsvg", "-o", str(out_svg)], input=dot_src.encode("utf-8"), check=True)
    return out_svg
