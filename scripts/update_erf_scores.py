#!/usr/bin/env python3
"""Parse Erf submission tracebacks and rebuild score ledgers.

The platform's "best time" column changes over time, so scores computed from
different tracebacks are not directly comparable. Some feedback files can also
contain repeated result tables for the same code; those are split into run 1,
run 2, and so on.
"""

from __future__ import annotations

import csv
import math
import re
import statistics
from dataclasses import dataclass
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TRACEBACK_DIR = ROOT / "traceback"
RESULTS_DIR = ROOT / "results"


@dataclass(frozen=True)
class CaseRow:
    case_id: int
    status: str
    error_pct: float
    time_us: float | None
    reported_best_us: float


@dataclass(frozen=True)
class Submission:
    submit_no: int
    run_no: int
    timestamp: str
    name: str
    cases: tuple[CaseRow, ...]

    @property
    def label(self) -> str:
        return str(self.submit_no) if self.run_no == 1 else f"{self.submit_no}.{self.run_no}"


def parse_time_us(text: str) -> float:
    normalized = text.strip().lower()
    for marker in ("\u03bc", "\u00b5", "\u6e2d", "\u788c"):
        normalized = normalized.replace(marker, "u")
    match = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*(us|ms)", normalized)
    if not match:
        raise ValueError(f"Cannot parse time value: {text!r}")
    value = float(match.group(1))
    return value * 1000.0 if match.group(2) == "ms" else value


def parse_optional_time_us(text: str) -> float | None:
    if text.strip() == "-":
        return None
    return parse_time_us(text)


def parse_submit_no(name: str) -> int | None:
    match = re.match(r"(\d+)(?:st|nd|rd|th)\b", name, re.IGNORECASE)
    if match:
        return int(match.group(1))
    match = re.search(r"pass-(\d+)", name, re.IGNORECASE)
    if match:
        return int(match.group(1))
    return None


def parse_run_start(name: str) -> int:
    if not re.match(r"\d+(?:st|nd|rd|th)\b", name, re.IGNORECASE):
        return 1
    rerun_match = re.search(r"rerun-(\d+)", name, re.IGNORECASE)
    if rerun_match:
        return int(rerun_match.group(1)) + 1
    match = re.search(r"pass-(\d+)", name, re.IGNORECASE)
    return int(match.group(1)) if match else 1


def parse_timestamp(name: str) -> str:
    match = re.match(r"(\d{14})", name)
    return match.group(1) if match else ""


def parse_traceback(path: Path) -> list[Submission]:
    submit_no = parse_submit_no(path.name)
    lowered_name = path.name.lower()
    if submit_no is None or ("pass" not in lowered_name and "rerun" not in lowered_name):
        return []
    run_start = parse_run_start(path.name)

    text = path.read_text(encoding="utf-8", errors="replace")
    blocks: list[list[CaseRow]] = []
    rows: list[CaseRow] = []

    for line in text.splitlines():
        parts = line.split("\t")
        if len(parts) < 5 or not parts[0].strip().isdigit():
            continue
        case_id = int(parts[0].strip())
        if case_id == 1 and rows:
            blocks.append(rows)
            rows = []
        rows.append(
            CaseRow(
                case_id=case_id,
                status=parts[1].strip(),
                error_pct=float(parts[2].strip().rstrip("%")),
                time_us=parse_optional_time_us(parts[3]),
                reported_best_us=parse_time_us(parts[4]),
            )
        )

    if rows:
        blocks.append(rows)

    submissions: list[Submission] = []
    for run_no, block in enumerate(blocks, start=run_start):
        submissions.append(
            Submission(
                submit_no=submit_no,
                run_no=run_no,
                timestamp=parse_timestamp(path.name),
                name=path.name,
                cases=tuple(sorted(block, key=lambda row: row.case_id)),
            )
        )
    return submissions


def score_case(time_us: float, best_us: float) -> float:
    return 100.0 / (1.0 + math.log(time_us / best_us, 1.5))


def score_submission(cases: tuple[CaseRow, ...], best_by_case: dict[int, float]) -> float:
    return sum(score_case(row.time_us, best_by_case[row.case_id]) for row in cases if row.time_us is not None)


def valid_for_score(cases: tuple[CaseRow, ...]) -> bool:
    return all(row.status == "Pass" and row.time_us is not None for row in cases)


def fmt_maybe_num(value: float | None, digits: int = 3) -> str:
    if value is None:
        return ""
    return fmt_num(value, digits)


