"""Internal one-case arm; the public evaluator launches it in a private Windows job."""
import argparse
from pathlib import Path

from pitch_analysis.input_conditioned_evaluation import run_evaluation


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("freeze",type=Path)
    parser.add_argument("--root",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--case-id",required=True)
    args = parser.parse_args()
    result = run_evaluation(args.root,args.freeze,args.output,_worker_case=args.case_id)
    print({"case_id":result["case_id"],"outcome":result["outcome"]},flush=True)


if __name__ == "__main__":
    main()
