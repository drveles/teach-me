import re
import unicodedata
from datetime import date
from itertools import zip_longest
from math import ceil, gcd


OUTCOMES = ("Incorrect", "Assisted", "Understood", "Independent", "Applied")
TILES = ("■", "▩", "▦", "▣", "□")
ASCII_CHART = str.maketrans({
    **dict(zip(TILES, "#%x+o")),
    "│": "|", "─": "-", "┌": "+", "┐": "+", "└": "+", "┘": "+", "┬": "+",
    "·": ".", "—": "-", "–": "-", "’": "'",
})


def display_width(text):
    return sum(2 if unicodedata.east_asian_width(char) in ("W", "F") else 1
               for char in text if not unicodedata.combining(char))


def clean(text):
    text = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", text)
    return "".join(" " if unicodedata.category(char).startswith("C") else char for char in text).replace("`", "’")


def wrap(text, width):
    lines = []
    line = ""
    for word in clean(text).split():
        if line and display_width(line) + display_width(word) + 1 <= width:
            line += " " + word
            continue
        if line:
            lines.append(line)
        line = ""
        used = 0
        for char in word:
            size = display_width(char)
            if line and used + size > width:
                lines.append(line)
                line, used = "", 0
            line += char
            used += size
    return lines + [line]


def apportion(counts, slots):
    total = sum(counts)
    if not total:
        return [0] * len(counts)
    shares = [count * slots // total for count in counts]
    order = sorted(range(len(counts)), key=lambda index: counts[index] * slots % total, reverse=True)
    for index in order[:slots - sum(shares)]:
        shares[index] += 1
    return shares


def tile_grid(counts, max_side):
    if not sum(counts) or max_side < 1:
        return [], False
    denominator = sum(counts) // gcd(*counts)
    side = next((size for size in range(1, max_side + 1) if size * size % denominator == 0), max_side)
    shares = apportion(counts, side * side)
    tiles = (index for index, count in enumerate(shares) for _ in range(count))
    grid = [[0] * side for _ in range(side)]
    half = side // 2
    for rows, columns in ((range(side), range(half)), (reversed(range(side)), range(half, side))):
        for row in rows:
            for col in columns if (side - row) % 2 else reversed(columns):
                grid[row][col] = next(tiles)
    return grid, side * side % denominator != 0


def columns(left, right, gap=3):
    offset = max(map(display_width, left)) + gap
    return [(a + " " * (offset - display_width(a)) + b).rstrip() for a, b in zip_longest(left, right, fillvalue="")]


def date_axis(buckets, unit, step):
    size = len(buckets) * step
    axis = ["─"] * size
    dates = ""
    ticks = min(len(buckets), max(1, size // 10))
    for tick in range(ticks):
        index = round(tick * (len(buckets) - 1) / max(1, ticks - 1))
        value = date.fromisoformat(buckets[index][0])
        label = value.strftime("%b %y" if unit == "month" else "%d %b")
        center = step * index + (step - 1) // 2
        axis[center] = "┬"
        start = min(size - len(label), max(0, center - len(label) // 2))
        dates = dates.ljust(start) + label
    return "".join(axis), dates


def history(buckets, scale, unit, width):
    height = min(8, scale)
    margin = len(str(scale)) + 2
    capacity = max(1, (width - margin) // 2)
    size = ceil(len(buckets) / ceil(len(buckets) / capacity))
    step = min(4, (width - margin) // size)
    for offset in range(0, len(buckets), size):
        group = buckets[offset:offset + size]
        bars = []
        for _, counts in group:
            slots = max(1, round(sum(counts) * height / scale))
            stack = "".join(fill * n for fill, n in zip(TILES, apportion(counts, slots)))
            bars.append(stack.ljust(height))
        levels = height if any(bar.strip() for bar in bars) else 0
        axis_labels = {height: str(scale)}
        if height >= 6 and height % 2 == scale % 2 == 0:
            axis_labels[height // 2] = str(scale // 2)
        for level in reversed(range(levels)):
            label = axis_labels.get(level + 1, "")
            cells = "".join(bar[level] * (step - 1) + " " for bar in bars)
            yield (label.rjust(margin - 2) + " │" + cells).rstrip()
        axis, dates = date_axis(group, unit, step)
        yield "0".rjust(margin - 2) + " └" + axis
        yield " " * margin + dates


def mix(counts, width):
    grid, approximate = tile_grid(counts, min(11, (width - 3) // 2))
    edge = "─" * (len(grid) * 2 + 1)
    square = ["┌" + edge + "┐"]
    square.extend("│ " + " ".join(TILES[index] for index in row) + " │" for row in grid)
    square.append("└" + edge + "┘")
    digits = len(str(max(counts)))
    key = [f"{tile} {label:<11} {count:>{digits}}" for tile, label, count in zip(TILES, OUTCOMES, counts)]
    heading = "Activity mix (approx.)" if approximate else "Activity mix"
    if len(square[0]) + 3 + len(key[0]) <= width:
        return [heading, *columns(square, key)]
    if len(key[0]) > width:
        key = [line for row in key for line in wrap(row, width)]
    return [*wrap(heading, width), *square, *key]


def path_lines(path, width):
    lines = ["Target path"]
    for label, name, index in path:
        mark = "·" if index is None else TILES[index]
        lines.extend(wrap(f"{mark} {label}", width))
        lines.extend("  " + line for line in wrap(name, width - 2))
    return lines


def review_summary(subject):
    return " · ".join(f"{label} {len(entries)}" for label, entries in subject["reviews"].items() if entries)


def more_details(subject):
    yield "More details"
    yield from subject["details"]
    agenda = {(name, day): label for label, entries in subject["reviews"].items() for name, day in entries}
    for name, stage, weakness, when in subject["targets"]:
        due = f"{agenda.get((name, when), '')} {when}".strip()
        yield " · ".join(value for value in (name, stage, weakness, due) if value != "—")


def subject_title(subject):
    return subject["title"] + ("" if subject["enabled"] else " (paused)")


def render(view, width, details=False, *, ascii_chart=False):
    if width < 12:
        raise ValueError("Terminal recap requires at least 12 columns")
    lines = wrap(view["period"], width)
    for subject in view["subjects"]:
        lines.extend(["", *wrap(subject_title(subject), width)])
        if subject["empty"]:
            lines.extend(wrap(subject["empty"], width))
            lines.extend(path_lines(subject["path"], width))
        else:
            heading = f"Recorded activity · {sum(subject['counts'])} · by {view['unit']}"
            lines.extend(wrap(heading, width))
            lines.extend(history(subject["buckets"], view["scale"], view["unit"], width))
            lines.append("")
            activity = mix(subject["counts"], width)
            remaining = width - max(map(display_width, activity)) - 3
            if remaining >= 19:
                lines.extend(columns(activity, path_lines(subject["path"], remaining)))
            else:
                lines.extend(activity)
                lines.extend(["", *path_lines(subject["path"], width)])
        reviews = review_summary(subject)
        if reviews:
            lines.extend(["", *wrap(reviews, width)])
        if details:
            lines.append("")
            for item in more_details(subject):
                lines.extend(wrap(item, width))
            for day, counts in subject["buckets"]:
                if sum(counts):
                    outcomes = [f"{n} {label.lower()}" for label, n in zip(OUTCOMES, counts) if n]
                    lines.extend(wrap(" · ".join([day, str(sum(counts)), *outcomes]), width))
    chart = "\n".join(lines)
    if ascii_chart:
        return chart.replace(" · ", " | ").translate(ASCII_CHART)
    return chart


def markdown(text):
    return re.sub(r"([\\*_<>{}\[\]()|#!~])", r"\\\1", clean(text))


def render_text(view, details=False):
    lines = [markdown(view["period"])]
    for subject in view["subjects"]:
        lines.extend(["", markdown(subject_title(subject)), ""])
        if subject["empty"]:
            lines.append(markdown(subject["empty"]))
        else:
            names = ("Date", *OUTCOMES)
            lengths = [10] + [max(len(label), len(str(count))) for label, count in zip(OUTCOMES, subject["counts"])]
            rows = [(day, counts) for day, counts in subject["buckets"] if sum(counts)]
            rows.append(("Total", subject["counts"]))
            lines.append("| " + " | ".join(name.ljust(n) for name, n in zip(names, lengths)) + " |")
            lines.append("| " + " | ".join("-" * n for n in lengths) + " |")
            for day, counts in rows:
                cells = [str(count).rjust(n) for count, n in zip(counts, lengths[1:])]
                lines.append(f"| {day:<10} | " + " | ".join(cells) + " |")
        lines.append("")
        lines.extend(markdown(f"{label} · {name}") for label, name, _ in subject["path"])
        reviews = review_summary(subject)
        if reviews:
            lines.append(markdown(reviews))
        if details:
            lines.append("")
            lines.extend(map(markdown, more_details(subject)))
    return "\n".join(lines)
