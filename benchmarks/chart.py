"""Draw the native latency chart with a separate zero-based scale per operation."""

import json
from statistics import median

import runtime

# Label, colour and data order are kept together for colour-blind readers.
CLIENTS = (("Git Inn", "#43618c"), ("Cinch Inn", "#157865"), ("Blood Inn", "#ae3454"))
PANELS = ((24, 3, "Book"), (24, 4, "Leave"), (24, 5, "Full status"),
          (24, 6, "Fast status"), (1, 7, "Git fetch"), (1, 8, "Last-room race"))


def draw(samples):
    runtime.validate(samples)
    if samples["sizes"] != [1, 6, 24] or samples["rounds"] != 30:
        raise ValueError("Expected the complete runtime sample")
    lines = ['<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="624" viewBox="0 0 1000 624" role="img">',
             '<title>Native command latency in milliseconds</title>',
             '<desc>Bars show the median of 30 runs. Dots show p95. Each panel starts at zero.</desc>',
             '<rect width="1000" height="624" rx="14" fill="#f7f8fb"/>',
             '<g font-family="system-ui, sans-serif" fill="#1e293b">',
             '<text x="26" y="40" font-weight="700" font-size="24">Native command latency</text>',
             '<text x="26" y="66" font-size="15">Median bar and p95 dot in ms · 30 runs · Independent scales from zero</text>']
    for i, (rooms, index, title) in enumerate(PANELS):
        x, y = 22 + i % 2 * 485, 88 + i // 2 * 174
        values = [sorted(row[index] / 1e6 for row in samples["rows"]
                         if row[0] == rooms and row[2] == name) for name in runtime.CLIENTS]
        scale = 200 / max(v[28] for v in values)
        unit = "rooms" if rooms > 1 else "room"
        lines += [f'<g transform="translate({x} {y})">',
                  '<rect width="470" height="160" rx="10" fill="white" stroke="#e1e6ed"/>',
                  f'<text x="16" y="29" font-size="17" font-weight="600">{title} · {rooms} {unit}</text>',
                  '<text x="454" y="29" text-anchor="end" font-size="13">Median / p95</text>']
        for j, ((label, color), times) in enumerate(zip(CLIENTS, values)):
            mid, high = median(times), times[28]
            width, dot, pos = mid * scale, 98 + high * scale, 58 + 36 * j
            lines += [f'<text x="15" y="{pos+5}" font-size="14">{label}</text>',
                      f'<rect x="98" y="{pos-7}" width="{width:.2f}" height="14" rx="2" fill="{color}"/>',
                      f'<circle cx="{dot:.2f}" cy="{pos}" r="4" fill="{color}" stroke="white"/>',
                      f'<text x="454" y="{pos+5}" text-anchor="end" font-size="14" '
                      f'style="font-variant-numeric:tabular-nums">{mid:.2f} / {high:.2f}</text>']
        lines.append("</g>")
    return "\n".join([*lines, "</g>", "</svg>", ""])


if __name__ == "__main__":
    import sys
    print(draw(json.load(sys.stdin)), end="")
