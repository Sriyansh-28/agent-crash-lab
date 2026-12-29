"""Build docs/index.html and the numbers in README.md and drafts/ from results/.

python -m crashlab.report

No number is typed by hand: a missing result shows up as __.
"""

import json
import re
from html import escape
from pathlib import Path
from typing import Any

from crashlab.cases import BOTH_SIGNALS, SETUPS, SIGNALS, STEPS
from crashlab.wording import MODELS, load, wilson

ROOT = Path(__file__).parent.parent
TITLES = {
    "three_steps": "1. Three steps in a row",
    "parallel": "2. Two parallel branches that join",
    "crew_tools": "3. A Crew with three tasks, each using a tool",
    "two_tools": "4. One Strands turn that calls two tools at once",
    "approval": "5. Paused for human approval",
    "killed_twice": "6. Killed twice: in the first run, then in the resume",
    "storage": "7. CrewAI: JSON storage against SQLite storage",
}
# Worst first. Each verdict has a symbol, so colour is never the only signal.
VERDICTS = {
    "lost": ("0", "never happened"),
    "resume_failed": ("!", "never happened, and the resume failed"),
    "repeated": ("×", "happened more than once"),
    "documented": ("i", "happened again, and the docs say it may"),
    "once": ("✓", "every step happened exactly once"),
}


def load_cases(scenario: str, safe: bool = False) -> list[dict[str, Any]]:
    path = ROOT / "results" / f"{scenario}{'_safe' if safe else ''}.json"
    return json.loads(path.read_text("utf-8"))["cases"] if path.exists() else []


def worst(case: dict[str, Any]) -> str:
    found = case["verdicts"].values()
    return next(verdict for verdict in VERDICTS if verdict in found)


def command(case: dict[str, Any]) -> str:
    parts = [case["scenario"], case["setup"], case["crash_at"], case["signal"]]
    flag = " --safe" if case["safe"] else ""
    return f"docker compose run --rm lab python -m crashlab {' '.join(parts)}{flag}"


def anchor(case: dict[str, Any]) -> str:
    parts = [case["scenario"], case["setup"], case["crash_at"], case["signal"]]
    return re.sub(r"[^a-zA-Z0-9]+", "-", "-".join(parts)) + ("-safe" if case["safe"] else "")


def tally(cases: list[dict[str, Any]]) -> str:
    """"12 of 27", or __ when there are no results yet."""
    bad = sum(worst(case) not in ("once", "documented") for case in cases)
    return f"{bad} of {len(cases)}" if cases else "__"


# ------------------------------------------------------------ wording test

WORDING_NAMES = {
    "current": "current message, no check tool",
    "current+check": "current message, with check tool",
    "new+check": "new message, with check tool",
}
WORDING_HEAD = ["Model", "What it got", "Refunded again", "95% range", "Only checked", "Used no tool"]


def wording_rows() -> list[list[str]]:
    """One row for each model and condition. Every trial is in exactly one count."""
    trials = load(ROOT / "results" / "wording.jsonl")
    rows = []
    for model in MODELS:
        for condition, name in WORDING_NAMES.items():
            calls = [t["calls"] for t in trials if (t["model"], t["condition"]) == (model, condition)]
            if not calls:
                rows.append([model, name, "__", "__", "__", "__"])
                continue
            again = sum("refund" in c for c in calls)
            low, high = wilson(again, len(calls))
            none = sum(not c for c in calls)
            rows.append([
                model, name, f"{again} of {len(calls)}", f"{low:.0%} to {high:.0%}",
                str(len(calls) - again - none), str(none),
            ])
    return rows


def wording_markdown() -> str:
    lines = [WORDING_HEAD, ["---"] * len(WORDING_HEAD), *wording_rows()]
    return "\n".join("| " + " | ".join(line) + " |" for line in lines)


def wording_html() -> str:
    head = "".join(f"<th>{name}</th>" for name in WORDING_HEAD)
    rows = "".join("<tr>" + "".join(f"<td>{v}</td>" for v in row) + "</tr>" for row in wording_rows())
    return f'<div class="scroll"><table class="plain"><tr>{head}</tr>{rows}</table></div>'


