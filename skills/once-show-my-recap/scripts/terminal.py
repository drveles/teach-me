import re
import unicodedata
from datetime import date
from itertools import zip_longest
from math import ceil, gcd, isqrt


OUTCOMES = ("Incorrect", "Assisted", "Understood", "Independent", "Applied")
FILLS = "█▓░▒⢁"
BAR_TOPS = " ▁▂▃▄▅▆▇"
ASCII_CHART = str.maketrans({
    **dict(zip(FILLS, "#%x+o")),
    **dict.fromkeys(BAR_TOPS[1:], "#"),
    **dict.fromkeys("┌┐└┘┬┴├┤┼", "+"),
    "│": "|", "─": "-", "□": "O", "✓": "v", "›": ">",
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
    total = sum(counts)
    if not total or max_side < 1:
        return [], False
    denominator = total // gcd(*counts)
    exact = next((n for n in range(1, max_side + 1) if n * n % denominator == 0), None)
    side = exact or min(max_side, isqrt(denominator - 1) + 1)
    shares = apportion(counts, side * side)
    if side * side >= sum(count > 0 for count in counts):
        for index, count in enumerate(counts):
            if count and not shares[index]:
                donors = (i for i, n in enumerate(shares) if n > 1)
                donor = max(donors, key=lambda i: shares[i] * total - counts[i] * side * side)
                shares[donor] -= 1
                shares[index] = 1
    tiles = (index for index, count in enumerate(shares) for _ in range(count))
    grid = [[0] * side for _ in range(side)]
    half = side // 2
    for rows, columns in ((range(side), range(half)), (reversed(range(side)), range(half, side))):
        for row in rows:
            for col in columns if (side - row) % 2 else reversed(columns):
                grid[row][col] = next(tiles)
    return grid, exact is None


def columns(left, right, gap=3):
    offset = max(map(display_width, left)) + gap
    return [(a + " " * (offset - display_width(a)) + b).rstrip() for a, b in zip_longest(left, right, fillvalue="")]


def date_axis(buckets, pattern, step):
    size = len(buckets) * step
    labels = [date.fromisoformat(day).strftime(pattern) for day, _ in buckets]
    label_width = max(map(len, labels))
    ticks = min(len(labels), max(1, (size + 1) // (label_width + 1)))
    while ticks:
        axis = ["─"] * size
        line = ""
        for tick in range(ticks):
            index = round(tick * (len(labels) - 1) / max(1, ticks - 1))
            center = step * index + (step - 1) // 2
            start = max(0, min(size - label_width, center - (label_width - 1) // 2))
            if line and start <= len(line):
                break
            axis[center] = "┬"
            line = line.ljust(start) + labels[index]
        else:
            return "".join(axis), line
        ticks -= 1


def bar(counts, height, scale):
    total = sum(counts)
    if not total:
        return " " * height
    eighths = max(1, round(total * height * 8 / scale))
    full, top = divmod(eighths, 8)
    stack = "".join(fill * n for fill, n in zip(FILLS, apportion(counts, full)))
    if top:
        stack += BAR_TOPS[top]
    return stack.ljust(height)


def history(buckets, scale, unit, width):
    first, last = buckets[0][0], buckets[-1][0]
    pattern = "%d %b"
    if unit == "month":
        pattern = "%b" if first[:4] == last[:4] else "%b %y"
    elif unit == "day" and first[:7] == last[:7]:
        pattern = "%d"
    height = min(8, scale)
    margin = len(str(scale)) + 2
    capacity = max(1, (width - margin) // 2)
    size = ceil(len(buckets) / ceil(len(buckets) / capacity))
    step = min(9, (width - margin) // size)
    bar_width = round(step * 2 / 3)
    for offset in range(0, len(buckets), size):
        group = buckets[offset:offset + size]
        bars = [bar(counts, height, scale) for _, counts in group]
        levels = height if any(column.strip() for column in bars) else 0
        axis_labels = {height: str(scale)}
        if height >= 6 and height % 2 == scale % 2 == 0:
            axis_labels[height // 2] = str(scale // 2)
        for level in reversed(range(levels)):
            label = axis_labels.get(level + 1, "")
            cells = "".join((column[level] * bar_width).center(step) for column in bars)
            yield (label.rjust(margin - 2) + " │" + cells).rstrip()
        axis, dates = date_axis(group, pattern, step)
        yield "0".rjust(margin - 2) + " └" + axis
        yield " " * margin + dates


def mix(counts, width):
    grid, approximate = tile_grid(counts, (width - 1) // 3)
    side = len(grid)
    digits = len(str(sum(counts)))
    key = [f"{fill} {label:<11} {count:>{digits}}" for fill, label, count in zip(FILLS, OUTCOMES, counts)]
    key.append(f"  {'Total':<11} {sum(counts):>{digits}}")
    beside_legend = width - len(key[0]) - 3
    available = beside_legend if side * 3 + 1 <= beside_legend else width
    edge = 3 if side * 4 + 1 <= available else 2
    rule = "─" * edge
    square = ["┌" + "┬".join([rule] * side) + "┐"]
    separator = "├" + "┼".join([rule] * side) + "┤"
    for row in grid:
        if len(square) > 1:
            square.append(separator)
        square.append("│" + "│".join(FILLS[index] * edge for index in row) + "│")
    square.append("└" + "┴".join([rule] * side) + "┘")
    heading = "Activity mix (approx.)" if approximate else "Activity mix"
    if len(square[0]) <= beside_legend:
        padding = max(0, (len(square) - len(key)) // 2)
        return [heading, *columns(square, [""] * padding + key)]
    if len(key[0]) > width:
        key = [line for row in key for line in wrap(row, width)]
    return [*wrap(heading, width), *square, *key]


def path_lines(path, width):
    cell = (width - 2) // 3
    centers = [cell // 2 + i * (cell + 1) for i in range(3)]
    track = [" "] * centers[0] + ["─"] * (centers[-1] - centers[0] + 1)
    for center, (_, _, index), symbol in zip(centers, path, ("✓", "›", "□")):
        if index is None:
            track[center] = "□"
        else:
            track[center - 1:center + 2] = FILLS[index] + symbol + FILLS[index]
    lines = ["Target path", "".join(track)]
    labels, names, _ = zip(*path)
    for values in (labels, names):
        blocks = [wrap(value, cell) for value in values]
        for row in zip_longest(*blocks, fillvalue=""):
            cells = [value.center(cell - display_width(value) + len(value)) for value in row]
            lines.append(" ".join(cells).rstrip())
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


def as_ascii(chart):
    return chart.replace(" · ", " | ").translate(ASCII_CHART)


def render(view, width, details=False, *, ascii_chart=False):
    if width < 12:
        raise ValueError("Terminal recap requires at least 12 columns")
    lines = wrap(view["period"], width)
    for subject in view["subjects"]:
        lines.extend(["", *wrap(subject_title(subject), width)])
        if subject["empty"]:
            lines.extend([*wrap("Recorded activity", width), *wrap(subject["empty"], width)])
            lines.extend(["", "Activity mix", *wrap("No assessed outcomes", width)])
        else:
            heading = f"Recorded activity · {sum(subject['counts'])} · by {view['unit']}"
            lines.extend(wrap(heading, width))
            lines.extend(history(subject["buckets"], view["scale"], view["unit"], width))
            lines.append("")
            lines.extend(mix(subject["counts"], width))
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
    return as_ascii(chart) if ascii_chart else chart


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
