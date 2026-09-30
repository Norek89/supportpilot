"""Render JUnit XML files as a German Markdown test report.

Used by CI (GitHub job summary) and to create the versioned reports in ``docs/Testberichte``.
Every test is listed (passed and failed), including failure messages.

Usage:
    python scripts/test_report.py --title "Backend" reports/backend.xml [more.xml ...]
"""

import argparse
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

STATUS_LABEL = {
    "passed": "✅ bestanden",
    "failed": "❌ fehlgeschlagen",
    "error": "💥 Fehler",
    "skipped": "⏭️ übersprungen",
}


@dataclass(frozen=True, slots=True)
class Case:
    suite: str
    name: str
    status: str
    seconds: float
    message: str


def _cases(path: Path) -> list[Case]:
    root = ET.parse(path).getroot()  # noqa: S314 - trusted input (own test runner output)
    cases: list[Case] = []
    for testcase in root.iter("testcase"):
        classname = testcase.get("classname", "")
        suite = classname.rsplit(".", 1)[-1] if "." in classname else classname
        status, message = "passed", ""
        for tag in ("failure", "error", "skipped"):
            node = testcase.find(tag)
            if node is not None:
                status = "failed" if tag == "failure" else tag
                message = (node.get("message") or node.text or "").strip()
                break
        cases.append(
            Case(
                suite=suite or path.stem,
                name=testcase.get("name", "?"),
                status=status,
                seconds=float(testcase.get("time", "0") or 0),
                message=message,
            )
        )
    return cases


def _escape(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def render(title: str, cases: list[Case]) -> str:
    counts = {key: sum(c.status == key for c in cases) for key in STATUS_LABEL}
    total_seconds = sum(c.seconds for c in cases)
    overall = "✅ Alle Tests bestanden" if counts["failed"] + counts["error"] == 0 else "❌ Fehler"

    lines = [
        f"## Testergebnisse: {title}",
        "",
        f"**{overall}**",
        "",
        "| Gesamt | Bestanden | Fehlgeschlagen | Fehler | Übersprungen | Dauer |",
        "|---:|---:|---:|---:|---:|---:|",
        f"| {len(cases)} | {counts['passed']} | {counts['failed']} | {counts['error']} "
        f"| {counts['skipped']} | {total_seconds:.1f} s |",
        "",
    ]

    problems = [c for c in cases if c.status in ("failed", "error")]
    if problems:
        lines += ["### Fehlgeschlagene Tests", ""]
        for case in problems:
            lines += [
                f"<details><summary>❌ {case.suite} › {case.name}</summary>",
                "",
                "```",
                case.message[:4000] or "(keine Meldung)",
                "```",
                "</details>",
                "",
            ]

    lines += ["### Alle Tests", "", "| Bereich | Test | Ergebnis | Dauer |", "|---|---|---|---:|"]
    for case in sorted(cases, key=lambda c: (c.suite, c.name)):
        lines.append(
            f"| {_escape(case.suite)} | {_escape(case.name)} | {STATUS_LABEL[case.status]} "
            f"| {case.seconds:.2f} s |"
        )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--title", required=True)
    parser.add_argument("files", nargs="+", type=Path)
    args = parser.parse_args(argv)

    cases: list[Case] = []
    for file in args.files:
        if file.exists():
            cases += _cases(file)
        else:
            print(f"Hinweis: {file} nicht gefunden", file=sys.stderr)
    # Emojis and umlauts must survive on Windows consoles as well.
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")  # type: ignore[union-attr]
    sys.stdout.write(render(args.title, cases))
    return 0


if __name__ == "__main__":
    sys.exit(main())
