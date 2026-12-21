import math
from xml.etree import ElementTree as ET

from palette import DARK, LIGHT
from terminal import OUTCOMES, review_summary, subject_title, tile_grid, wrap


WIDTH = 544
MARGIN = 24
RIGHT = WIDTH - MARGIN
MIX_SIZE = 224


def colors(palette):
    styles = [
        f'.paper,.blank{{fill:{palette["paper"]}}}',
        f'text{{fill:{palette["ink"]}}}',
        f'.muted{{fill:{palette["muted"]}}}',
        f'.rule,.blank{{stroke:{palette["rule"]}}}',
        f'.grid{{stroke:{palette["faint"]}}}',
        f'.tiles{{stroke:{palette["paper"]}}}',
        f'.mark{{stroke:{palette["ink"]}}}',
        f'.arrow{{stroke:{palette["paper"]}}}',
    ]
    styles.extend(f'.f{i}{{fill:{color}}}' for i, color in enumerate(palette["fills"]))
    return "".join(styles)


def text(parent, x, y, value, size=14, anchor="start", *, muted=False, bold=False):
    attributes = {"x": str(x), "y": str(y), "font-size": str(size), "text-anchor": anchor}
    if muted:
        attributes["class"] = "muted"
    if bold:
        attributes["font-weight"] = "bold"
    ET.SubElement(parent, "text", attributes).text = str(value)


def rect(parent, x, y, width, height, fill):
    ET.SubElement(parent, "rect", {"x": str(x), "y": str(y), "width": str(width),
                                   "height": str(height), "class": fill})


def line(parent, y, left=MARGIN, right=RIGHT, style="rule"):
    ET.SubElement(parent, "path", {"d": f"M{left} {y}H{right}", "class": style})