# ---------------------------------------------------------------- web page


def cell(case: dict[str, Any]) -> str:
    verdict = worst(case)
    symbol = VERDICTS[verdict][0]
    if verdict == "repeated":
        symbol = f"×{max(case['counts'].values())}"
    counts = ", ".join(f"{step} {n}" for step, n in case["counts"].items())
    label = f"{case['setup']}, killed at {case['crash_at']}: {verdict} ({counts})"
    return (
        f'<td><a class="{verdict}" href="#{anchor(case)}" title="{escape(label)}" '
        f'aria-label="{escape(label)}">{symbol}</a></td>'
    )


def table(cases: list[dict[str, Any]]) -> str:
    setups = list(dict.fromkeys(case["setup"] for case in cases))
    points = list(dict.fromkeys(case["crash_at"] for case in cases))
    by_key = {(case["crash_at"], case["setup"]): case for case in cases}
    head = "".join(f"<th>{setup.replace('-', ' ')}</th>" for setup in setups)
    rows = "".join(
        f"<tr><th>{point.replace(':', ' ')}</th>"
        + "".join(cell(by_key[point, setup]) for setup in setups) + "</tr>"
        for point in points
    )
    return f'<div class="scroll"><table><tr><th>killed at</th>{head}</tr>{rows}</table></div>'


def section(scenario: str) -> str:
    html = f'<h2 id="{scenario}">{TITLES[scenario]}</h2>'
    for safe in (False, True):
        cases = load_cases(scenario, safe)
        for signal in SIGNALS.get(scenario, BOTH_SIGNALS):
            chosen = [case for case in cases if case["signal"] == signal]
            if not chosen:
                continue
            name = f"{signal}{', with the safe action helper' if safe else ''}"
            opened = "" if safe or signal == "SIGTERM" else " open"
            html += (
                f"<details{opened}><summary>{name}: {tally(chosen)} runs went wrong</summary>"
                f"{table(chosen)}</details>"
            )
    return html


def commands() -> str:
    rows = ""
    for scenario in STEPS:
        for case in load_cases(scenario) + load_cases(scenario, safe=True):
            counts = " ".join(f"{step}={n}" for step, n in case["counts"].items())
            hung = ", hung until SIGKILL" if case["hung"] else ""
            rows += (
                f'<li id="{anchor(case)}"><b>{worst(case)}</b> {counts}{hung}'
                f"<code>{command(case)}</code></li>"
            )
    return f"<ol>{rows}</ol>"


def page() -> str:
    legend = "".join(
        f'<li><span class="{name}">{symbol}</span> <b>{name}</b>: {meaning}</li>'
        for name, (symbol, meaning) in VERDICTS.items()
    )
    template = (Path(__file__).parent / "page.html").read_text("utf-8")
    for key, value in {
        "LEGEND": legend,
        "SECTIONS": "".join(section(scenario) for scenario in STEPS),
        "WORDING": wording_html(),
        "COMMANDS": commands(),
    }.items():
        template = template.replace(f"{{{{{key}}}}}", value)
    return template


# ------------------------------------------------------------------ README


def readme_grid() -> str:
    """Runs that went wrong, for each setup and scenario, killed with SIGKILL."""
    setups = list(dict.fromkeys(setup for names in SETUPS.values() for setup in names))
    lines = [
        "| Scenario | " + " | ".join(setups) + " |",
        "|---|" + "---|" * len(setups),
    ]
    for scenario in STEPS:
        cases = [case for case in load_cases(scenario) if case["signal"] == "SIGKILL"]
        row = [
            tally([case for case in cases if case["setup"] == setup])
            if setup in SETUPS[scenario] else ""
            for setup in setups
        ]
        lines.append(f"| {TITLES[scenario]} | " + " | ".join(row) + " |")
    return "\n".join(lines)


