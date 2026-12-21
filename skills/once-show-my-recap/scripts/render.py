import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import terminal


def local_time(value, zone):
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(zone)


def name(identifier):
    label = identifier.replace("-", " ").replace("_", " ")
    return label[:1].upper() + label[1:]


def target_path(subject, focus):
    path = subject["target_path"]
    targets = {target["id"]: target for target in subject["current_targets"]}
    if focus and focus not in targets:
        raise ValueError(f"Unknown focus for {subject['id']}: {focus}")
    current = focus or path["recent_practice"]
    done = path["done"] if path["done"] != focus else None
    steps = [("Done", done), ("Current" if focus else "Recent practice", current),
             ("Suggested next", path["suggested_next"] if subject["enabled"] else None)]
    result = []
    seen = set()
    for label, identifier in steps:
        if not identifier or identifier in seen:
            result.append((label, "—", None))
            continue
        seen.add(identifier)
        target = targets[identifier]
        fill = None
        if label == "Done":
            fill = 4
        elif identifier == current and not target.get("stage_basis"):
            fill = {"Understood": 2, "Practised": 3, "Applied": 4, "Mastered": 4}.get(target["stage"])
        result.append((label, name(identifier), fill))
    return result


def review_dates(subject, zone, today):
    targets = []
    groups = {"Overdue": [], "Today": [], "Upcoming": []} if subject["enabled"] else {}
    for target in subject["current_targets"]:
        title = name(target["id"])
        stage = target["stage"] + (" (legacy)" if target.get("stage_basis") else "")
        when = "—"
        if target["next_review_at"]:
            due = local_time(target["next_review_at"], zone)
            when = due.strftime("%Y-%m-%d %H:%M")
            if groups:
                group = "Today"
                if due.date() < today:
                    group = "Overdue"
                elif due.date() > today:
                    group = "Upcoming"
                groups[group].append((title, when))
        targets.append((title, stage, target["weakpoint"] or "—", when))
    for reviews in groups.values():
        reviews.sort(key=lambda pair: pair[1])
    return targets, groups


def more_details(subject, total, days, targets):
    lines = []
    if days:
        rate = total / days
        average = f"{rate:.2g}" if rate < 0.01 else f"{rate:.2f}"
        lines.append(f"{average} assessed records per calendar day")
    results = subject["period_results"]
    lines.append("Ungraded · " + " · ".join(f"{results[key]} {key}" for key in ("reported", "observed", "unknown")))
    ratings = subject["period_legacy_ratings"]
    lines.append("Legacy ratings · " + (", ".join(f"{n} {key}" for key, n in ratings.items()) or "none"))
    coverage = subject["word_coverage"]
    if coverage["status"] == "complete":
        lines.append(f"{coverage['analyzed_words']} words analyzed across {coverage['source_count']} sources")
    else:
        lines.append(f"Word coverage · {coverage['status']}")
    if subject["enabled"]:
        weak = [row for row in targets if row[2] != "—" and row[1] != "Mastered"]
        weak.sort(key=lambda row: row[3])
        if weak:
            lines.append(f"Try {weak[0][0]} from memory, then check the recorded weak point.")
        if len(weak) > 1:
            lines.append(f"Apply {weak[1][0]} in a new example and check it without hints.")
    return lines


def build_view(report, *, focus=None, today=None):
    chart = report["chart"]
    zone = timezone.utc if chart["timezone"] == "UTC" else ZoneInfo(chart["timezone"])
    today = today or datetime.now(zone).date()
    period = report["period"]
    if period["from"]:
        start = local_time(period["from"], zone).date()
        end = local_time(period["to"], timezone.utc) - timedelta(microseconds=1)
        span = f"{start} – {end.astimezone(zone).date()}"
    else:
        span = "No recorded history"
    subjects = []
    keys = [outcome.lower() for outcome in terminal.OUTCOMES]
    dates = chart["bucket_starts"]
    peak = 0
    for subject in report["subjects"]:
        rows = subject["activity_buckets"]
        if len(dates) != len(rows):
            raise ValueError("Activity dates and counts differ in length")
        buckets = [(day, [row[key] for key in keys]) for day, row in zip(dates, rows)]
        counts = [subject["period_results"][key] for key in keys]
        if counts != [sum(row[key] for row in rows) for key in keys]:
            raise ValueError("Activity totals disagree with the period results")
        peak = max(peak, max((sum(values) for _, values in buckets), default=0))
        targets, reviews = review_dates(subject, zone, today)
        total = sum(counts)
        empty = ""
        if not total:
            empty = "No assessed activity"
            if any(subject["period_results"].values()) or subject["period_legacy_ratings"]:
                empty += " · ungraded or legacy records in More details"
        subjects.append({
            "title": subject["title"], "enabled": subject["enabled"], "buckets": buckets, "counts": counts,
            "path": target_path(subject, (focus or {}).get(subject["id"])), "empty": empty,
            "targets": targets, "reviews": reviews,
            "details": more_details(subject, total, chart["calendar_days"], targets),
        })
    step = 10 ** max(0, len(str(peak)) - 1)
    scale = max(1, (peak + step - 1) // step * step)
    return {"period": f"{span} · {chart['timezone']}", "subjects": subjects, "scale": scale, "unit": chart["unit"]}


def main():
    parser = argparse.ArgumentParser(description="Format a read-only visual recap for the active reply.")
    parser.add_argument("format", nargs="?", default="cli",
                        choices=("cli", "ui", "ui-image", "cli-image", "ascii", "text"),
                        help="default: native Unicode charts. Reserve ASCII for restricted terminals.")
    parser.add_argument("--theme", choices=("auto", "dark", "light"), default="auto")
    parser.add_argument("--focus", nargs=2, action="append", metavar=("SUBJECT", "TARGET"))
    parser.add_argument("--width", type=int, default=72)
    parser.add_argument("--details", action="store_true")
    parser.add_argument("--output", type=Path, help="write to a new file in the host's supported output directory")
    args = parser.parse_args()
    try:
        view = build_view(json.load(sys.stdin.buffer), focus=dict(args.focus or []))
        if args.format == "ui":
            import ui
            result = ui.render(view, args.theme)
        elif args.format in ("ui-image", "cli-image"):
            import graphic
            result = graphic.render(view, args.theme, round_mix=args.format == "ui-image")
        elif args.format == "text":
            result = terminal.render_text(view, details=args.details)
        else:
            result = terminal.render(view, args.width, details=args.details, ascii_chart=args.format == "ascii")
            if not args.output:
                try:
                    result.encode(sys.stdout.encoding)
                except UnicodeEncodeError:
                    result = terminal.as_ascii(result).encode("ascii", "replace").decode("ascii")
        if args.output:
            with args.output.open("x", encoding="utf-8") as stream:
                stream.write(result)
        else:
            print(result)
    except (ValueError, KeyError, OSError, OverflowError) as error:
        parser.error(f"Cannot render recap: {error}")


if __name__ == "__main__":
    main()
