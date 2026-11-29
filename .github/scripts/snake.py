"""Render assets/snake.svg: a contribution snake over the MERGED calendar of all accounts (stdlib only).

Called from stats.py (which already fetched the per-day counts). The grid is the last 53 weeks,
Sunday-first like GitHub's. A silver snake wanders a random route (new every day), visiting every
lit cell; an eaten cell dims for a moment and lights back up within about a second.
"""
import random
from datetime import timedelta
from xml.sax.saxutils import escape

MONO = "'JetBrains Mono','Cascadia Code','Fira Code',Consolas,'SF Mono',Menlo,'Courier New',monospace"
EMPTY = "#141820"
LEVELS = ["#2A3038", "#59616C", "#9AA2AD", "#DCE1E7"]   # 1..4, grey -> silver
HEAD, BODY = "#F7F9FB", "#C3C9D2"

W, COLS, ROWS, CELL, GAP = 900, 53, 7, 11.5, 4.0
PITCH = CELL + GAP
X0 = (W - (COLS * PITCH - GAP)) / 2
Y0 = 60
H = int(Y0 + ROWS * PITCH - GAP + 46)
STEP = 0.075          # seconds per grid step
SEGMENTS = 6
DIM_FOR = 0.25        # seconds an eaten cell stays dim
RELIGHT = 0.9         # seconds to fade back to full


def _levels(counts):
    nz = sorted(c for c in counts if c > 0)
    if not nz:
        return lambda c: 0
    q = [nz[min(int(len(nz) * f), len(nz) - 1)] for f in (0.25, 0.5, 0.75)]
    return lambda c: 0 if c <= 0 else 1 if c <= q[0] else 2 if c <= q[1] else 3 if c <= q[2] else 4


def _route(targets, valid, rng):
    """Grid route that visits every target once in random order, wiggling between them, and loops back."""
    start = rng.choice(sorted(valid))
    order = targets[:]
    rng.shuffle(order)
    if not order:  # no contributions: wander between random cells
        order = rng.sample(sorted(valid), min(12, len(valid)))
    route, cur, arrive = [start], start, {}
    for tgt in order + [start]:
        while cur != tgt:
            dc, dr = tgt[0] - cur[0], tgt[1] - cur[1]
            moves = []
            if dc:
                moves.append((1 if dc > 0 else -1, 0))
            if dr:
                moves.append((0, 1 if dr > 0 else -1))
            step = rng.choice(moves)
            nxt = (cur[0] + step[0], cur[1] + step[1])
            if nxt not in valid:  # future days in the last column: take the other axis
                step = moves[-1] if step == moves[0] else moves[0]
                nxt = (cur[0] + step[0], cur[1] + step[1])
            cur = nxt
            route.append(cur)
        arrive.setdefault(tgt, len(route) - 1)
    return route, arrive


