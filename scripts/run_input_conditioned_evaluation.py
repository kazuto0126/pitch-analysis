"""Check, freeze and run new-scope evaluation with the normal local upload API."""
import argparse
import json
from pathlib import Path

from pitch_analysis.input_conditioned_evaluation import validate_manifest, freeze_manifest, run_evaluation


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("check","freeze","run"))
    parser.add_argument("input",type=Path)
    parser.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output",type=Path)
    parser.add_argument("--reference-qualification")
    parser.add_argument("--reference-qualification-sha256")
    args = parser.parse_args()
    if args.action != "check" and args.output is None:
        parser.error("freeze and run require --output")
    if args.action == "freeze" and not (args.reference_qualification and args.reference_qualification_sha256):
        parser.error("freeze requires reference qualification path and SHA256")
    try:
        if args.action == "check":
            result = validate_manifest(args.root,args.input)
        elif args.action == "freeze":
            result = freeze_manifest(args.root,args.input,args.output,qualification_ref={
                "path":args.reference_qualification,"sha256":args.reference_qualification_sha256})
        else:
            result = run_evaluation(args.root,args.input,args.output)
    except (OSError,ValueError,KeyError,TypeError) as exc:
        parser.exit(2,f"Input-conditioned evaluation refused: {exc}\n")
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 2 if result.get("status") == "not_ready" else 0


if __name__ == "__main__":
    raise SystemExit(main())
