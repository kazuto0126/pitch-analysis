"""Prepare score-blind cohort stimuli and audit stored model membership.

This offline tool copies existing videos and reads bound JSON. It never loads
models, extracts features, computes DTW, imports answers, or scores preferences.
"""
from __future__ import annotations

from collections import Counter
import csv
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import statistics

from .native_pose_io import BoundReader, read_json, reference, sha256, write_json


PLAN_SCHEMA = "cohort-blind-review-plan-v1"
PUBLIC_SCHEMA = "cohort-blind-review-public-v1"
AGGREGATION = {"statistic": "median", "membership": "all_catalog_ready_same_side",
               "minimum_reference_pitches": 3}
_ID = re.compile(r"[A-Za-z0-9_-]{1,96}\Z")
_PAGE = """<!doctype html><html lang="zh-Hant"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>多球參考盲評</title><style>
body{font:16px system-ui,sans-serif;background:#f3f5f0;color:#20382d;margin:0;padding:24px}
main{max-width:1400px;margin:auto}h1{font-size:28px}button,select{font:inherit;padding:8px}
.cards{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px}
article{background:white;padding:16px;border-radius:12px}video{width:100%;background:#17251d}
nav,.pick{display:flex;gap:12px;align-items:center;flex-wrap:wrap;margin:16px 0}
.note{line-height:1.7;max-width:950px}#question{font-weight:bold}
@media(max-width:850px){.cards{grid-template-columns:1fr}body{padding:12px}}
</style><main><h1>多球參考盲評</h1>
<p class="note">每組包含固定參考集合的全部可比較影片。請看完 A、B 各組所有球，
判斷哪一組的整體動作較接近查詢影片：A、B 或 U（無法分辨）。不評投球好壞，
也不需要計算距離或中位數。影片本身可能顯示球員身分；本頁不提供模型數值、方向或排名。</p>
<nav><button id="previous">上一題</button><span id="question"></span><button id="next">下一題</button>
<a href="answers_template.csv" download>下載空白答卷 CSV</a></nav>
<p>這是素材準備／工具檢查頁，尚未啟動評分，也不會自動產生人工答案。</p>
<div class="cards"><article><h2>查詢影片</h2><video id="query" controls playsinline preload="metadata"></video></article>
<article><h2>參考組 A</h2><div class="pick"><label for="clips-a">參考球</label><select id="clips-a"></select><span id="count-a"></span></div>
<video id="video-a" controls playsinline preload="metadata"></video></article>
<article><h2>參考組 B</h2><div class="pick"><label for="clips-b">參考球</label><select id="clips-b"></select><span id="count-b"></span></div>
<video id="video-b" controls playsinline preload="metadata"></video></article></div>
<p class="note">答卷只填人工判斷，這個工具不會替你填答案或評分。請保留 CSV 的 protocol_id、review_id 與 question_id，
不要沿用先前單球盲評的答卷。每組的順序事先固定，不依模型距離挑片。</p>
<p id="review-id"></p></main><script src="review.js"></script></html>
"""


def _inside(root: Path, value: str | Path, *, exists=True) -> Path:
    p = Path(value)
    p = (p if p.is_absolute() else root / p).resolve(strict=exists)
    if not p.is_relative_to(root):
        raise ValueError("Review paths must stay inside the project")
    return p


def _id(value):
    if not isinstance(value, str) or _ID.fullmatch(value) is None:
        raise ValueError("Invalid review identity")
    return value


