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
      @keyframes sweepArcBrass {
        0% { stroke-dashoffset: -100; opacity: 0; }
        20% { opacity: 0.88; }
        80% { opacity: 0.88; }
        100% { stroke-dashoffset: 28; opacity: 0; }
      }
      @keyframes sonar1 { 0%, 100% { opacity: 0.38; } 30% { opacity: 1; } 65% { opacity: 0.38; } }
      @keyframes sonar2 { 0%, 100% { opacity: 0.24; } 48% { opacity: 0.85; } 82% { opacity: 0.24; } }
      @keyframes sonar3 { 0%, 100% { opacity: 0.14; } 66% { opacity: 0.65; } 95% { opacity: 0.14; } }
      @keyframes beacon { 0%, 100% { opacity: 0.55; } 50% { opacity: 1; } }
      @keyframes starBreathe { 0%, 100% { opacity: 0.48; transform: scale(0.92); } 50% { opacity: 1; transform: scale(1.08); } }
      .arc-sweep { stroke-dasharray: 44 180; animation: sweepArc 5.4s ease-in-out infinite; }
      .arc-sweep-brass { stroke-dasharray: 28 140; animation: sweepArcBrass 5.4s ease-in-out -2.7s infinite; }
      .s1 { animation: sonar1 3.8s ease-in-out infinite; }
      .s2 { animation: sonar2 3.8s ease-in-out infinite; }
      .s3 { animation: sonar3 3.8s ease-in-out infinite; }
      .beacon { animation: beacon 3.4s ease-in-out infinite; }
      .star { transform-box: fill-box; transform-origin: center; animation: starBreathe 4.8s ease-in-out infinite; }
      @media (prefers-reduced-motion: reduce) {
        .arc-sweep, .arc-sweep-brass, .s1, .s2, .s3, .beacon, .star { animation: none; }
      }
