from datetime import date
from html import escape
from math import ceil
from pathlib import Path

from palette import DARK, LIGHT
from terminal import OUTCOMES


def colors(palette):
    variables = [f"--{key}:{value}" for key, value in palette.items() if key != "fills"]
    variables.extend(f"--fill-{index}:{value}" for index, value in enumerate(palette["fills"]))
    return ";".join(variables)


def history(buckets, unit, scale):
    columns = ceil(len(buckets) / ceil(len(buckets) / 36))
    plots = []
    for start in range(0, len(buckets), columns):
        row = buckets[start:start + columns]
        labels = min(5, len(row))
        ticks = {round(i * (len(row) - 1) / max(1, labels - 1)) for i in range(labels)}
        bars = []
        for index, (day, counts) in enumerate(row):
            stamp = date.fromisoformat(day)
            label = stamp.strftime("%b %y" if unit == "month" else "%d %b") if index in ticks else ""
            segments = "".join(
                f'<i class="f{n}" style="height:{count / scale:.6%}"></i>'
                for n, count in enumerate(counts) if count
            )
            parts = [f"{key} {count}" for key, count in zip(OUTCOMES, counts) if count]
            description = " · ".join([day, str(sum(counts)), *parts])
            bars.append(f'<button type="button" aria-label="{description}">{segments}<span>{label}</span></button>'
                        f'<output>{description}</output>')
        plots.append(f'<div class="history"><div class="axis"><span>{scale}</span><span>0</span></div>'
                     f'<div class="plot" style="--columns:{columns}">{"".join(bars)}</div></div>')
    return "".join(plots)


def mix(counts):
    total = sum(counts)
    stops, legend = [], []
    position = 0
    for index, (key, count) in enumerate(zip(OUTCOMES, counts)):
        if count:
            stops.append(f"var(--fill-{index}) {position / total:.6%} {(position + count) / total:.6%}")
            position += count
        legend.append(f'<li><i class="f{index}"></i>{key}<b>{count}</b></li>')
    return (f'<section class="mix"><h4>Activity mix <span>{total}</span></h4>'
            f'<div class="pie" aria-hidden="true" style="background:conic-gradient({",".join(stops)})"></div>'
            f'<ul>{"".join(legend)}</ul></section>')


def timeline(steps):
    items = []
    for (label, title, fill), marker in zip(steps, ("✓", "›", "–")):
        style = f"f{fill}" if fill is not None else "empty"
        symbol = marker if title != "—" else "–"
        items.append(f'<li><i class="{style}" aria-hidden="true">{symbol}</i>'
                     f'<span>{label}</span><b>{escape(title)}</b></li>')
    return '<h4>Target path</h4><ol class="path">' + "".join(items) + "</ol>"


def disclosure(subject):
    body = [f"<p>{escape(line)}</p>" for line in subject["details"]]
    for group, reviews in subject["reviews"].items():
        if reviews:
            items = "".join(f"<li>{escape(title)} <time>{when}</time></li>" for title, when in reviews)
            body.append(f'<h4>{group} · {len(reviews)}</h4><ul class="reviews">{items}</ul>')
    if subject["targets"]:
        rows = []
        for title, stage, weakness, when in subject["targets"]:
            notes = []
            if weakness != "—":
                notes.append(escape(weakness))
            if not subject["enabled"] and when != "—":
                notes.append(when)
            note = f'<small>{" · ".join(notes)}</small>' if notes else ""
            rows.append(f'<tr><th scope="row">{escape(title)}{note}</th><td>{escape(stage)}</td></tr>')
        body.append('<h4>All targets</h4><table><thead><tr><th>Target</th><th>Stage</th></tr></thead>'
                    f'<tbody>{"".join(rows)}</tbody></table>')
    return '<details><summary>More details</summary>' + "".join(body) + '</details>'


def render(view, theme):
    css = (Path(__file__).parent.parent / "assets" / "recap.css").read_text(encoding="utf-8")
    css = css.replace("LIGHT_PALETTE", colors(LIGHT)).replace("DARK_PALETTE", colors(DARK))
    panels = []
    for subject in view["subjects"]:
        title = escape(subject["title"]) + ("" if subject["enabled"] else " · Paused")
        if subject["empty"]:
            charts = f'<p class="notice">{escape(subject["empty"])}</p>'
        else:
            bars = history(subject["buckets"], view["unit"], view["scale"])
            charts = (f'<div class="charts"><section><h4>Recorded activity · by {view["unit"]}</h4>'
                      f'{bars}</section>{mix(subject["counts"])}</div>')
        panels.append(f'<article><h3>{title}</h3>{charts}{timeline(subject["path"])}'
                      f'{disclosure(subject)}</article>')
    return (f'<section id="study-recap" data-mode="{theme}" aria-label="Study recap">'
            f'<style>{css}</style><header>{escape(view["period"])}</header>{"".join(panels)}</section>')
