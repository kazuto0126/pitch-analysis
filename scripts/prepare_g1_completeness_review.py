"""Prepare the twelve approved whole-clip review views, with no predictions.

The original videos and saved jobs are read-only. Derived MP4s are viewing copies;
their frame maps retain the original frame indices and exact fractional FPS.
No human answer is inferred or written by this helper.
"""
from __future__ import annotations

import argparse
from fractions import Fraction
import hashlib
import html
import json
from pathlib import Path
import shutil
import subprocess


INVENTORY = "docs/dataset_selections/g1_completeness_proposal_20261106.json"
OUTPUT = "analysis_results/g1_completeness_20261107_01/review"
VIEW_NAMES = {
    "original": "原片",
    "remove_prefix_35_percent": "去掉前35%的觀看視圖",
    "remove_suffix_35_percent": "去掉後35%的觀看視圖",
}
LABELS = {
    "complete": "完整",
    "missing_preparation": "缺準備",
    "missing_follow_through": "缺收尾",
    "missing_both": "準備與收尾都缺",
    "uncertain": "看不清／無法判斷",
}


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def contained(root: Path, relative: str) -> Path:
    path = (root / relative).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError("Review input/output must stay inside this repository")
    return path


def read_bound(root: Path, ref: dict) -> tuple[Path, dict]:
    path = contained(root, ref["path"])
    if digest(path) != ref["sha256"]:
        raise ValueError(f"SHA256 mismatch: {ref['path']}")
    return path, load(path)


def write_new(path: Path, value: dict) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def probe(path: Path, ffprobe: str = "ffprobe") -> dict:
    completed = subprocess.run(
        [ffprobe, "-v", "error", "-select_streams", "v:0", "-count_frames",
         "-show_entries", "stream=codec_name,pix_fmt,width,height,avg_frame_rate,r_frame_rate,nb_read_frames",
         "-of", "json", str(path)], check=True, capture_output=True, text=True,
    )
    streams = json.loads(completed.stdout)["streams"]
    if len(streams) != 1:
        raise ValueError("Exactly one selected video stream is required")
    stream = streams[0]
    fps = Fraction(stream["avg_frame_rate"])
    if fps <= 0 or Fraction(stream["r_frame_rate"]) != fps:
        raise ValueError("Review media must preserve a constant fractional FPS")
    return {"codec": stream["codec_name"], "pix_fmt": stream["pix_fmt"],
            "width": stream["width"], "height": stream["height"],
            "fps_fraction": str(fps), "frame_count": int(stream["nb_read_frames"])}


def validate_probe(actual: dict, source: dict, count: int) -> None:
    expected = {**source, "codec": "h264", "pix_fmt": "yuv420p", "frame_count": count}
    if actual != expected:
        raise ValueError(f"Review media does not match expected frames/FPS/dimensions: {actual} != {expected}")


def trim_view(source: Path, target: Path, start: int, end: int,
              source_info: dict, *, ffmpeg: str = "ffmpeg", ffprobe: str = "ffprobe") -> dict:
    """Encode a frame-exact inclusive range, without changing its frame rate."""
    if type(start) is not int or type(end) is not int or not 0 <= start <= end < source_info["frame_count"]:
        raise ValueError("Invalid original-frame view range")
    count = end - start + 1
    binding_path = target.with_suffix(".binding.json")
    binding = {"source_sha256": digest(source), "start_frame": start, "end_frame": end,
               "end_inclusive": True, "fps_fraction": source_info["fps_fraction"]}
    if target.exists() or binding_path.exists():
        if not target.exists() or not binding_path.exists():
            raise ValueError(f"Existing partial review output needs inspection: {target}")
        saved = load(binding_path)
        if any(saved.get(key) != value for key, value in binding.items()) or saved.get("output_sha256") != digest(target):
            raise ValueError(f"Existing review output binding differs: {target}")
        actual = probe(target, ffprobe)
        validate_probe(actual, source_info, count)
        return actual
    temporary = target.with_name(target.stem + ".pending.mp4")
    if temporary.exists():
        raise ValueError(f"Prior partial encoding needs inspection: {temporary}")
    subprocess.run(
        [ffmpeg, "-nostdin", "-v", "error", "-n", "-i", str(source), "-map", "0:v:0",
         "-vf", f"trim=start_frame={start}:end_frame={end + 1},setpts=PTS-STARTPTS",
         "-an", "-c:v", "libx264", "-preset", "fast", "-crf", "18",
         "-pix_fmt", "yuv420p", "-fps_mode", "cfr", "-r", source_info["fps_fraction"],
         "-movflags", "+faststart", str(temporary)],
        check=True, capture_output=True, text=True,
    )
    actual = probe(temporary, ffprobe)
    validate_probe(actual, source_info, count)
    temporary.rename(target)
    write_new(binding_path, {**binding, "output_sha256": digest(target)})
    return actual