def fmt_score(cases: tuple[CaseRow, ...], best_by_case: dict[int, float]) -> str:
    if not valid_for_score(cases):
        return "NA"
    return fmt_num(score_submission(cases, best_by_case))


def fmt_num(value: float, digits: int = 3) -> str:
    text = f"{value:.{digits}f}"
    return text.rstrip("0").rstrip(".")


def load_submissions() -> list[Submission]:
    submissions: list[Submission] = []
    for path in sorted(TRACEBACK_DIR.iterdir()):
        if path.is_file():
            submissions.extend(parse_traceback(path))
    return sorted(submissions, key=lambda item: (item.submit_no, item.run_no))


def write_case_csv(submissions: list[Submission]) -> None:
    path = RESULTS_DIR / "erf_submission_cases.csv"
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "submit_id",
                "submit_no",
                "run_no",
                "timestamp",
                "traceback",
                "case_id",
                "status",
                "error_pct",
                "time_us",
                "reported_best_us",
            ]
        )
        for submission in submissions:
            for row in submission.cases:
                writer.writerow(
                    [
                        submission.label,
                        submission.submit_no,
                        submission.run_no,
                        submission.timestamp,
                        submission.name,
                        row.case_id,
                        row.status,
                        fmt_num(row.error_pct),
                        fmt_maybe_num(row.time_us),
                        fmt_num(row.reported_best_us),
                    ]
                )


def write_score_csv(
    submissions: list[Submission],
    latest_best: dict[int, float],
    min_reported_best: dict[int, float],
    our_min_time: dict[int, float],
) -> None:
    path = RESULTS_DIR / "erf_submission_scores.csv"
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "submit_id",
                "submit_no",
                "run_no",
                "timestamp",
                "traceback",
                "score_reported_best",
                "score_latest_reported_best",
                "score_min_reported_best",
                "score_our_min_time",
                "total_time_us",
            ]
        )
        for submission in submissions:
            reported_best = {row.case_id: row.reported_best_us for row in submission.cases}
            total_time = None
            if valid_for_score(submission.cases):
                total_time = sum(row.time_us for row in submission.cases if row.time_us is not None)
            writer.writerow(
                [
                    submission.label,
                    submission.submit_no,
                    submission.run_no,
                    submission.timestamp,
                    submission.name,
                    fmt_score(submission.cases, reported_best),
                    fmt_score(submission.cases, latest_best),
                    fmt_score(submission.cases, min_reported_best),
                    fmt_score(submission.cases, our_min_time),
                    fmt_maybe_num(total_time),
                ]
            )