def render_snake(days, today, users):
    this_sunday = today - timedelta(days=(today.weekday() + 1) % 7)
    start = this_sunday - timedelta(weeks=COLS - 1)
    cells = []
    for c in range(COLS):
        for r in range(ROWS):
            d = start + timedelta(days=c * 7 + r)
            if d <= today:
                cells.append((c, r, d, days.get(d.isoformat(), 0)))
    lvl = _levels([x[3] for x in cells])
    total = sum(x[3] for x in cells)
    valid = {(c, r) for c, r, _, _ in cells}
    lit = [(c, r) for c, r, _, n in cells if n > 0]

    rng = random.Random(today.toordinal())          # a new route every day
    route, arrive = _route(lit, valid, rng)
    T = round((len(route) - 1) * STEP, 2)
    lead = SEGMENTS * STEP

    p_dim = 100 * 0.08 / T
    p_hold = 100 * DIM_FOR / T
    p_back = 100 * (DIM_FOR + RELIGHT) / T
    css = [f".s-e{{fill:{EMPTY}}}"]
    for i, col in enumerate(LEVELS, 1):
        css.append(f".s-l{i}{{fill:{col};animation:s-k{i} {T}s linear infinite both}}"
                   f"@keyframes s-k{i}{{0%{{fill:{col}}}{p_dim:.3f}%,{p_hold:.3f}%{{fill:{EMPTY}}}{p_back:.3f}%,100%{{fill:{col}}}}}")
    css.append(".s-tw{animation:s-tw 3s ease-in-out infinite}@keyframes s-tw{0%,100%{opacity:.35}50%{opacity:1}}")
    css.append("@media (prefers-reduced-motion: reduce){*{animation:none!important}.s-snake{display:none}}")

    def centre(c, r):
        return X0 + c * PITCH + CELL / 2, Y0 + r * PITCH + CELL / 2

    o = [f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-labelledby="s-t">',
         f'<title id="s-t">{escape(f"{total} contributions in the last year across {" + ".join(users)}")}</title>',
         f'<style>{"".join(css)}</style>',
         '<defs><linearGradient id="s-bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#06070A"/><stop offset=".55" stop-color="#0A0D12"/><stop offset="1" stop-color="#0E1218"/></linearGradient>'
         '<radialGradient id="s-gl" cx=".5" cy="0" r=".7"><stop offset="0" stop-color="#D6DBE2" stop-opacity=".08"/><stop offset="1" stop-color="#D6DBE2" stop-opacity="0"/></radialGradient>'
         '<filter id="s-glow" x="-100%" y="-100%" width="300%" height="300%"><feGaussianBlur stdDeviation="2.2" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>',
         f'<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="14" fill="url(#s-bg)" stroke="#1E232B"/>',
         f'<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="14" fill="url(#s-gl)"/>',
         f'<text x="{X0}" y="38" font-family="{MONO}" font-size="15" fill="#A3ABB5"><tspan fill="#59616C">//</tspan> contributions</text>',
         f'<circle class="s-tw" cx="{W - X0 - 196}" cy="33" r="3" fill="{BODY}"/>',
         f'<text x="{W - X0}" y="38" text-anchor="end" font-family="{MONO}" font-size="15" fill="#A3ABB5">{total} in the last year</text>']
    for c, r, d, cnt in cells:
        x, y = X0 + c * PITCH, Y0 + r * PITCH
        lv = lvl(cnt)
        if lv == 0:
            o.append(f'<rect class="s-e" x="{x:.1f}" y="{y:.1f}" width="{CELL}" height="{CELL}" rx="2.5"/>')
        else:
            delay = arrive.get((c, r), 0) * STEP - lead
            o.append(f'<rect class="s-l{lv}" style="animation-delay:{delay:.2f}s" x="{x:.1f}" y="{y:.1f}" width="{CELL}" height="{CELL}" rx="2.5">'
                     f'<title>{d.isoformat()}: {cnt}</title></rect>')
    path = "M" + " L".join("%.1f,%.1f" % centre(c, r) for c, r in route)
    o.append(f'<path id="s-path" d="{path}" fill="none" stroke="none"/>')
    o.append('<g class="s-snake">')
    for k in range(SEGMENTS - 1, -1, -1):
        size = CELL + 1.5 - k * 1.1
        op = 1 - k * 0.13
        fill = HEAD if k == 0 else BODY
        filt = ' filter="url(#s-glow)"' if k == 0 else ""
        begin = -(SEGMENTS - k) * STEP
        o.append(f'<rect x="{-size / 2:.2f}" y="{-size / 2:.2f}" width="{size:.2f}" height="{size:.2f}" rx="{size * .32:.1f}" fill="{fill}" opacity="{op:.2f}"{filt}>'
                 f'<animateMotion dur="{T}s" begin="{begin:.2f}s" repeatCount="indefinite" calcMode="linear" rotate="0"><mpath href="#s-path" xlink:href="#s-path"/></animateMotion></rect>')
    o.append("</g>")
    fy = H - 17
    o.append(f'<text x="{X0}" y="{fy}" font-family="{MONO}" font-size="13" fill="#6E7681">{escape(" + ".join(users))}</text>')
    o.append(f'<g font-family="{MONO}" font-size="13" fill="#6E7681" text-anchor="end"><text x="{W - X0 - 124}" y="{fy}">less</text>'
             + "".join(f'<rect x="{W - X0 - 116 + i * 15}" y="{fy - 10.5}" width="11" height="11" rx="2.5" fill="{c}"/>' for i, c in enumerate([EMPTY] + LEVELS))
             + f'<text x="{W - X0}" y="{fy}">more</text></g>')
    o.append("</svg>")
    return "".join(o)