def _finite(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def _bound(root, ref):
    return BoundReader(root, [ref]).path(ref)


def _spec(root: Path, manifest_ref: dict) -> dict:
    manifest = read_json(_bound(root, manifest_ref))
    if manifest.get("schema_version") != "prototype-independent-evaluation-manifest-v1":
        raise ValueError("An explicit versioned query manifest is required")
    release_ref = manifest["reference_release_ref"]
    catalog = read_json(_bound(root, release_ref))
    if (catalog.get("schema_version") != "native-reference-release-v1"
            or catalog.get("status") != "qualified_reference_catalog"):
        raise ValueError("A bound qualified reference catalog is required")
    roster = catalog["roster"]
    if (len(roster) != 6 or len({_id(p["id"]) for p in roster}) != 6
            or Counter(p["throws"] for p in roster) != {"LEFT": 3, "RIGHT": 3}):
        raise ValueError("Six pitchers, three per throwing side, are required")
    sides = {p["id"]: p["throws"] for p in roster}
    cohorts = [{"cohort_id": f"C{i:02d}", "pitcher_id": p["id"],
                "throwing_side": p["throws"], "members": []}
               for i, p in enumerate(roster, 1)]
    by_pitcher = {c["pitcher_id"]: c for c in cohorts}
    inventory, seen_keys, seen_sha = [], set(), set()
    records = catalog["records"]
    for record in sorted(records, key=lambda r: (r["pitcher_id"], r["pitch_id"])):
        pid, pitch = _id(record["pitcher_id"]), _id(record["pitch_id"])
        video_ref = record["source_binding"]["source_refs"]["video_ref"]
        path = _bound(root, video_ref)
        digest = record["source_video_sha256"]
        if (pid not in sides or record["throwing_side"] != sides[pid]
                or path.suffix.lower() != ".mp4" or video_ref["sha256"] != digest
                or (pid, pitch) in seen_keys or digest in seen_sha):
            raise ValueError("Duplicate or inconsistent catalog video identity")
        seen_keys.add((pid, pitch))
        seen_sha.add(digest)
        status, reasons = record.get("status"), record.get("reason_codes")
        if status not in {"ready", "excluded"} or not isinstance(reasons, list):
            raise ValueError("Catalog ready/excluded inventory must be explicit")
        item = {"pitcher_id": pid, "pitch_id": pitch, "throwing_side": sides[pid],
                "source_video_sha256": digest, "video_ref": video_ref,
                "status": status, "reason_codes": reasons,
                "features_ref": record.get("features_ref"), "motion_ref": record.get("motion_ref")}
        inventory.append(item)
        if status == "ready":
            _bound(root, record["features_ref"])
            cohort = by_pitcher[pid]
            cohort["members"].append({"pitch_id": pitch, "source_video_sha256": digest,
                                      "video_ref": video_ref, "features_ref": record["features_ref"],
                                      "media": f"assets/{cohort['cohort_id']}_{len(cohort['members']) + 1:02d}.mp4"})
        elif not reasons:
            raise ValueError("Excluded catalog records must retain reasons")
    counts = Counter(r["status"] for r in inventory)
    if (catalog.get("source_count") != len(inventory) or catalog.get("ready_count") != counts["ready"]
            or catalog.get("excluded_count") != counts["excluded"]
            or any(sum(r["pitcher_id"] == p for r in inventory) < 5 for p in sides)
            or any(len(c["members"]) < 3 for c in cohorts)):
        raise ValueError("Catalog inventory/counts do not support the full fixed cohorts")
    cases = [c for c in manifest["cases"] if c.get("kind") == "self_recorded"]
    if (len(cases) != 6 or Counter(c["throwing_side"] for c in cases) != {"LEFT": 3, "RIGHT": 3}
            or len({_id(c["case_id"]) for c in cases}) != 6):
        raise ValueError("Exactly six query clips, three per side, are required")
    queries = []
    for case in sorted(cases, key=lambda c: c["case_id"]):
        source_ref = case["input_ref"]
        path = _bound(root, source_ref)
        if path.suffix.lower() != ".mp4" or source_ref["sha256"] in seen_sha:
            raise ValueError("Query videos must be MP4 and cannot overlap reference or query sources")
        seen_sha.add(source_ref["sha256"])
        queries.append({"case_id": case["case_id"], "throwing_side": case["throwing_side"],
                        "source_ref": source_ref, "media": f"assets/{case['case_id']}.mp4"})
    questions = []
    for query in queries:
        group_ids = [c["cohort_id"] for c in cohorts if c["throwing_side"] == query["throwing_side"]]
        for a, b in ((0, 1), (1, 2), (2, 0)):
            questions.append({"question_id": f"CB{len(questions) + 1:02d}", "case_id": query["case_id"],
                              "A": group_ids[a], "B": group_ids[b]})
    return {"input_manifest_ref": manifest_ref, "reference_release_ref": release_ref,
            "reference_version": catalog["release_version"], "queries": queries, "cohorts": cohorts,
            "source_inventory": inventory, "questions": questions, "aggregation": AGGREGATION}


def _public(spec):
    payload = {"schema_version": PUBLIC_SCHEMA,
               "queries": {q["case_id"]: {"src": q["media"]} for q in spec["queries"]},
               "cohorts": {c["cohort_id"]: {"clips": [{"clip_id": f"{i:02d}", "src": m["media"]}
                            for i, m in enumerate(c["members"], 1)]} for c in spec["cohorts"]},
               "questions": spec["questions"]}
    # Anonymous aliases alone do not identify the footage. Bind actual sources
    # and aggregation without exposing the private mapping in the reviewer.
    identity = {"protocol": PLAN_SCHEMA, "reference_release_ref": spec["reference_release_ref"],
                "queries": spec["queries"], "cohorts": spec["cohorts"],
                "aggregation": spec["aggregation"], "public": payload}
    payload["review_id"] = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    return payload


def _viewer_script(public):
    script = Path(__file__).parent / "review_assets/cohort_blind_review.js"
    return "const COHORT_REVIEW_DATA = " + json.dumps(public, ensure_ascii=True) + ";\n" + script.read_text(encoding="utf-8")


def prepare_review(root, manifest_path, output_dir):
    """Freeze every ready reference before results; create a fresh blind-only page.

    This prepares evaluation materials, not a formal acceptance or independence
    claim. All excluded catalog entries stay in the private plan.
    """
    root = Path(root).resolve(strict=True)
    manifest_ref = reference(root, _inside(root, manifest_path))
    spec = _spec(root, manifest_ref)
    output = _inside(root, output_dir, exists=False)
    if not output.is_relative_to(root / "analysis_results") or output.exists():
        raise ValueError("A fresh analysis_results review output is required")
    reviewer = output / "reviewer"
    (reviewer / "assets").mkdir(parents=True, exist_ok=False)
    media_refs = []
    media = [(q["source_ref"], q["media"]) for q in spec["queries"]]
    media += [(m["video_ref"], m["media"]) for c in spec["cohorts"] for m in c["members"]]
    for source_ref, alias in media:
        source = _bound(root, source_ref)
        target = reviewer / alias
        with source.open("rb") as src, target.open("xb") as dst:
            shutil.copyfileobj(src, dst)
        if sha256(target) != source_ref["sha256"]:
            raise ValueError("Copied review bytes differ from their bound source")
        media_refs.append(reference(root, target))
    public = _public(spec)
    write_json(reviewer / "public.json", public)
    (reviewer / "index.html").write_text(_PAGE, encoding="utf-8")
    (reviewer / "review.js").write_text(_viewer_script(public), encoding="utf-8")
    with (reviewer / "answers_template.csv").open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["protocol_id", "review_id", "question_id", "answer", "reviewer", "reviewed_at_utc", "note"])
        writer.writerows([PLAN_SCHEMA, public["review_id"], q["question_id"], "", "", "", ""]
                         for q in spec["questions"])
    if _spec(root, manifest_ref) != spec:
        raise ValueError("Bound inputs changed while preparing the reviewer")
    plan = {"schema_version": PLAN_SCHEMA, **spec,
            "review_id": public["review_id"], "reviewer_manifest_ref": reference(root, reviewer / "public.json"),
            "reviewer_file_refs": [reference(root, reviewer / name)
                                   for name in ("index.html", "review.js", "answers_template.csv")],
            "reviewer_media_refs": media_refs, "formal_acceptance": False,
            "independence_qualification_performed": False, "evaluation_started": False,
            "new_inference_calls": 0, "new_feature_extractions": 0, "new_dtw_calls": 0,
            "new_ground_truth_labels": 0}
    write_json(output / "plan.json", plan)
    return plan