def write_markdown(
    submissions: list[Submission],
    latest_best: dict[int, float],
    min_reported_best: dict[int, float],
    our_min_time: dict[int, float],
) -> None:
    path = RESULTS_DIR / "erf_submission_scores.md"
    latest = next((submission for submission in reversed(submissions) if valid_for_score(submission.cases)), submissions[-1])
    case_ids = sorted(latest_best)
    case_headers = " | ".join(f"C{case_id}" for case_id in case_ids)

    lines = [
        "# Erf Submission Score Ledger",
        "",
        "This file is generated by `python scripts/update_erf_scores.py`.",
        "",
        "Scoring columns:",
        "",
        "- `reported`: score using the best-time vector inside that traceback.",
        "- `latest_best`: score recomputed with the newest pass traceback's best-time vector.",
        "- `min_reported_best`: score recomputed with the per-case minimum reported best time seen so far.",
        "- `our_min_time`: internal score recomputed with the per-case minimum of our submitted runtimes.",
        "",
        f"Newest pass traceback: `{latest.name}`, run `{latest.run_no}`.",
        "",
        "## Scores",
        "",
        "| Submit | Traceback | Run | Reported | Latest Best | Min Reported Best | Our Min Time | Total Time (us) |",
        "|---:|---|---:|---:|---:|---:|---:|---:|",
    ]

    for submission in submissions:
        reported_best = {row.case_id: row.reported_best_us for row in submission.cases}
        total_time = None
        if valid_for_score(submission.cases):
            total_time = sum(row.time_us for row in submission.cases if row.time_us is not None)
        lines.append(
            "| "
            + " | ".join(
                [
                    submission.label,
                    f"`{submission.name}`",
                    str(submission.run_no),
                    fmt_score(submission.cases, reported_best),
                    fmt_score(submission.cases, latest_best),
                    fmt_score(submission.cases, min_reported_best),
                    fmt_score(submission.cases, our_min_time),
                    fmt_maybe_num(total_time),
                ]
            )
            + " |"
        )

    lines.extend(
        [
            "",
            "## Runtime Matrix (us)",
            "",
            f"| Submit | {case_headers} |",
            "|" + "---:|" * (len(case_ids) + 1),
        ]
    )
    for submission in submissions:
        by_case = {row.case_id: row.time_us for row in submission.cases}
        row_values = " | ".join(fmt_maybe_num(by_case[case_id]) for case_id in case_ids)
        lines.append(f"| {submission.label} | {row_values} |")

    lines.extend(
        [
            "",
            "## Reference Vectors (us)",
            "",
            f"| Reference | {case_headers} |",
            "|" + "---:|" * (len(case_ids) + 1),
            "| latest_reported_best | "
            + " | ".join(fmt_num(latest_best[case_id]) for case_id in case_ids)
            + " |",
            "| min_reported_best | "
            + " | ".join(fmt_num(min_reported_best[case_id]) for case_id in case_ids)
            + " |",
            "| our_min_time | "
            + " | ".join(fmt_num(our_min_time[case_id]) for case_id in case_ids)
            + " |",
            "",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")


def write_strategy_summary(submissions: list[Submission], latest_best: dict[int, float]) -> None:
    grouped: dict[int, list[Submission]] = {}
    for submission in submissions:
        grouped.setdefault(submission.submit_no, []).append(submission)

    csv_path = RESULTS_DIR / "erf_strategy_summary.csv"
    md_path = RESULTS_DIR / "erf_strategy_summary.md"
    csv_rows: list[list[str]] = []
    md_lines = [
        "# Erf Strategy Summary",
        "",
        "This file is generated by `python scripts/update_erf_scores.py`.",
        "",
        "Scores use the newest valid run's reported-best vector, matching `score_latest_reported_best`.",
        "",
        "| Submit | Valid Runs | Invalid Runs | Mean | Median | Min | Max | StdDev | Median Total Time (us) |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]

    for submit_no in sorted(grouped):
        valid_scores: list[float] = []
        valid_total_times: list[float] = []
        invalid_runs = 0
        for submission in grouped[submit_no]:
            if not valid_for_score(submission.cases):
                invalid_runs += 1
                continue
            valid_scores.append(score_submission(submission.cases, latest_best))
            valid_total_times.append(sum(row.time_us for row in submission.cases if row.time_us is not None))

        if valid_scores:
            mean_score = statistics.mean(valid_scores)
            median_score = statistics.median(valid_scores)
            min_score = min(valid_scores)
            max_score = max(valid_scores)
            std_score = statistics.pstdev(valid_scores) if len(valid_scores) > 1 else 0.0
            median_total = statistics.median(valid_total_times)
            csv_row = [
                str(submit_no),
                str(len(valid_scores)),
                str(invalid_runs),
                fmt_num(mean_score),
                fmt_num(median_score),
                fmt_num(min_score),
                fmt_num(max_score),
                fmt_num(std_score),
                fmt_num(median_total),
            ]
        else:
            csv_row = [str(submit_no), "0", str(invalid_runs), "NA", "NA", "NA", "NA", "NA", "NA"]

        csv_rows.append(csv_row)
        md_lines.append("| " + " | ".join(csv_row) + " |")

    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "submit_no",
                "valid_runs",
                "invalid_runs",
                "score_latest_mean",
                "score_latest_median",
                "score_latest_min",
                "score_latest_max",
                "score_latest_stddev",
                "median_total_time_us",
            ]
        )
        writer.writerows(csv_rows)

    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")


def main() -> int:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    submissions = load_submissions()
    if not submissions:
        raise SystemExit("No pass tracebacks found.")

    latest_valid = next((submission for submission in reversed(submissions) if valid_for_score(submission.cases)), None)
    if latest_valid is None:
        raise SystemExit("No valid pass runs found.")
    latest_best = {row.case_id: row.reported_best_us for row in latest_valid.cases}
    all_case_ids = sorted(latest_best)
    min_reported_best = {
        case_id: min(row.reported_best_us for sub in submissions for row in sub.cases if row.case_id == case_id)
        for case_id in all_case_ids
    }
    our_min_time = {
        case_id: min(
            row.time_us
            for sub in submissions
            for row in sub.cases
            if row.case_id == case_id and row.time_us is not None
        )
        for case_id in all_case_ids
    }

    write_case_csv(submissions)
    write_score_csv(submissions, latest_best, min_reported_best, our_min_time)
    write_markdown(submissions, latest_best, min_reported_best, our_min_time)
    write_strategy_summary(submissions, latest_best)
    print(f"Parsed {len(submissions)} result runs into {RESULTS_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