def frame_map(start: int, end: int, fps: Fraction) -> list[dict]:
    return [{"view_frame_index": index - start, "source_frame_index": index,
             "view_time_seconds_fraction": str(Fraction(index - start) / fps),
             "source_time_seconds_fraction": str(Fraction(index) / fps)}
            for index in range(start, end + 1)]


def answer_template(records: list[dict]) -> dict:
    return {"schema_version": "g1-completeness-whole-clip-review-v1",
            "status": "pending", "reviewer": None, "reviewed_at_utc": None,
            "allowed_labels": LABELS, "review_scope": "whole_clip_completeness_only",
            "source_views_are_independent_people": False,
            "answers": [{"review_id": item["review_id"], "source_id": item["source_id"], "view_id": item["view_id"],
                         "source_video_sha256": item["source_sha256"],
                         "view_video_sha256": item["video_sha256"],
                         "source_start_frame": item["source_start_frame"],
                         "source_end_frame": item["source_end_frame"],
                         "label": None, "note": ""} for item in records]}


def page(records: list[dict]) -> str:
    cards = []
    for item in records:
        fps = Fraction(item["fps_fraction"])
        span = f"{item['source_start_frame']}–{item['source_end_frame']}"
        cards.append(f'''<section id="{html.escape(item['view_id'])}">
<h2>{html.escape(item['review_id'])} · {html.escape(item['source_id'])} · {html.escape(VIEW_NAMES[item['view_kind']])}</h2>
<p>原片第 {span} 格（0 起算）；{html.escape(str(fps))} FPS；共 {item['technical']['frame_count']} 格。
觀看副本從 0 秒開始；對照原片時請使用下方 frame mapping。</p>
<video controls preload="metadata" playsinline src="{html.escape(item['video_path'])}"></video>
<p><a href="{html.escape(item['video_path'])}">直接開啟影片</a> ·
<a href="{html.escape(item['frame_mapping_path'])}">原格／時間對照</a></p>
<p class="answer">請判斷：完整／缺準備／缺收尾／兩者都缺／看不清。可直接在對話回覆「{html.escape(item['review_id'])}：答案」。</p>
</section>''')
    navigation = " · ".join(f'<a href="#{html.escape(item["view_id"])}">{item["review_id"]}</a>' for item in records)
    return '''<!doctype html><html lang="zh-Hant"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>G1 完整性人工覆核：12個短片</title>
<style>body{font:17px/1.65 system-ui,sans-serif;max-width:1100px;margin:auto;padding:20px;background:#171a22;color:#eee}a{color:#87c6ff}section{padding:18px 0;border-top:1px solid #555}video{display:block;width:100%;max-height:650px;background:#000}.answer{padding:12px;background:#252d3c}nav{position:sticky;top:0;background:#171a22;padding:8px 0}</style>
<h1>G1 完整性人工覆核</h1>
<p>只看原始影像的準備、投球及收尾是否完整；不評骨架、不找精確事件格、不評動作好壞。
完整＝準備到收尾都可看見；缺準備／缺收尾＝確定對應動作被截掉；看不清＝不足以判斷。正常身體遮擋不必然等於缺動作。</p>
<p>截短視圖可能只刪掉留白，不能因標示「去掉35%」就當作缺動作。所有答案目前留空，這裡沒有演算法判斷。
先依序看R01–R12；可回到原片比較，但請各項照實回答。需慢看可使用播放器的播放速度選單。</p>
<nav>''' + navigation + "</nav>" + "\n".join(cards) + "</html>\n"