"""

# "Build things that actually run." shaped in Instrument Sans SemiBold (SIL OFL 1.1)
HEADLINE_PATH = (
    "M38 99V76H48.1Q51.2 76 53.1 77.5Q54.9 79.1 54.9 81.7Q54.9 83.6 53.9 84.9"
    "Q52.9 86.3 51.3 86.8Q53.2 87.4 54.4 89Q55.6 90.6 55.6 92.8Q55.6 94.6 54.7 96.1"
    "Q53.8 97.5 52.2 98.2Q50.7 99 48.5 99ZM47.3 79H42.1V85.4H47.2Q48.9 85.4 49.9 84.6"
    "Q50.8 83.7 50.8 82.2Q50.8 79 47.3 79ZM47.5 88.5H42.1V95.9H47.7Q49.4 95.9 50.4 95"
    "Q51.4 94 51.4 92.3Q51.4 90.5 50.3 89.5Q49.3 88.5 47.5 88.5ZM63.6 99.3Q61.9 99.3 60.7 98.6"
    "Q59.5 97.9 58.8 96.6Q58.1 95.4 58.1 93.8V82.7H62.2V93Q62.2 94.5 62.9 95.3"
    "Q63.7 96 65.1 96Q66.9 96 68.1 94.8Q69.3 93.5 69.3 91.5V82.7H73.4V99H69.4V96"
    "Q68.6 97.5 67.1 98.4Q65.6 99.3 63.6 99.3ZM76.8 99V82.7H80.8V99ZM76.6 80V75.5H81V80Z"
    "M84.8 99V76H88.8V99ZM104.4 99V96.3Q103.7 97.7 102.3 98.5Q100.8 99.3 98.9 99.3"
    "Q96.6 99.3 95 98.3Q93.4 97.2 92.5 95.4Q91.6 93.5 91.6 90.9Q91.6 88.3 92.5 86.4"
    "Q93.4 84.5 95.1 83.4Q96.7 82.4 99 82.4Q100.9 82.4 102.3 83.1Q103.6 83.9 104.3 85.2"
    "V76H108.3V99ZM100.1 96Q102 96 103.2 94.6Q104.4 93.3 104.4 90.8Q104.4 88.4 103.2 87"
    "Q102 85.7 100 85.7Q98.1 85.7 96.9 87Q95.8 88.4 95.8 90.9Q95.8 93.3 96.9 94.7"
    "Q98.1 96 100.1 96ZM125.4 99.3Q122.4 99.3 121 97.9Q119.6 96.5 119.6 93.6V85.8H116.4"
    "V82.7H119.6V79L123.6 77.5V82.7H128.1V85.8H123.6V93.7Q123.6 96.1 126.3 96.1"
    "Q126.8 96.1 127.3 96Q127.7 95.9 128.1 95.8V98.9Q127.2 99.3 125.4 99.3ZM130.7 99V76H134.8"
    "V85.5Q135.7 84.1 137.1 83.2Q138.6 82.4 140.6 82.4Q143.3 82.4 144.8 83.8"
    "Q146.3 85.3 146.3 87.9V99H142.2V88.7Q142.2 85.7 139.2 85.7Q137.2 85.7 136 86.9"
    "Q134.8 88.2 134.8 90.2V99ZM149.8 99V82.7H153.9V99ZM149.6 80V75.5H154V80Z"
    "M157.8 99V82.7H161.7V85.7Q162.6 84.2 164.1 83.3Q165.6 82.4 167.7 82.4"
    "Q170.4 82.4 171.8 83.8Q173.3 85.3 173.3 87.9V99H169.3V88.7Q169.3 85.7 166.3 85.7"
    "Q164.3 85.7 163.1 86.9Q161.8 88.2 161.8 90.2V99ZM184.2 105.9Q180.9 105.9 178.9 104.5"
    "Q176.8 103.1 176.4 100.7H180.3Q180.9 102.4 184.1 102.4Q188.5 102.4 188.5 98.4V95.7"
    "Q187.9 97.2 186.5 98Q185 98.8 183 98.8Q180.9 98.8 179.2 97.8Q177.6 96.8 176.7 95"
    "Q175.8 93.1 175.8 90.6Q175.8 88.2 176.8 86.3Q177.7 84.4 179.4 83.4Q181 82.4 183.3 82.4"
    "Q185.3 82.4 186.7 83.2Q188.1 84.1 188.7 85.6V82.7H192.6V98.3Q192.6 101.8 190.3 103.9"
    "Q188.1 105.9 184.2 105.9ZM184.3 95.6Q186.3 95.6 187.4 94.3Q188.6 93 188.6 90.6"
    "Q188.6 88.2 187.4 86.9Q186.3 85.6 184.3 85.6Q182.4 85.6 181.2 86.9Q180 88.2 180 90.6"
    "Q180 93 181.2 94.3Q182.4 95.6 184.3 95.6ZM202.8 99.3Q199.4 99.3 197.4 97.9"
    "Q195.3 96.5 195.2 93.9H198.8Q199.2 96.5 202.8 96.5Q205.9 96.5 205.9 94.6"
    "Q205.9 93.9 205.5 93.4Q205 93 203.8 92.7L201.1 92.1Q198.4 91.5 197.1 90.3"
    "Q195.9 89.1 195.9 87.2Q195.9 85 197.6 83.7Q199.3 82.4 202.4 82.4Q205.5 82.4 207.3 83.7"
    "Q209.1 85 209.3 87.2H205.7Q205.3 85.2 202.3 85.2Q199.5 85.2 199.5 86.9"
    "Q199.5 87.5 200.1 88Q200.6 88.4 201.9 88.7L204.7 89.4Q207.2 89.9 208.4 91.3"
    "Q209.6 92.6 209.6 94.4Q209.6 96.8 207.8 98Q206 99.3 202.8 99.3ZM225.1 99.3"
    "Q222.1 99.3 220.7 97.9Q219.3 96.5 219.3 93.6V85.8H216.2V82.7H219.3V79L223.4 77.5"
    "V82.7H227.8V85.8H223.4V93.7Q223.4 96.1 226 96.1Q226.6 96.1 227 96Q227.4 95.9 227.8 95.8"
    "V98.9Q227 99.3 225.1 99.3ZM230.5 99V76H234.5V85.5Q235.4 84.1 236.9 83.2"
    "Q238.4 82.4 240.3 82.4Q243 82.4 244.5 83.8Q246 85.3 246 87.9V99H241.9V88.7"
    "Q241.9 85.7 238.9 85.7Q237 85.7 235.7 86.9Q234.5 88.2 234.5 90.2V99ZM253.9 99.3"
    "Q251.4 99.3 250 98.1Q248.5 96.9 248.5 94.8Q248.5 92.5 250.1 91.2Q251.8 89.9 254.7 89.5"
    "L259.1 88.8V88Q259.1 85.4 256.2 85.4Q253.2 85.4 252.9 87.4H249Q249.2 85.2 251.1 83.8"
    "Q253.1 82.4 256.3 82.4Q259.6 82.4 261.4 83.9Q263.1 85.4 263.1 88.3V95.7"
    "Q263.1 97.3 263.6 99H259.5Q259.3 98 259.3 96.4Q257.8 99.3 253.9 99.3ZM252.5 94.3"
    "Q252.5 95.3 253.2 95.8Q253.9 96.2 255.1 96.2Q256.8 96.2 257.9 95.4Q259.1 94.5 259.1 93.3"
    "V91.4L255.4 91.9Q252.5 92.4 252.5 94.3ZM273.3 99.3Q270.3 99.3 268.9 97.9"
    "Q267.5 96.5 267.5 93.6V85.8H264.3V82.7H267.5V79L271.5 77.5V82.7H276V85.8H271.5V93.7"
    "Q271.5 96.1 274.2 96.1Q274.7 96.1 275.2 96Q275.6 95.9 276 95.8V98.9Q275.1 99.3 273.3 99.3Z"
    "M289 99.3Q286.5 99.3 285 98.1Q283.6 96.9 283.6 94.8Q283.6 92.5 285.2 91.2"
    "Q286.9 89.9 289.8 89.5L294.2 88.8V88Q294.2 85.4 291.3 85.4Q288.3 85.4 287.9 87.4H284.1"
    "Q284.3 85.2 286.2 83.8Q288.1 82.4 291.4 82.4Q294.7 82.4 296.5 83.9Q298.2 85.4 298.2 88.3"
    "V95.7Q298.2 97.3 298.7 99H294.6Q294.4 98 294.3 96.4Q292.8 99.3 289 99.3ZM287.6 94.3"
    "Q287.6 95.3 288.3 95.8Q289 96.2 290.1 96.2Q291.9 96.2 293 95.4Q294.2 94.5 294.2 93.3"
    "V91.4L290.5 91.9Q287.6 92.4 287.6 94.3ZM308.8 99.3Q306.3 99.3 304.4 98.2"
    "Q302.5 97.1 301.5 95.2Q300.4 93.3 300.4 90.8Q300.4 88.4 301.5 86.5Q302.5 84.5 304.4 83.4"
    "Q306.3 82.4 308.8 82.4Q310.8 82.4 312.4 83.1Q314.1 83.9 315.1 85.2Q316.2 86.6 316.5 88.4"
    "H312.6Q312.2 87.1 311.2 86.3Q310.2 85.6 308.8 85.6Q306.9 85.6 305.7 87Q304.6 88.4 304.6 90.8"
    "Q304.6 93.2 305.7 94.6Q306.9 96.1 308.8 96.1Q310.2 96.1 311.2 95.4Q312.2 94.6 312.6 93.3"
    "H316.5Q316.2 95.1 315.1 96.5Q314 97.8 312.4 98.6Q310.8 99.3 308.8 99.3ZM326.2 99.3"
    "Q323.2 99.3 321.8 97.9Q320.3 96.5 320.3 93.6V85.8H317.2V82.7H320.3V79L324.4 77.5"
    "V82.7H328.8V85.8H324.4V93.7Q324.4 96.1 327 96.1Q327.6 96.1 328 96Q328.5 95.9 328.8 95.8"
    "V98.9Q328 99.3 326.2 99.3ZM336.5 99.3Q334.8 99.3 333.5 98.6Q332.3 97.9 331.6 96.6"
    "Q331 95.4 331 93.8V82.7H335V93Q335 94.5 335.8 95.3Q336.5 96 337.9 96Q339.8 96 341 94.8"
    "Q342.2 93.5 342.2 91.5V82.7H346.2V99H342.3V96Q341.4 97.5 339.9 98.4Q338.4 99.3 336.5 99.3Z"
    "M354.3 99.3Q351.8 99.3 350.4 98.1Q348.9 96.9 348.9 94.8Q348.9 92.5 350.5 91.2"
    "Q352.2 89.9 355.1 89.5L359.5 88.8V88Q359.5 85.4 356.6 85.4Q353.6 85.4 353.3 87.4H349.4"
    "Q349.6 85.2 351.5 83.8Q353.5 82.4 356.7 82.4Q360 82.4 361.8 83.9Q363.5 85.4 363.5 88.3"
    "V95.7Q363.5 97.3 364 99H359.9Q359.7 98 359.7 96.4Q358.2 99.3 354.3 99.3ZM352.9 94.3"
    "Q352.9 95.3 353.6 95.8Q354.3 96.2 355.5 96.2Q357.2 96.2 358.3 95.4Q359.5 94.5 359.5 93.3"
    "V91.4L355.8 91.9Q352.9 92.4 352.9 94.3ZM367.3 99V76H371.3V99ZM375.2 99V76H379.3V99Z"
    "M384.2 105.6 387.5 98.1 381.2 82.7H385.6L389.7 93.5L393.8 82.7H398.1L388.3 105.6Z"
    "M405.8 99V82.7H409.8V85.8Q410.5 84.1 411.7 83.2Q413 82.4 414.7 82.4Q415.4 82.4 415.7 82.5"
    "V86.3Q415.4 86.2 414.5 86.2Q412.2 86.2 411 87.2Q409.9 88.2 409.9 90.5V99ZM423.1 99.3"
    "Q421.4 99.3 420.1 98.6Q418.9 97.9 418.2 96.6Q417.6 95.4 417.6 93.8V82.7H421.6V93"
    "Q421.6 94.5 422.4 95.3Q423.1 96 424.5 96Q426.4 96 427.6 94.8Q428.8 93.5 428.8 91.5"
    "V82.7H432.8V99H428.9V96Q428 97.5 426.5 98.4Q425 99.3 423.1 99.3ZM436.8 99V82.7H440.7"
    "V85.7Q441.6 84.2 443.1 83.3Q444.6 82.4 446.6 82.4Q449.3 82.4 450.8 83.8Q452.3 85.3 452.3 87.9"
    "V99H448.2V88.7Q448.2 85.7 445.2 85.7Q443.3 85.7 442 86.9Q440.8 88.2 440.8 90.2V99Z"
    "M454.8 99V94.4H459.5V99Z"
)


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

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 880 338" width="880" height="338" role="img" aria-label="BitPirate — Build things that actually run.">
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

  <path d="{HEADLINE_PATH}" fill="#f4f2ec"/>
  <text x="38" y="135" class="sans" font-size="15" fill="#b4b0a6">把模糊的问题，做成真实运行的产品。</text>

  <g transform="translate(566, 2)">
    <path class="star" fill="#e2b45d" d="M 32 22 L 33.8 28.6 L 40 30.4 L 33.8 32.2 L 32 38.8 L 30.2 32.2 L 24 30.4 L 30.2 28.6 Z"/>
    <path d="M 176 18 C 230 28, 268 62, 278 112" fill="none" stroke="#67e8f9" stroke-opacity="0.26" stroke-width="1.3"/>
    <path class="arc-sweep" d="M 176 18 C 230 28, 268 62, 278 112" fill="none" stroke="#67e8f9" stroke-width="1.8" stroke-linecap="round"/>
    <path d="M 22 96 C 36 130, 72 150, 118 156" fill="none" stroke="#e2b45d" stroke-opacity="0.24" stroke-width="1.15"/>
    <path class="arc-sweep-brass" pathLength="100" d="M 22 96 C 36 130, 72 150, 118 156" fill="none" stroke="#e2b45d" stroke-width="1.75" stroke-linecap="round"/>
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
