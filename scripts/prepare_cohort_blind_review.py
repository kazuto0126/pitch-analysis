"""Prepare all fixed cohort stimuli, or check a stored comparison; no model calls."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from pitch_analysis.cohort_blind_review import prepare_review, check_membership
from pitch_analysis.native_pose_io import write_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".")
    commands = parser.add_subparsers(dest="command", required=True)
    prep = commands.add_parser("prepare")
    prep.add_argument("manifest")
    prep.add_argument("--output", required=True)
    check = commands.add_parser("check")
    check.add_argument("plan")
    check.add_argument("--case-id", required=True)
    check.add_argument("--comparison", required=True)
    check.add_argument("--output", required=True)
    args = parser.parse_args()
    root = Path(args.root).resolve(strict=True)
    if args.command == "prepare":
        plan = prepare_review(root, args.manifest, args.output)
        print(json.dumps({"schema_version": plan["schema_version"], "queries": len(plan["queries"]),
                          "cohorts": len(plan["cohorts"]), "questions": len(plan["questions"]),
                          "ready_reference_clips": sum(len(c["members"]) for c in plan["cohorts"]),
                          "new_inference_calls": 0}))
    else:
        report = check_membership(root, args.plan, args.case_id, args.comparison)
        output = Path(args.output)
        output = (output if output.is_absolute() else root / output).resolve()
        plan = Path(args.plan)
        plan = (plan if plan.is_absolute() else root / plan).resolve(strict=True)
        if (not output.is_relative_to(root / "analysis_results")
                or output.is_relative_to(plan.parent / "reviewer")):
            raise ValueError("Private checks must stay in analysis_results outside the reviewer root")
        output.parent.mkdir(parents=True, exist_ok=True)
        write_json(output, report)
        print(json.dumps({"status": report["status"], "case_id": args.case_id, "issues": report["issues"]}))
        if report["status"] != "matched":
            raise SystemExit(2)


if __name__ == "__main__":
    main()
