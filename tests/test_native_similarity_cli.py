"""CLI dispatch and exit contracts for development-only native distances."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from pitch_analysis.cli import main


class NativeSimilarityCliTests(unittest.TestCase):
    output_dir = "analysis_results/development-distances"
    bank_path = "analysis_results/development-bank/native_reference_manifest.json"

    def setUp(self):
        for target in ("pitch_analysis.cli.extract_pose", "pitch_analysis.cli.prepare_segment"):
            guard = patch(target, side_effect=AssertionError("legacy inference invoked"))
            guard.start()
            self.addCleanup(guard.stop)

    def invoke(self, arguments, *, exit_code=0):
        with patch("sys.argv", ["pitch-analysis", *arguments]), redirect_stdout(StringIO()) as output:
            if exit_code:
                with self.assertRaises(SystemExit) as raised:
                    main()
                self.assertEqual(raised.exception.code, exit_code)
            else:
                main()
        return json.loads(output.getvalue())

    def compare_arguments(self):
        return ["compare-automatic-query", "analysis_results/saved-query",
                "--reference-bank", self.bank_path, "--output", self.output_dir]

    def run_arguments(self, *, with_bank):
        arguments = ["run-automatic-query", "投球.mp4", "--output", self.output_dir]
        if with_bank:
            arguments.extend(["--development-reference-bank", self.bank_path])
        return arguments

    def test_build_bank_dispatches_saved_config_and_reports_development_counts(self):
        result = {"bank_version": "development-v1", "source_count": 5,
                  "ready_count": 4, "excluded_count": 1}
        with patch("pitch_analysis.analysis.native_reference.write_development_reference_bank",
                   return_value=result) as build, \
                patch("pitch_analysis.query.workflow.run_automatic_query") as run:
            actual = self.invoke(["build-native-development-bank", "config/accepted.json",
                                  "--output", "analysis_results/development-bank"])
        build.assert_called_once_with(Path.cwd(), "config/accepted.json", "analysis_results/development-bank")
        run.assert_not_called()
        self.assertEqual(actual, {"status": "development_bank_prepared", **result,
                                  "output_dir": "analysis_results/development-bank",
                                  "formal_release": False, "new_inference_calls": 0})

    def test_build_bank_source_and_write_errors_emit_failure_and_exit_one(self):
        for error in (ValueError("review rejected"), OSError("cannot write"),
                      RuntimeError("source changed"), KeyError("bank_version"), TypeError("bad config")):
            with self.subTest(error=type(error).__name__), \
                    patch("pitch_analysis.analysis.native_reference.write_development_reference_bank",
                          side_effect=error):
                result = self.invoke(["build-native-development-bank", "config/accepted.json",
                                      "--output", self.output_dir], exit_code=1)
                self.assertEqual(result, {"status": "failed", "error": str(error)})

    def test_compare_saved_query_dispatches_without_running_automatic_inference(self):
        result = {"status": "initial_distances_prepared", "new_inference_calls": 0,
                  "product_ranking_available": False, "reason_codes": []}
        with patch("pitch_analysis.query.comparison.write_query_distances", return_value=result) as compare, \
                patch("pitch_analysis.query.workflow.run_automatic_query") as run, \
                patch("pitch_analysis.query.comparison.run_query_with_distances") as combined:
            actual = self.invoke(self.compare_arguments())
        compare.assert_called_once_with(Path.cwd(), "analysis_results/saved-query", self.bank_path, self.output_dir)
        run.assert_not_called()
        combined.assert_not_called()
        self.assertEqual(actual, result)

    def test_compare_requires_initial_distances_status_for_zero_exit(self):
        for status in ("insufficient_evidence", "failed", "compared", "motion_prepared"):
            result = {"status": status, "reason_codes": ["saved_diagnostic"]}
            with self.subTest(status=status), \
                    patch("pitch_analysis.query.comparison.write_query_distances", return_value=result):
                self.assertEqual(self.invoke(self.compare_arguments(), exit_code=1), result)

    def test_compare_source_and_write_exceptions_emit_failure_and_exit_one(self):
        for error in (ValueError("wrong bank"), OSError("missing query"), RuntimeError("source changed"),
                      KeyError("motion_ref"), TypeError("invalid envelope")):
            with self.subTest(error=type(error).__name__), \
                    patch("pitch_analysis.query.comparison.write_query_distances", side_effect=error):
                self.assertEqual(self.invoke(self.compare_arguments(), exit_code=1),
                                 {"status": "failed", "error": str(error)})

    def test_run_with_bank_dispatches_combined_workflow_once(self):
        result = {"status": "initial_distances_prepared", "comparison": None,
                  "product_ranking_available": False, "reason_codes": []}
        with patch("pitch_analysis.query.comparison.run_query_with_distances", return_value=result) as combined, \
                patch("pitch_analysis.query.workflow.run_automatic_query") as run, \
                patch("pitch_analysis.query.comparison.write_query_distances") as compare:
            actual = self.invoke(self.run_arguments(with_bank=True))
        combined.assert_called_once_with(Path.cwd(), "投球.mp4", self.bank_path, self.output_dir)
        run.assert_not_called()
        compare.assert_not_called()
        self.assertEqual(actual, result)

    def test_run_with_bank_propagates_non_success_results_with_exit_one(self):
        for status in ("motion_prepared", "insufficient_evidence", "unsupported_input", "failed", "compared"):
            result = {"status": status, "reason_codes": ["saved_stage_reason"], "error": None}
            with self.subTest(status=status), \
                    patch("pitch_analysis.query.comparison.run_query_with_distances", return_value=result):
                self.assertEqual(self.invoke(self.run_arguments(with_bank=True), exit_code=1), result)

    def test_run_with_bank_preflight_exceptions_emit_failure_and_exit_one(self):
        for error in (ValueError("output exists"), OSError("bank missing"), RuntimeError("runtime failed")):
            with self.subTest(error=type(error).__name__), \
                    patch("pitch_analysis.query.comparison.run_query_with_distances", side_effect=error):
                self.assertEqual(self.invoke(self.run_arguments(with_bank=True), exit_code=1),
                                 {"status": "failed", "error": str(error)})

    def test_run_without_bank_preserves_existing_motion_workflow(self):
        result = {"status": "motion_prepared", "comparison": None, "reason_codes": []}
        with patch("pitch_analysis.query.workflow.run_automatic_query", return_value=result) as run, \
                patch("pitch_analysis.query.comparison.run_query_with_distances") as combined, \
                patch("pitch_analysis.query.comparison.write_query_distances") as compare:
            actual = self.invoke(self.run_arguments(with_bank=False))
        run.assert_called_once_with(Path.cwd(), "投球.mp4", self.output_dir)
        combined.assert_not_called()
        compare.assert_not_called()
        self.assertEqual(actual, result)

    def test_run_without_bank_preserves_failure_status_and_exit_contract(self):
        for status in ("insufficient_evidence", "unsupported_input", "failed", "initial_distances_prepared"):
            result = {"status": status, "reason_codes": ["existing_workflow_reason"]}
            with self.subTest(status=status), \
                    patch("pitch_analysis.query.workflow.run_automatic_query", return_value=result), \
                    patch("pitch_analysis.query.comparison.run_query_with_distances") as combined:
                self.assertEqual(self.invoke(self.run_arguments(with_bank=False), exit_code=1), result)
                combined.assert_not_called()

    def test_run_without_bank_preserves_exception_failure_output(self):
        with patch("pitch_analysis.query.workflow.run_automatic_query", side_effect=ValueError("output exists")):
            self.assertEqual(self.invoke(self.run_arguments(with_bank=False), exit_code=1),
                             {"status": "failed", "error": "output exists"})

    def test_new_commands_reject_missing_required_paths_before_dispatch(self):
        arguments = (["build-native-development-bank", "config.json"],
                     ["compare-automatic-query", "saved-query", "--output", self.output_dir],
                     ["compare-automatic-query", "saved-query", "--reference-bank", self.bank_path])
        for args in arguments:
            with self.subTest(args=args), patch("sys.argv", ["pitch-analysis", *args]), \
                    patch("pitch_analysis.analysis.native_reference.write_development_reference_bank") as build, \
                    patch("pitch_analysis.query.comparison.write_query_distances") as compare, \
                    redirect_stderr(StringIO()), self.assertRaises(SystemExit) as raised:
                main()
            self.assertEqual(raised.exception.code, 2)
            build.assert_not_called()
            compare.assert_not_called()

    def test_optional_bank_does_not_admit_manual_query_metadata(self):
        arguments = self.run_arguments(with_bank=True) + ["manual_metadata.json"]
        with patch("sys.argv", ["pitch-analysis", *arguments]), \
                patch("pitch_analysis.query.comparison.run_query_with_distances") as combined, \
                redirect_stderr(StringIO()), self.assertRaises(SystemExit) as raised:
            main()
        self.assertEqual(raised.exception.code, 2)
        combined.assert_not_called()


if __name__ == "__main__":
    unittest.main()