def _load_plan(root, path):
    path = _inside(root, path)
    plan = read_json(path)
    if plan.get("schema_version") != PLAN_SCHEMA:
        raise ValueError("A new cohort blind plan is required; legacy single-clip plans are incompatible")
    spec = _spec(root, plan["input_manifest_ref"])
    if any(plan.get(k) != v for k, v in spec.items()):
        raise ValueError("Plan differs from its bound catalog/query inventory")
    public = _public(spec)
    public_path = _bound(root, plan["reviewer_manifest_ref"])
    if public_path != path.parent / "reviewer/public.json" or read_json(public_path) != public:
        raise ValueError("Public stimuli differ from the private frozen plan")
    viewer = path.parent / "reviewer"
    files = [_bound(root, ref) for ref in plan["reviewer_file_refs"]]
    if (len(files) != 3 or set(files) != {viewer / name for name in ("index.html", "review.js", "answers_template.csv")}
            or (viewer / "index.html").read_text(encoding="utf-8") != _PAGE
            or (viewer / "review.js").read_text(encoding="utf-8") != _viewer_script(public)):
        raise ValueError("Rendered viewer differs from the frozen review contract")
    with (viewer / "answers_template.csv").open(encoding="utf-8-sig", newline="") as stream:
        expected_rows = [["protocol_id", "review_id", "question_id", "answer", "reviewer", "reviewed_at_utc", "note"]]
        expected_rows += [[PLAN_SCHEMA, public["review_id"], q["question_id"], "", "", "", ""] for q in spec["questions"]]
        if list(csv.reader(stream)) != expected_rows:
            raise ValueError("Answer template differs from the frozen review contract")
    expected = {q["media"]: q["source_ref"]["sha256"] for q in spec["queries"]}
    expected.update({m["media"]: m["video_ref"]["sha256"] for c in spec["cohorts"] for m in c["members"]})
    actual = {}
    for ref in plan["reviewer_media_refs"]:
        media = _bound(root, ref)
        alias = media.relative_to(path.parent / "reviewer").as_posix()
        if alias in actual:
            raise ValueError("Duplicate copied review media")
        actual[alias] = ref["sha256"]
    if actual != expected or plan.get("review_id") != public["review_id"]:
        raise ValueError("Copied review membership differs from the frozen reference set")
    return plan