def history(svg, y, buckets, unit, scale):
    text(svg, MARGIN, y, f"RECORDED ACTIVITY · PER {unit.upper()}", bold=True)
    left = MARGIN + 12 + len(str(scale)) * 8
    columns = math.ceil(len(buckets) / math.ceil(len(buckets) / 32))
    step = (RIGHT - left) / columns
    height = 112
    for offset in range(0, len(buckets), columns):
        baseline = y + 24 + height
        row = buckets[offset:offset + columns]
        for tick in sorted({0, scale // 2, scale}):
            pos = round(baseline - tick * height / scale)
            line(svg, pos, left, RIGHT, "grid" if tick else "rule")
            text(svg, left - 8, pos + 4, tick, 12, "end", muted=True)
        stride = math.ceil((64 if unit == "month" else 48) / step)
        gaps = max(1, (len(row) - 1) // stride)
        ticks = {round(i * (len(row) - 1) / gaps) for i in range(gaps + 1)}
        for i, (start, counts) in enumerate(row):
            column = ET.SubElement(svg, "g")
            values = [f"{name} {n}" for name, n in zip(OUTCOMES, counts) if n]
            ET.SubElement(column, "title").text = " · ".join([start, str(sum(counts)), *values])
            center = left + (i + .5) * step
            bottom = baseline
            for index, count in enumerate(counts):
                if count:
                    size = count * height / scale
                    bottom -= size
                    rect(column, round(center - step * .3, 2), round(bottom, 3),
                         round(step * .6, 2), round(size, 3), f"f{index}")
            if i in ticks:
                date = start[:7] if unit == "month" else start[5:]
                text(column, round(center), baseline + 20, date, 12, "middle", muted=True)
        y = baseline + 36
    return y + 12


def pie(svg, y, counts):
    group = ET.SubElement(svg, "g", {"class": "pie"})
    radius = MIX_SIZE // 2
    x, y = MARGIN + radius, y + radius
    total = sum(counts)
    start = f"{x} {y - radius}"
    cumulative = 0
    for index, count in enumerate(counts):
        if not count:
            continue
        if count == total:
            ET.SubElement(group, "circle", {"cx": str(x), "cy": str(y), "r": str(radius), "class": f"f{index}"})
            return
        cumulative += count
        angle = math.tau * cumulative / total
        end = f"{x + radius * math.sin(angle):.4f} {y - radius * math.cos(angle):.4f}"
        arc = f"M{x} {y}L{start}A{radius} {radius} 0 {int(count * 2 > total)} 1 {end}Z"
        ET.SubElement(group, "path", {"d": arc, "class": f"f{index}"})
        start = end


def mix(svg, y, counts, round_mix):
    approximate = False
    top = y + 16
    if round_mix:
        pie(svg, top, counts)
    else:
        grid, approximate = tile_grid(counts, MIX_SIZE // 8)
        group = ET.SubElement(svg, "g", {"class": "tiles", "shape-rendering": "crispEdges"})
        edge = MIX_SIZE // len(grid)
        inset = (MIX_SIZE - edge * len(grid)) // 2
        for row, values in enumerate(grid):
            for col, index in enumerate(values):
                rect(group, MARGIN + inset + col * edge, top + inset + row * edge, edge, edge, f"f{index}")
    text(svg, MARGIN, y, "ACTIVITY MIX" + (" · APPROXIMATE GRID" if approximate else ""), bold=True)
    legend = ET.SubElement(svg, "g", {"class": "legend"})
    x = MARGIN + MIX_SIZE + 32
    for i, (name, count) in enumerate(zip(OUTCOMES, counts)):
        pos = top + 36 + i * 31
        rect(legend, x, pos - 12, 14, 14, f"f{i}")
        text(legend, x + 24, pos, name, 15, bold=True)
        text(legend, RIGHT, pos, count, 15, "end", bold=True)
    text(legend, x + 24, top + 202, "Total", muted=True)
    text(legend, RIGHT, top + 202, sum(counts), 14, "end", muted=True)
    return top + MIX_SIZE + 24


def timeline(svg, y, path):
    group = ET.SubElement(svg, "g", {"class": "timeline"})
    line(group, y)
    center = WIDTH // 2
    spacing = (RIGHT - MARGIN) // 3
    line(group, y + 34, center - spacing, center + spacing)
    bottom = y
    for i, (label, name, fill) in enumerate(path):
        x = center + (i - 1) * spacing
        rect(group, x - 13, y + 21, 26, 26, "blank" if fill is None else f"f{fill}")
        mark = "M-5 0l3 3 7-7" if i == 0 else "M-2 -5l5 5-5 5"
        ET.SubElement(group, "path", {"class": "arrow" if fill == 3 else "mark",
                                      "transform": f"translate({x} {y + 34})",
                                      "d": "M-4 0h8" if name == "—" or i == 2 else mark,
                                      "fill": "none", "stroke-width": "2"})
        text(group, x, y + 69, label, 13, "middle", muted=True)
        for j, part in enumerate(wrap(name, 17)):
            pos = y + 91 + j * 18
            text(group, x, pos, part, 14, "middle", bold=True)
            bottom = max(bottom, pos)
    return bottom + 32


def render(view, theme, *, round_mix=False):
    svg = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", width=str(WIDTH),
                     attrib={"font-family": "Menlo, Consolas, monospace"})
    style = colors(DARK if theme == "dark" else LIGHT)
    if theme == "auto":
        style += "@media (prefers-color-scheme:dark){" + colors(DARK) + "}"
    ET.SubElement(svg, "style").text = style
    rect(svg, 0, 0, WIDTH, "100%", "paper")
    y = 16
    for i, subject in enumerate(view["subjects"]):
        for part in wrap(subject_title(subject), 38):
            y += 24
            text(svg, MARGIN, y, part, 20, bold=True)
        if i == 0:
            for part in wrap(view["period"], 57):
                y += 21
                text(svg, MARGIN, y, part, 13, muted=True)
        line(svg, y + 16)
        y += 48
        if subject["buckets"] and not subject["empty"]:
            y = history(svg, y, subject["buckets"], view["unit"], view["scale"])
        if subject["empty"]:
            for part in wrap(subject["empty"], 54):
                text(svg, MARGIN, y, part)
                y += 20
        else:
            y = mix(svg, y, subject["counts"], round_mix)
        y = timeline(svg, y, subject["path"])
        summary = review_summary(subject)
        if summary:
            for part in wrap(summary, 57):
                text(svg, WIDTH // 2, y, part, 13, "middle", muted=True)
                y += 22
    svg.set("height", str(y))
    svg.set("viewBox", f"0 0 {WIDTH} {y}")
    return ET.tostring(svg, encoding="unicode")
