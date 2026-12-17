"""Evaluation script to benchmark Kaatlo pipeline outputs against expected clip ranges."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def _iou(a_start: float, a_end: float, b_start: float, b_end: float) -> float:
    inter = max(0.0, min(a_end, b_end) - max(a_start, b_start))
    union = max(a_end, b_end) - min(a_start, b_start)
    return round(inter / union, 3) if union > 0 else 0.0


def evaluate_run(expectations_path: Path, output_root: Path) -> int:
    expectations = json.loads(expectations_path.read_text(encoding="utf-8"))
    samples = expectations.get("samples", [])

    total_checked = 0
    passed_checks = 0

    for sample in samples:
        sid = sample["id"]
        report_path = output_root / sid / "report.json"
        transcript_path = output_root / sid / "transcript.json"
        if not report_path.exists() or not transcript_path.exists():
            print(f"[SKIP] {sid}: missing report.json or transcript.json in {output_root / sid}")
            continue

        total_checked += 1
        report = json.loads(report_path.read_text(encoding="utf-8"))
        transcript = json.loads(transcript_path.read_text(encoding="utf-8"))
        sentences = transcript.get("sentences", [])
        sentence_starts = {round(s["start"], 2) for s in sentences}
        sentence_ends = {round(s["end"], 2) for s in sentences}

        lang_ok = report["transcript_language"] == sample["expected_language"]
        clips = report.get("clips", [])
        exported = report.get("exported_clips", [])

        # Check sentence-boundary alignment on every clip (AI-ranked or exported)
        all_boundary_ok = True
        for clip in clips:
            if round(clip["start"], 2) not in sentence_starts or round(clip["end"], 2) not in sentence_ends:
                all_boundary_ok = False

        # Compute best IoU against expected ranges if AI analysis ran
        iou_summary = "N/A (AI analysis not configured)"
        iou_ok = True
        if report.get("analysis_status") == "completed" and clips:
            scores = []
            for exp in sample.get("expected_good_ranges", []):
                best = max(
                    _iou(c["start"], c["end"], exp["start"], exp["end"]) for c in clips
                )
                scores.append(best)
                if best < exp.get("min_iou", 0.4):
                    iou_ok = False
            iou_summary = f"best_ious={scores}"

        export_ok = all(
            e["verified_media"]["width"] == 1080
            and e["verified_media"]["height"] == 1920
            and e["verified_media"]["has_audio"] is True
            for e in exported
        )

        ok = lang_ok and all_boundary_ok and iou_ok and (export_ok if exported else True)
        if ok:
            passed_checks += 1

        status = "PASS" if ok else "WARN"
        print(
            f"[{status}] {sid} | lang={report['transcript_language']} (expected {sample['expected_language']}) "
            f"| sentences={len(sentences)} | analysis={report['analysis_status']} "
            f"| boundaries_ok={all_boundary_ok} | {iou_summary} | exported={len(exported)}"
        )

    print(f"\nEvaluated {total_checked} sample(s); passed baseline checks: {passed_checks}/{total_checked}")
    return 0 if passed_checks == total_checked and total_checked > 0 else 1


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate Kaatlo Phase 0 pipeline runs.")
    parser.add_argument(
        "--expectations",
        type=Path,
        default=Path("eval/sample_expectations.json"),
    )
    parser.add_argument(
        "--output-root",
        type=Path,
        default=Path("pipeline_output"),
    )
    args = parser.parse_args()
    raise SystemExit(evaluate_run(args.expectations, args.output_root))


if __name__ == "__main__":
    main()