def _identity(record):
    return record["pitcher_id"], record["pitch_id"], record["source_video_sha256"]


def _identities(items):
    return [{"pitcher_id": p, "pitch_id": c, "source_video_sha256": s} for p, c, s in sorted(items)]


def check_membership(root, plan_path, case_id, comparison_path):
    """Check stored membership and aggregation; never derive preference scores.

    A catalog-ready set can differ from a query's actual used set. Such a query
    is reported mismatched/unavailable instead of silently shrinking stimuli.
    """
    root = Path(root).resolve(strict=True)
    path = _inside(root, plan_path)
    plan = _load_plan(root, path)
    query = next((q for q in plan["queries"] if q["case_id"] == case_id), None)
    if query is None:
        raise ValueError("Query is not in the frozen blind plan")
    comparison_path = _inside(root, comparison_path)
    comparison = read_json(comparison_path)
    if (comparison.get("schema_version") != "native-similarity-comparison-v1"
            or comparison.get("evidence_contract_version") != "native-comparison-evidence-v1"
            or comparison.get("reference_release_ref") != plan["reference_release_ref"]
            or comparison.get("bank_version") != plan["reference_version"]
            or comparison.get("query_source_video_sha256") != query["source_ref"]["sha256"]
            or comparison.get("query_throwing_side") != query["throwing_side"]):
        raise ValueError("Comparison source/version/side differs from the frozen review")
    pitchers = comparison.get("pitchers", [])
    if (comparison.get("ranking") is not None or comparison.get("product_ranking_available") is not False
            or comparison.get("formal_acceptance") is not False
            or any(p.get("rank") is not None for p in pitchers)):
        raise ValueError("Unaccepted product rankings cannot be used as blind review evidence")
    report = {"schema_version": "cohort-blind-membership-check-v1", "case_id": case_id,
              "plan_ref": reference(root, path), "comparison_ref": reference(root, comparison_path),
              "status": "unavailable", "issues": [], "missing": [], "unexpected": [],
              "unavailable_members": [], "new_inference_calls": 0, "new_dtw_calls": 0,
              "human_answers_read": 0, "preference_scores_computed": False, "formal_acceptance": False}
    if comparison.get("numerical_coverage_status") != "compared":
        report["issues"].append("complete_comparison_unavailable")
        return report
    rows = comparison["reference_comparisons"]
    inventory = {_identity(r) for r in plan["source_inventory"]}
    if len({_identity(r) for r in rows}) != len(rows) or {_identity(r) for r in rows} != inventory:
        report["issues"].append("reference_inventory_mismatch_or_duplicate")
    expected = {_identity(r) for r in plan["source_inventory"]
                if r["status"] == "ready" and r["throwing_side"] == query["throwing_side"]}
    used = []
    for row in rows:
        alignment = row.get("alignment")
        expected_row = next((r for r in plan["source_inventory"] if _identity(r) == _identity(row)), None)
        if expected_row is not None and row.get("throwing_side") != expected_row["throwing_side"]:
            report["issues"].append("reference_throwing_side_mismatch")
        if row.get("status") == "compared":
            if not isinstance(alignment, dict) or alignment.get("status") != "aligned" or not _finite(alignment.get("distance")):
                report["issues"].append("invalid_compared_alignment")
                continue
            used.append(row)
        elif _identity(row) in expected:
            report["unavailable_members"].append({**_identities({_identity(row)})[0],
                                                    "reason_codes": row.get("reason_codes", [])})
    actual = {_identity(r) for r in used}
    report["missing"] = _identities(expected - actual)
    report["unexpected"] = _identities(actual - expected)
    if report["missing"] or report["unexpected"]:
        report["issues"].append("review_model_membership_mismatch")
    if len({p["pitcher_id"] for p in pitchers}) != len(pitchers) or {p["pitcher_id"] for p in pitchers} != {c["pitcher_id"] for c in plan["cohorts"]}:
        report["issues"].append("pitcher_inventory_mismatch_or_duplicate")
    for cohort in plan["cohorts"]:
        pid = cohort["pitcher_id"]
        matching = [p for p in pitchers if p["pitcher_id"] == pid]
        if len(matching) != 1:
            continue
        pitcher = matching[0]
        members = [r for r in used if r["pitcher_id"] == pid]
        total = sum(r["pitcher_id"] == pid for r in plan["source_inventory"])
        if type(pitcher.get("valid_reference_count")) is not int or pitcher["valid_reference_count"] != len(members) or pitcher.get("reference_count") != total:
            report["issues"].append(f"reference_count_mismatch:{pid}")
        if cohort["throwing_side"] == query["throwing_side"]:
            if (len(members) < 3 or pitcher.get("status") != "compared" or not _finite(pitcher.get("distance"))
                    or not math.isclose(pitcher["distance"], statistics.median(r["alignment"]["distance"] for r in members), rel_tol=1e-12, abs_tol=1e-12)):
                report["issues"].append(f"median_aggregation_mismatch:{pid}")
        elif members or pitcher.get("distance") is not None or pitcher.get("status") != "not_applicable":
            report["issues"].append(f"different_side_result:{pid}")
        group_counts = pitcher.get("per_group_valid_reference_counts", {})
        if not isinstance(group_counts, dict) or not set(comparison.get("global_groups", [])).issubset(group_counts):
            report["issues"].append(f"missing_group_counts:{pid}")
            group_counts = group_counts if isinstance(group_counts, dict) else {}
        for group, count in group_counts.items():
            actual_count = sum(_finite(r["alignment"].get("group_summaries", {}).get(group, {}).get("mean_distance")) for r in members)
            if type(count) is not int or count != actual_count:
                report["issues"].append(f"group_count_mismatch:{pid}:{group}")
    report["issues"] = sorted(set(report["issues"]))
    report["status"] = "mismatched" if report["issues"] else "matched"
    return report