def killed_step(case: dict[str, Any]) -> str:
    return case["crash_at"].split(":")[0]


def headline_cases() -> list[dict[str, Any]]:
    """One SIGKILL right after an action, over every setup and scenario.

    Steps that the docs say may run again are left out.
    """
    return [
        case
        for name in STEPS
        if name not in ("killed_twice", "storage")
        for case in load_cases(name)
        if case["signal"] == "SIGKILL"
        and case["crash_at"].endswith(":after")
        and case["verdicts"][killed_step(case)] != "documented"
    ]


def headline() -> str:
    cases = headline_cases()
    hits = sum(case["counts"][killed_step(case)] > 1 for case in cases)
    return (
        "**When a process was killed right after an action, the resumed run did that action "
        f"again in {f'{hits} of {len(cases)}' if cases else '__'} cases.**"
    )


def helper_table() -> str:
    lines = ["| Killed | Without the helper | With the helper |", "|---|---|---|"]
    total = 0
    for point in ("before", "after", "saved", "gap"):
        row = []
        for safe in (False, True):
            cases = [
                case
                for name in STEPS
                if name != "killed_twice"
                for case in load_cases(name, safe)
                if case["crash_at"].endswith(f":{point}")
            ]
            repeats = sum(max(case["counts"].values()) > 1 for case in cases)
            row.append(f"{repeats} of {len(cases)}" if cases else "" if point == "gap" else "__")
            if point == "after" and not safe:
                total = len(cases)
        lines.append(f"| {point} | {row[0]} | {row[1]} |")
    path = ROOT / "results" / "helper_time.json"
    added = json.loads(path.read_text("utf-8"))["added_ms"] if path.exists() else "__"
    return "\n".join(lines) + (
        f"\n\nWhy {total or '__'} here and {len(headline_cases()) or '__'} at the top: the top number counts "
        "`SIGKILL` only,\nand leaves out the storage comparison and the repeats that the docs describe. "
        "This table counts both\nsignals and includes those."
        f"\n\nIt adds {added} ms to an action (median)."
    )


def hang_table() -> str:
    cases = load_cases("sigterm_hang")
    setups = list(dict.fromkeys(case["setup"] for case in cases))
    lines = ["| Setup | Stuck until SIGKILL |", "|---|---|"]
    for setup in setups:
        mine = [case["hung"] for case in cases if case["setup"] == setup]
        lines.append(f"| {setup} | {sum(mine)} of {len(mine)} |")
    return "\n".join(lines) if cases else "__"


def pr_9844_table() -> str:
    """Counts at every kill point, without and with the change in crewAI PR 9844."""
    before, after = load_cases("pr_9844_before"), load_cases("pr_9844_after")
    lines = ["| Killed at | 1.15.55: a, b, c | With this change: a, b, c |", "|---|---|---|"]
    for old, new in zip(before, after, strict=True):
        counts = [", ".join(str(n) for n in case["counts"].values()) for case in (old, new)]
        lines.append(f"| {old['crash_at'].replace(':', ' ')} | {counts[0]} | {counts[1]} |")
    return "\n".join(lines) if before else "__"


BLOCKS = {
    "pr9844": pr_9844_table,
    "headline": headline,
    "grid": readme_grid,
    "helper": helper_table,
    "hang": hang_table,
    "wording": wording_markdown,
}


def fill_blocks(text: str) -> str:
    """Replace what is between <!-- name --> and <!-- /name --> markers."""
    for name, build in BLOCKS.items():
        block = f"<!-- {name} -->\n{build()}\n<!-- /{name} -->"
        text = re.sub(f"<!-- {name} -->.*?<!-- /{name} -->", lambda _: block, text, flags=re.S)
    return text


def main() -> None:
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / "index.html").write_text(page(), "utf-8", newline="\n")
    for path in [ROOT / "README.md", *(ROOT / "drafts").glob("*.md")]:
        path.write_text(fill_blocks(path.read_text("utf-8")), "utf-8", newline="\n")
    print(readme_grid())


if __name__ == "__main__":
    main()
