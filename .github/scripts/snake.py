"""Render assets/snake.svg: a contribution snake over the MERGED calendar of all accounts (stdlib only).

Called from stats.py (which already fetched the per-day counts). The grid is the last 53 weeks,
Sunday-first like GitHub's. A silver snake sweeps the grid column by column, eats every lit cell,
and the cells grow back behind it, on a seamless loop.
"""
from datetime import date, timedelta
from xml.sax.saxutils import escape

MONO = "'JetBrains Mono','Cascadia Code','Fira Code',Consolas,'SF Mono',Menlo,'Courier New',monospace"
EMPTY = "#141820"
LEVELS = ["#2A3038", "#59616C", "#9AA2AD", "#DCE1E7"]   # 1..4, grey -> silver
HEAD, BODY = "#F7F9FB", "#C3C9D2"

W, COLS, ROWS, CELL, GAP = 900, 53, 7, 11.5, 4.0
PITCH = CELL + GAP
X0 = (W - (COLS * PITCH - GAP)) / 2
Y0 = 52
H = int(Y0 + ROWS * PITCH - GAP + 34)
STEP = 0.085          # seconds per cell
SEGMENTS = 6


def _levels(counts):
    nz = sorted(c for c in counts if c > 0)
    if not nz:
        return lambda c: 0
    q = [nz[int(len(nz) * f) if int(len(nz) * f) < len(nz) else -1] for f in (0.25, 0.5, 0.75)]
    return lambda c: 0 if c <= 0 else 1 if c <= q[0] else 2 if c <= q[1] else 3 if c <= q[2] else 4


def render_snake(days, today, users):
    # grid start: Sunday 52 weeks before this week's Sunday
    this_sunday = today - timedelta(days=(today.weekday() + 1) % 7)
    start = this_sunday - timedelta(weeks=COLS - 1)
    cells = []  # (col,row,date,count)
    for c in range(COLS):
        for r in range(ROWS):
            d = start + timedelta(days=c * 7 + r)
            if d > today:
                continue
            cells.append((c, r, d, days.get(d.isoformat(), 0)))
    lvl = _levels([x[3] for x in cells])
    total = sum(x[3] for x in cells)

    # serpentine order: down even columns, up odd columns
    order = sorted(cells, key=lambda x: (x[0], x[1] if x[0] % 2 == 0 else -x[1]))
    n = len(order)
    T = round((n - 1) * STEP, 2)

    def centre(c, r):
        return X0 + c * PITCH + CELL / 2, Y0 + r * PITCH + CELL / 2

    lead = SEGMENTS * STEP  # head runs this far ahead of the tail
    css = [f".s-e{{fill:{EMPTY}}}"]
    for i, col in enumerate(LEVELS, 1):
        css.append(f".s-l{i}{{fill:{col};animation:s-k{i} {T}s linear infinite both}}"
                   f"@keyframes s-k{i}{{0%{{fill:{col}}}0.8%,52%{{fill:{EMPTY}}}60%,100%{{fill:{col}}}}}")
    css.append(".s-tw{animation:s-tw 3s ease-in-out infinite}@keyframes s-tw{0%,100%{opacity:.35}50%{opacity:1}}")
    css.append("@media (prefers-reduced-motion: reduce){*{animation:none!important}.s-snake{display:none}}")

    o = [f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-labelledby="s-t">',
         f'<title id="s-t">{escape(f"{total} contributions in the last year across {" + ".join(users)}")}</title>',
         f'<style>{"".join(css)}</style>',
         '<defs><linearGradient id="s-bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#07080B"/><stop offset="1" stop-color="#0C0F15"/></linearGradient>'
         '<radialGradient id="s-gl" cx=".5" cy="0" r=".7"><stop offset="0" stop-color="#C3C9D2" stop-opacity=".07"/><stop offset="1" stop-color="#C3C9D2" stop-opacity="0"/></radialGradient>'
         '<filter id="s-glow" x="-100%" y="-100%" width="300%" height="300%"><feGaussianBlur stdDeviation="2.2" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>',
         f'<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="14" fill="url(#s-bg)" stroke="#1E232B"/>',
         f'<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="14" fill="url(#s-gl)"/>',
         f'<text x="{X0}" y="32" font-family="{MONO}" font-size="11.5" fill="#8B949E"><tspan fill="#3D444D">//</tspan> contributions</text>',
         f'<circle class="s-tw" cx="{W - X0 - 150}" cy="28" r="2.6" fill="{BODY}"/>',
         f'<text x="{W - X0}" y="32" text-anchor="end" font-family="{MONO}" font-size="11.5" fill="#8B949E">{total} in the last year</text>']
    idx = {(x[0], x[1]): k for k, x in enumerate(order)}
    for c, r, d, cnt in cells:
        x, y = X0 + c * PITCH, Y0 + r * PITCH
        lv = lvl(cnt)
        if lv == 0:
            o.append(f'<rect class="s-e" x="{x:.1f}" y="{y:.1f}" width="{CELL}" height="{CELL}" rx="2.5"/>')
        else:
            delay = idx[(c, r)] * STEP - lead
            o.append(f'<rect class="s-l{lv}" style="animation-delay:{delay:.2f}s" x="{x:.1f}" y="{y:.1f}" width="{CELL}" height="{CELL}" rx="2.5">'
                     f'<title>{d.isoformat()}: {cnt}</title></rect>')
    # snake path (relative to cell centres)
    pts = [centre(c, r) for c, r, _, _ in order]
    path = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    o.append(f'<path id="s-path" d="{path}" fill="none" stroke="none"/>')
    o.append('<g class="s-snake">')
    for k in range(SEGMENTS - 1, -1, -1):  # draw tail first, head last
        size = CELL + 1.5 - k * 1.1
        op = 1 - k * 0.13
        fill = HEAD if k == 0 else BODY
        filt = ' filter="url(#s-glow)"' if k == 0 else ""
        begin = -(SEGMENTS - k) * STEP
        o.append(f'<rect x="{-size / 2:.2f}" y="{-size / 2:.2f}" width="{size:.2f}" height="{size:.2f}" rx="{size * .32:.1f}" fill="{fill}" opacity="{op:.2f}"{filt}>'
                 f'<animateMotion dur="{T}s" begin="{begin:.2f}s" repeatCount="indefinite" calcMode="linear" rotate="0"><mpath href="#s-path" xlink:href="#s-path"/></animateMotion></rect>')
    o.append("</g>")
    o.append(f'<text x="{X0}" y="{H - 14}" font-family="{MONO}" font-size="10.5" fill="#3D444D">{escape(" + ".join(users))}</text>')
    o.append(f'<g font-family="{MONO}" font-size="10.5" fill="#3D444D" text-anchor="end"><text x="{W - X0 - 112}" y="{H - 14}">less</text>'
             + "".join(f'<rect x="{W - X0 - 106 + i * 15}" y="{H - 23.5}" width="11" height="11" rx="2.5" fill="{c}"/>' for i, c in enumerate([EMPTY] + LEVELS))
             + f'<text x="{W - X0}" y="{H - 14}">more</text></g>')
    o.append("</svg>")
    return "".join(o)
