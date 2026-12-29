"""Draw the effect chart from a computed analysis result.

Reads the JSON written by analysis/analyze.py and writes an SVG with the
treatment-minus-control difference and its 95% confidence interval for the
primary metric and each guardrail. It draws only numbers already present in
the result. It uses no plotting library, so it adds no dependency.
"""

from __future__ import annotations

import argparse
import json
import sys
from html import escape
from pathlib import Path

LABELS = {
    "primary": "Ordered or clicked to activate a card (primary)",
    "onboarding_error": "Onboarding error rate (guardrail, harm = increase)",
    "early_retention": "Early retention (guardrail, harm = decrease)",
}


class ChartInputError(ValueError):
    """The analysis result has nothing that can be drawn."""


def _rows(result: dict) -> list[dict]:
    rows = []
    primary = result.get("primary") or {}
    if primary.get("ci_low") is not None and primary.get("ci_high") is not None:
        rows.append({"key": "primary", **primary})
    for key, item in (result.get("guardrails") or {}).items():
        if item and item.get("ci_low") is not None and item.get("ci_high") is not None:
            rows.append({"key": key, **item})
    if not rows:
        raise ChartInputError(
            "The analysis result has no computed effect with a confidence interval. "
            f"Status: {result.get('status')!r}. Nothing to draw."
        )
    return rows


def render_svg(result: dict) -> str:
    rows = _rows(result)
    threshold = (result.get("decision") or {}).get("practical_significance_threshold")
    pp = [v * 100 for r in rows for v in (r["ci_low"], r["ci_high"], r["absolute_effect"])]
    if threshold is not None:
        pp.append(threshold * 100)
    lo = min(min(pp), 0.0)
    hi = max(max(pp), 0.0)
    pad = max((hi - lo) * 0.12, 0.5)
    lo, hi = lo - pad, hi + pad

    width, left, right, top, row_h = 960, 370, 140, 70, 56
    height = top + row_h * len(rows) + 70
    plot_w = width - left - right

    def x(value_pp: float) -> float:
        return left + (value_pp - lo) / (hi - lo) * plot_w

    alpha = result.get("alpha", 0.05)
    level = round((1 - alpha) * 100)
    label = result.get("data_source_label") or "unlabeled"
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="Helvetica, Arial, sans-serif" font-size="14">',
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
        f'<text x="20" y="28" font-size="17" font-weight="bold">Treatment minus control, '
        f'percentage points, with {level}% confidence interval</text>',
        f'<text x="20" y="50" fill="#555">Data source: {escape(str(label))}. '
        "Guardrail intervals are not adjusted for multiplicity.</text>",
    ]
    axis_y = top + row_h * len(rows)
    x0 = x(0.0)
    out.append(f'<line x1="{x0:.1f}" y1="{top - 10}" x2="{x0:.1f}" y2="{axis_y}" stroke="#333" stroke-dasharray="4,3"/>')
    if threshold is not None:
        xt = x(threshold * 100)
        out.append(f'<line x1="{xt:.1f}" y1="{top - 10}" x2="{xt:.1f}" y2="{axis_y}" stroke="#2a7" stroke-dasharray="6,3"/>')
        out.append(f'<text x="{xt + 4:.1f}" y="{top - 14}" fill="#2a7" font-size="12">practical threshold</text>')

    for i, r in enumerate(rows):
        cy = top + row_h * i + row_h / 2
        name = LABELS.get(r["key"], r["key"])
        out.append(f'<text x="20" y="{cy + 5:.1f}">{escape(name)}</text>')
        a, b, e = x(r["ci_low"] * 100), x(r["ci_high"] * 100), x(r["absolute_effect"] * 100)
        color = "#1f5fbf" if r["key"] == "primary" else "#777"
        out.append(f'<line x1="{a:.1f}" y1="{cy:.1f}" x2="{b:.1f}" y2="{cy:.1f}" stroke="{color}" stroke-width="3"/>')
        for xx in (a, b):
            out.append(f'<line x1="{xx:.1f}" y1="{cy - 7:.1f}" x2="{xx:.1f}" y2="{cy + 7:.1f}" stroke="{color}" stroke-width="2"/>')
        out.append(f'<circle cx="{e:.1f}" cy="{cy:.1f}" r="6" fill="{color}"/>')
        out.append(
            f'<text x="{b + 10:.1f}" y="{cy + 4:.1f}" font-size="12" fill="{color}">'
            f'{r["absolute_effect"] * 100:+.1f} [{r["ci_low"] * 100:+.1f}; {r["ci_high"] * 100:+.1f}]</text>'
        )

    out.append(f'<line x1="{left}" y1="{axis_y}" x2="{width - right}" y2="{axis_y}" stroke="#333"/>')
    step = 1.0 if hi - lo <= 12 else 2.0 if hi - lo <= 24 else 5.0
    tick = step * int(lo // step)
    while tick <= hi:
        if tick >= lo:
            tx = x(tick)
            out.append(f'<line x1="{tx:.1f}" y1="{axis_y}" x2="{tx:.1f}" y2="{axis_y + 5}" stroke="#333"/>')
            out.append(f'<text x="{tx:.1f}" y="{axis_y + 20}" text-anchor="middle" font-size="12">{(f"{tick:+g}" if tick else "0")}</text>')
        tick += step
    out.append(f'<text x="{left + plot_w / 2:.1f}" y="{axis_y + 45}" text-anchor="middle" fill="#555">'
               "Difference in percentage points (0 = no difference)</text>")
    out.append("</svg>")
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Draw the effect chart from analysis JSON")
    parser.add_argument("--result", required=True, help="JSON written by analysis/analyze.py")
    parser.add_argument("--output", required=True, help="SVG file to write")
    args = parser.parse_args(argv)
    try:
        result = json.loads(Path(args.result).read_text(encoding="utf-8"))
        svg = render_svg(result)
    except (OSError, json.JSONDecodeError, ChartInputError) as exc:
        print(f"Chart error: {exc}", file=sys.stderr)
        return 2
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output).write_text(svg, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