def prepare(root: Path, inventory_path: Path, output: Path,
            *, ffmpeg: str = "ffmpeg", ffprobe: str = "ffprobe") -> dict:
    root, inventory_path, output = root.resolve(), inventory_path.resolve(), output.resolve()
    if not inventory_path.is_relative_to(root) or not output.is_relative_to(root):
        raise ValueError("Review inventory and output must stay inside this repository")
    inventory = load(inventory_path)
    if inventory.get("schema_version") != "g1-completeness-proposal-inventory-v1" or len(inventory["development_query_views"]) != 4:
        raise ValueError("Expected the approved four-source inventory")
    output.mkdir(parents=True, exist_ok=True)
    records, source_bindings = [], []
    for clip in inventory["development_query_views"]:
        source_id = clip["clip_id"]
        if not source_id.isidentifier():
            raise ValueError("Unsafe source ID")
        _, job = read_bound(root, clip["existing_query_ref"])
        _, preparation = read_bound(root, job["preparation_ref"])
        source_ref = preparation["source_ref"]
        source = contained(root, source_ref["path"])
        if digest(source) != source_ref["sha256"]:
            raise ValueError("Original video SHA256 differs")
        source_info = probe(source, ffprobe)
        validate_probe(source_info, source_info, clip["frame_count"])
        folder = output / source_id
        folder.mkdir(exist_ok=True)
        copied = folder / "original.mp4"
        if copied.exists():
            if digest(copied) != source_ref["sha256"]:
                raise ValueError("Existing original viewing copy differs")
        else:
            shutil.copyfile(source, copied)
        for kind in VIEW_NAMES:
            start, end = clip["views"][kind]
            if not 0 <= start <= end < clip["frame_count"]:
                raise ValueError("Frozen view range is invalid")
            target = copied if kind == "original" else folder / f"{kind}.mp4"
            actual = probe(target, ffprobe) if kind == "original" else trim_view(copied, target, start, end, source_info, ffmpeg=ffmpeg, ffprobe=ffprobe)
            validate_probe(actual, source_info, end - start + 1)
            view_id = f"{source_id}__{kind}"
            mapping = folder / f"{kind}.frames.json"
            mapping_data = {"schema_version": "review-video-frame-map-v1", "source_id": source_id,
                            "view_id": view_id, "fps_fraction": source_info["fps_fraction"],
                            "source_video_sha256": source_ref["sha256"],
                            "time_rule": "original_frame_index / exact_fractional_fps",
                            "frames": frame_map(start, end, Fraction(source_info["fps_fraction"]))}
            if mapping.exists():
                if load(mapping) != mapping_data:
                    raise ValueError("Existing source-frame mapping differs")
            else:
                write_new(mapping, mapping_data)
            records.append({"review_id": f"R{len(records)+1:02d}", "source_id": source_id,
                            "view_id": view_id, "view_kind": kind,
                            "source_start_frame": start, "source_end_frame": end,
                            "end_inclusive": True, "fps_fraction": source_info["fps_fraction"],
                            "source_sha256": source_ref["sha256"], "video_sha256": digest(target),
                            "video_path": target.relative_to(output).as_posix(),
                            "frame_mapping_path": mapping.relative_to(output).as_posix(),
                            "technical": actual})
        if digest(source) != source_ref["sha256"]:
            raise ValueError("Read-only original changed during review preparation")
        source_bindings.append({"source_id": source_id, "source_ref": source_ref,
                                "source_unchanged": True})
    manifest = {"schema_version": "g1-completeness-review-materials-v1",
                "inventory_ref": {"path": inventory_path.relative_to(root).as_posix(),
                                  "sha256": digest(inventory_path)},
                "source_bindings": source_bindings, "views": records,
                "new_model_calls": 0, "human_answers_added": 0,
                "algorithm_results_displayed": False, "canonical_ground_truth_changed": False}
    manifest_path = output / "review_manifest.json"
    if manifest_path.exists():
        if load(manifest_path) != manifest:
            raise ValueError("Existing review manifest differs; refusing overwrite")
    else:
        write_new(manifest_path, manifest)
    answers = output / "review_answers.template.json"
    if not answers.exists():
        write_new(answers, answer_template(records))
    index = output / "index.html"
    rendered = page(records)
    if index.exists() and index.read_text(encoding="utf-8") != rendered:
        raise ValueError("Existing review page differs; refusing overwrite")
    if not index.exists():
        index.write_text(rendered, encoding="utf-8", newline="\n")
    checklist = output / "REVIEW_CHECKLIST.md"
    if not checklist.exists():
        lines = ["# G1 十二項整片完整性覆核", "", "開啟同目錄 index.html，依R01–R12完整觀看。",
                 "只回答：完整／缺準備／缺收尾／兩者都缺／看不清。可在對話回覆，無需手動改JSON。",
                 "不標關節或精確事件；截短片可能仍完整，請按影片回答。所有label目前都是null。", "",
                 "| 題號 | 來源 | 視圖 | 原片格數範圍（含兩端） | 你的答案 |", "|---|---|---|---|---|"]
        lines += [f"| {r['review_id']} | {r['source_id']} | {VIEW_NAMES[r['view_kind']]} | {r['source_start_frame']}–{r['source_end_frame']} | |" for r in records]
        lines += ["", "review_answers.template.json只作空白格式；reviewer與UTC時間需由實際覆核者填寫。",
                  "所有視圖保留原格及精確分數時間對照；觀看副本的第0秒不會改寫分析原片時間。",
                  "原檔只讀，沒有執行pose、tracking或完整性方法，也沒有自動填入人工答案。", ""]
        checklist.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--inventory", default=INVENTORY)
    parser.add_argument("--output", default=OUTPUT)
    parser.add_argument("--ffmpeg", default="ffmpeg")
    parser.add_argument("--ffprobe", default="ffprobe")
    args = parser.parse_args()
    root = args.root.resolve()
    manifest = prepare(root, contained(root, args.inventory), contained(root, args.output),
                       ffmpeg=args.ffmpeg, ffprobe=args.ffprobe)
    print(json.dumps({"views": len(manifest["views"]), "sources": len(manifest["source_bindings"]),
                      "output": args.output, "model_calls": 0, "human_answers_added": 0}))


if __name__ == "__main__":
    main()
