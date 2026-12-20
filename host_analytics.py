"""Reproducible, offline exports for completed presenter runs."""

import csv
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, timezone
from io import BytesIO, StringIO
from pathlib import Path

import constants as const


@dataclass(frozen=True)
class BlockOutcome:
    card_id: str
    title: str
    section: str
    planned_minutes: int
    actual_minutes: int
    status: str


@dataclass(frozen=True)
class HostAnalytics:
    planned_minutes: int
    outcomes: tuple[BlockOutcome, ...]
    requests_by_type: tuple[tuple[str, int], ...]
    report_date: date
    cards_by_section: tuple[tuple[str, int], ...]
    unknown: int
    refused: int

    @property
    def actual_minutes(self):
        return sum(row.actual_minutes for row in self.outcomes)

def build_analytics(*, planned_minutes, outcomes, analysis_records, cards=(),
                    run_id=None, report_date=None):
    """Take final slot outcomes and already parsed, authorized analysis records."""
    rows = tuple(BlockOutcome(
        card_id=row["card_id"], title=row["title"], section=row["section"],
        planned_minutes=row["planned_minutes"], actual_minutes=row["actual_minutes"],
        status=row["status"],
    ) for row in outcomes)
    minutes = [planned_minutes]
    for row in rows:
        minutes.extend((row.planned_minutes, row.actual_minutes))
        if row.status not in {"completed", "skipped"}:
            raise ValueError(f"Unknown final block status: {row.status}")
        if row.status == "skipped" and row.actual_minutes != 0:
            raise ValueError("A skipped slot cannot add minutes")
    if any(type(value) is not int or value < 0 for value in minutes):
        raise ValueError("Durations must be non-negative integer minutes")

    requests = Counter()
    statuses = Counter()
    for record in analysis_records:
        if not isinstance(record, Mapping) or record.get("kind") != const.ANALYSIS_KIND:
            continue
        if run_id is not None and record.get("run_id") != run_id:
            continue
        result = record.get("result")
        if not isinstance(result, Mapping):
            continue
        status = result.get("status", record.get("source"))
        if status in (const.UNKNOWN, const.REFUSED):
            statuses[status] += 1
        kind = result.get("event_type")
        requests[kind.strip() if isinstance(kind, str) and kind.strip() else "Не определён"] += 1
    report_date = report_date if report_date is not None else datetime.now(timezone.utc).date()
    sections = Counter(card[const.SECTION] for card in cards)
    return HostAnalytics(planned_minutes, rows, tuple(sorted(requests.items())), report_date,
                         tuple(sorted(sections.items())), statuses[const.UNKNOWN], statuses[const.REFUSED])


def _csv_text(value):
    """Keep dynamic labels inert when the CSV is opened in a spreadsheet."""
    return ("'" + value if value.lstrip().startswith(("=", "+", "-", "@"))
            or value.startswith(("\r", "\t", "\n")) else value)


def _csv(report):
    output = StringIO(newline="")
    writer = csv.writer(output, delimiter=";")
    writer.writerow(("record", "block", "card_id", "title", "section", "status",
                     "planned_minutes", "actual_minutes", "request_type", "requests", "unknown", "refused"))
    for number, row in enumerate(report.outcomes, start=1):
        writer.writerow(("block", number, _csv_text(row.card_id), _csv_text(row.title),
                         _csv_text(row.section), row.status, row.planned_minutes,
                         row.actual_minutes, "", "", "", ""))
    writer.writerow(("total", "", "", "", "", "", report.planned_minutes,
                     report.actual_minutes, "", sum(count for _, count in report.requests_by_type),
                     report.unknown, report.refused))
    for kind, count in report.requests_by_type:
        writer.writerow(("request_type", "", "", "", "", "", "", "", _csv_text(kind), count, "", ""))
    return output.getvalue().encode("utf-8")


def _figure(title, xlabel, labels, first, second=None, *, report_date):
    # Import lazily so totals and CSV data can be tested without setting up a GUI.
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from matplotlib.ticker import MaxNLocator
    from textwrap import fill

    fig = Figure(figsize=(9, max(2.6, 1.65 + 0.63 * len(labels))), layout="constrained")
    fig.set_facecolor("#f6f7fb")
    ax = fig.subplots()
    ax.set_facecolor("#f6f7fb")
    ax.set_title(title, loc="left", fontsize=15, color="#151f39", fontweight="bold", pad=15)
    ax.set_title(report_date.isoformat(), loc="right", fontsize=10, color="#3e4b66", pad=15)
    if labels:
        positions = list(range(len(labels)))
        if second is None:
            bars = ax.barh(positions, first, color="#315da7", height=0.56)
            ax.bar_label(bars, padding=4)
        else:
            plan = ax.barh([i - .18 for i in positions], first, color="#69748c",
                           height=.32, label="План для блока")
            actual = ax.barh([i + .18 for i in positions], second, color="#315da7",
                             height=.32, label="Факт")
            ax.bar_label(plan, padding=4)
            ax.bar_label(actual, padding=4)
            ax.legend(loc="best", frameon=False)
        ax.set_yticks(positions, [fill(label, 30) for label in labels])
        ax.invert_yaxis()
        ax.set_xlim(0, max(1, max(first), max(second or (0,))) * 1.20)
        ax.xaxis.set_major_locator(MaxNLocator(integer=True))
        ax.set_xlabel(xlabel)
        ax.grid(axis="x", alpha=.20)
        ax.set_axisbelow(True)
        for spine in ax.spines.values():
            spine.set_visible(False)
    else:
        ax.text(.5, .5, "Нет данных для этого графика", ha="center",
                va="center", color="#3e4b66", transform=ax.transAxes)
        ax.set_axis_off()
    output = BytesIO()
    FigureCanvasAgg(fig).print_png(output, metadata={"Title": title, "Creation Time": report_date.isoformat()})
    return output.getvalue()


def render_analytics(report):
    """Return UTF-8 semicolon CSV and three PNG files, entirely in memory."""
    rows = report.outcomes
    sections = report.cards_by_section
    requests = report.requests_by_type
    return {
        "report.csv": _csv(report),
        "minutes-by-block.png": _figure(
            "Минуты по блокам", "Минуты",
            [f"{i}. {row.title}" for i, row in enumerate(rows, start=1)],
            [row.planned_minutes for row in rows], [row.actual_minutes for row in rows],
            report_date=report.report_date,
        ),
        "cards-by-section.png": _figure(
            "Карточки базы по разделам", "Карточки",
            [name for name, _ in sections], [count for _, count in sections],
            report_date=report.report_date,
        ),
        "requests-by-type.png": _figure(
            "Запросы по типам мероприятий", "Запросы",
            [name for name, _ in requests], [count for _, count in requests],
            report_date=report.report_date,
        ),
    }


def write_analytics(report, output_dir):
    exports = render_analytics(report)
    directory = Path(output_dir)
    directory.mkdir(parents=True, exist_ok=True)
    for name, data in exports.items():
        (directory / name).write_bytes(data)
    return {name: directory / name for name in exports}
