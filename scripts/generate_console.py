#!/usr/bin/env python3
"""Generate BitPirate's NAV-01 GitHub Profile SVG from live GitHub GraphQL data.

Zero external dependencies (Python 3 stdlib only). Fails loudly on API or XML
errors so scheduled workflows never overwrite a healthy SVG with broken output.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

GRAPHQL_ENDPOINT = "https://api.github.com/graphql"
QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        weeks {
          contributionDays {
            date
            contributionCount
          }
        }
      }
    }
  }
}
"""

SVG_STYLE = """
      .mono { font-family: ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, monospace; }
      .sans { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif; }
      @keyframes sweepArc {
        0% { stroke-dashoffset: 210; opacity: 0; }
        25% { opacity: 0.9; }
        75% { opacity: 0.9; }
        100% { stroke-dashoffset: -210; opacity: 0; }
      }
      @keyframes sonar1 { 0%, 100% { opacity: 0.38; } 30% { opacity: 1; } 65% { opacity: 0.38; } }
      @keyframes sonar2 { 0%, 100% { opacity: 0.24; } 48% { opacity: 0.85; } 82% { opacity: 0.24; } }
      @keyframes sonar3 { 0%, 100% { opacity: 0.14; } 66% { opacity: 0.65; } 95% { opacity: 0.14; } }
      @keyframes beacon { 0%, 100% { opacity: 0.55; } 50% { opacity: 1; } }
      @keyframes starBreathe { 0%, 100% { opacity: 0.48; transform: scale(0.92); } 50% { opacity: 1; transform: scale(1.08); } }
      @keyframes bitPulseA { 0%, 100% { opacity: 0.28; } 50% { opacity: 0.92; } }
      @keyframes bitPulseB { 0%, 100% { opacity: 0.85; } 50% { opacity: 0.24; } }
      .arc-sweep { stroke-dasharray: 44 180; animation: sweepArc 5.4s ease-in-out infinite; }
      .s1 { animation: sonar1 3.8s ease-in-out infinite; }
      .s2 { animation: sonar2 3.8s ease-in-out infinite; }
      .s3 { animation: sonar3 3.8s ease-in-out infinite; }
      .beacon { animation: beacon 3.4s ease-in-out infinite; }
      .star { transform-box: fill-box; transform-origin: center; animation: starBreathe 4.8s ease-in-out infinite; }
      .bit-a { animation: bitPulseA 5.2s ease-in-out infinite; }
      .bit-b { animation: bitPulseB 5.2s ease-in-out infinite; }
      @media (prefers-reduced-motion: reduce) {
        .arc-sweep, .s1, .s2, .s3, .beacon, .star, .bit-a, .bit-b { animation: none; }
      }
"""


def fetch_last_30_days(login: str, token: str) -> list[int]:
    payload = json.dumps({"query": QUERY, "variables": {"login": login}}).encode("utf-8")
    req = urllib.request.Request(
        GRAPHQL_ENDPOINT,
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "bitpirate-profile-console",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:400]
        raise RuntimeError(f"GitHub GraphQL HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"GitHub GraphQL network error: {exc}") from exc

    if body.get("errors"):
        raise RuntimeError(f"GitHub GraphQL errors: {body['errors']}")

    user = (body.get("data") or {}).get("user")
    if not user:
        raise RuntimeError(f"User '{login}' not found in GitHub GraphQL response")

    weeks = user["contributionsCollection"]["contributionCalendar"]["weeks"]
    days = [d["contributionCount"] for w in weeks for d in w["contributionDays"]]
    if len(days) < 30:
        days = ([0] * (30 - len(days))) + days
    return days[-30:]


def build_bearing_ticks() -> str:
    lines: list[str] = []
    for tx in range(36, 845, 24):
        if 388 <= tx <= 492:
            continue
        major = (tx - 36) % 96 == 0
        th = 5.0 if major else 2.5
        op = "0.34" if major else "0.16"
        lines.append(
            f'    <line x1="{tx}" y1="{178 - th / 2}" x2="{tx}" y2="{178 + th / 2}" '
            f'stroke="#e2b45d" stroke-opacity="{op}" stroke-width="1"/>'
        )
    return "\n".join(lines)


def build_pulse_bars(values: list[int], bar_w: float = 6.0, step: float = 9.5, max_h: float = 64.0) -> str:
    lines: list[str] = []
    mx = max(values) if values else 0
    peak_i = values.index(mx) if mx > 0 else -1
    last_i = len(values) - 1

    for i, v in enumerate(values):
        x = round(i * step, 1)
        if v <= 0 or mx <= 0:
            h = 2.5
            fill = "#18212f"
        else:
            h = max(4.5, round((v / mx) * max_h, 1))
            if i == peak_i:
                fill = "#67e8f9"
            elif i == last_i:
                fill = "#e2b45d"
            elif v >= max(12, mx * 0.55):
                fill = "#3c94b3"
            elif v >= max(6, mx * 0.28):
                fill = "#2d6e87"
            else:
                fill = "#23475c"
        y = round(max_h - h, 1)
        lines.append(f'    <rect x="{x}" y="{y}" width="{bar_w}" height="{h}" rx="1.5" fill="{fill}"/>')

    if mx > 0 and peak_i >= 0:
        px = round(peak_i * step + bar_w / 2, 1)
        star_path = (
            f"M {px} -10 L {px + 1.2} -6.5 L {px + 4.5} -5.3 L {px + 1.2} -4.1 "
            f"L {px} -0.6 L {px - 1.2} -4.1 L {px - 4.5} -5.3 L {px - 1.2} -6.5 Z"
        )
        lines.append(f'    <path fill="#e2b45d" d="{star_path}"/>')
        label_x = round(px - 11, 1) if peak_i >= len(values) - 3 else round(px + 11, 1)
        anchor = "end" if peak_i >= len(values) - 3 else "start"
        lines.append(
            f'    <text x="{label_x}" y="-2.5" class="mono" font-size="9.5" '
            f'font-weight="600" fill="#67e8f9" text-anchor="{anchor}">{mx}</text>'
        )
    return "\n".join(lines)


def render_svg(last30: list[int]) -> str:
    sum30 = sum(last30)
    active30 = sum(1 for v in last30 if v > 0)
    ticks_svg = build_bearing_ticks()
    bars_svg = build_pulse_bars(last30)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 880 338" width="880" height="338" role="img" aria-label="BitPirate — Software, AI and digital artifacts">
  <defs>
    <radialGradient id="g2" cx="79%" cy="28%" r="34%">
      <stop offset="0%" stop-color="#e2b45d" stop-opacity="0.13"/>
      <stop offset="48%" stop-color="#67e8f9" stop-opacity="0.06"/>
      <stop offset="100%" stop-color="#090c12" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="rim2" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="#e2b45d" stop-opacity="0"/>
      <stop offset="28%" stop-color="#e2b45d" stop-opacity="0.38"/>
      <stop offset="72%" stop-color="#67e8f9" stop-opacity="0.26"/>
      <stop offset="100%" stop-color="#67e8f9" stop-opacity="0"/>
    </linearGradient>
    <style>{SVG_STYLE}</style>
  </defs>

  <rect x="0.5" y="0.5" width="879" height="337" rx="14" fill="#090c12" stroke="#262c36"/>
  <rect x="1" y="1" width="878" height="336" rx="13.5" fill="url(#g2)"/>
  <line x1="32" y1="1" x2="848" y2="1" stroke="url(#rim2)" stroke-width="1"/>

  <circle class="beacon" cx="40" cy="46" r="3.2" fill="#22c55e"/>
  <text x="52" y="50" class="mono" font-size="11.5" font-weight="600" fill="#c7b593" letter-spacing="1.8">BITPIRATE</text>

  <text x="36" y="98" class="sans" font-size="29" font-weight="700" fill="#f4f2ec" letter-spacing="-0.6">Software, AI &amp; digital artifacts.</text>
  <text x="36" y="133" class="sans" font-size="15" fill="#b4b0a6">把模糊的问题，做成真实运行的产品。</text>

  <g transform="translate(548, 2)">
    <path class="star" fill="#e2b45d" d="M 32 22 L 33.8 28.6 L 40 30.4 L 33.8 32.2 L 32 38.8 L 30.2 32.2 L 24 30.4 L 30.2 28.6 Z"/>
    <path d="M 176 18 C 230 28, 268 62, 278 112" fill="none" stroke="#67e8f9" stroke-opacity="0.26" stroke-width="1.3"/>
    <path class="arc-sweep" d="M 176 18 C 230 28, 268 62, 278 112" fill="none" stroke="#67e8f9" stroke-width="1.8" stroke-linecap="round"/>
    <path d="M 22 96 C 36 130, 72 150, 118 156" fill="none" stroke="#e2b45d" stroke-opacity="0.28" stroke-width="1.15"/>
    <g transform="translate(46, 22) scale(1.16)">
      <g fill="none" stroke="#67e8f9" stroke-width="2.1" stroke-linecap="square">
        <path class="s1" d="M78 25v-10h8v10"/>
        <path class="s2" d="M66 15h8M90 15h8"/>
        <path class="s3" d="M58 25h8M98 25h8"/>
      </g>
      <rect x="24" y="44" width="4.5" height="4.5" fill="#67e8f9" opacity="0.6"/>
      <path d="M132 46h14v-16h20v26h-12v8h12v26h-20v-16h-14" fill="none" stroke="#e2b45d" stroke-width="2.2"/>
      <path d="M16 58h6v-12h12v-8h88v8h12v10h8v18h-8v8h-14v8H72v-8H34v-8H22v-8h-6z" fill="#10151e" stroke="#e2b45d" stroke-width="2.2"/>
      <path d="M22 66h46v8h48" fill="none" stroke="#e2b45d" stroke-opacity="0.48" stroke-width="1.7"/>
      <path d="M74 90h28" fill="none" stroke="#e2b45d" stroke-opacity="0.38" stroke-width="1.7"/>
      <path d="M28 58h30M28 76h22" fill="none" stroke="#67e8f9" stroke-opacity="0.48" stroke-width="1.7"/>
      <rect x="84" y="60" width="10" height="10" fill="#67e8f9"/>
      <path d="M122 68h18" fill="none" stroke="#67e8f9" stroke-width="2.1"/>
      <g fill="#e2b45d">
        <rect class="bit-a" x="174" y="46" width="3.8" height="3.8" rx="0.5"/>
        <rect class="bit-b" x="182" y="54" width="4.2" height="4.2" rx="0.5"/>
        <rect class="bit-a" x="175" y="63" width="3.5" height="3.5" rx="0.5"/>
        <rect class="bit-b" x="190" y="60" width="3" height="3" rx="0.4"/>
        <rect class="bit-a" x="184" y="71" width="3.6" height="3.6" rx="0.5"/>
        <rect class="bit-b" x="195" y="68" width="2.5" height="2.5" rx="0.4"/>
      </g>
    </g>
    <text x="150" y="162" class="mono" font-size="9.5" fill="#706b60" letter-spacing="1.6" text-anchor="middle">NAV-01</text>
  </g>

  <line x1="36" y1="178" x2="386" y2="178" stroke="#242934" stroke-width="1"/>
  <line x1="494" y1="178" x2="844" y2="178" stroke="#242934" stroke-width="1"/>
  <g>
{ticks_svg}
  </g>
  <text x="440" y="181.5" class="mono" font-size="9.5" fill="#9e8962" letter-spacing="1.2" text-anchor="middle">32°N · 118°E</text>

  <text x="36" y="208" class="mono" font-size="10.5" font-weight="600" fill="#8b8579" letter-spacing="1.5">TERRITORY</text>

  <g>
    <text x="36" y="239" class="mono" font-size="12.5" font-weight="600" fill="#f4f2ec">Software &amp; Tools</text>
    <text x="36" y="257" class="sans" font-size="12" fill="#9299a6">Desktop, web &amp; mobile utilities</text>

    <text x="274" y="239" class="mono" font-size="12.5" font-weight="600" fill="#f4f2ec">AI Systems</text>
    <text x="274" y="257" class="sans" font-size="12" fill="#9299a6">Agent workflows, relays &amp; CLIs</text>

    <text x="36" y="294" class="mono" font-size="12.5" font-weight="600" fill="#f4f2ec">Visual &amp; Media</text>
    <text x="36" y="312" class="sans" font-size="12" fill="#9299a6">Code video &amp; interactive web</text>

    <text x="274" y="294" class="mono" font-size="12.5" font-weight="600" fill="#f4f2ec">Knowledge &amp; IoT</text>
    <text x="274" y="312" class="sans" font-size="12" fill="#9299a6">Personal KB &amp; embedded gifts</text>
  </g>

  <text x="562" y="208" class="mono" font-size="10.5" font-weight="600" fill="#8b8579" letter-spacing="1.5">30D PULSE</text>
  <text x="844" y="208" class="mono" font-size="11" font-weight="600" fill="#67e8f9" text-anchor="end">{sum30}<tspan fill="#8b8579" font-weight="500"> · {active30}/30d</tspan></text>

  <g transform="translate(562, 234)">
{bars_svg}
  </g>

  <text x="562" y="316" class="mono" font-size="10" fill="#8b8579">30d ago</text>
  <text x="844" y="316" class="mono" font-size="10" fill="#e2dfd8" text-anchor="end">Today</text>
</svg>
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Bake BitPirate GitHub Profile SVG")
    parser.add_argument("--user", default=os.environ.get("GITHUB_USER", "zhangxq0606-ctrl"))
    parser.add_argument("--out", required=True, help="Output SVG path")
    args = parser.parse_args()

    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if not token:
        print("Error: GITHUB_TOKEN environment variable is required.", file=sys.stderr)
        return 1

    last30 = fetch_last_30_days(args.user, token)
    svg = render_svg(last30)
    ET.fromstring(svg)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(svg, encoding="utf-8", newline="\n")
    print(f"Baked {out_path} ({len(svg)} bytes; 30d sum={sum(last30)}, active={sum(1 for v in last30 if v > 0)}/30d)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
