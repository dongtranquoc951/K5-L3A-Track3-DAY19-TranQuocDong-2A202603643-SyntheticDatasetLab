"""Rebuild the submission README and detailed results from actual saved evidence."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lab19.pipeline import audit_run, read_jsonl, write_json  # noqa: E402


def main() -> None:
    reports = ROOT / "reports"
    reports.mkdir(exist_ok=True)
    test_run = subprocess.run(
        [sys.executable, "-X", "utf8", str(ROOT / "run_lab.py"), "self-check"],
        capture_output=True, text=True, encoding="utf-8", cwd=ROOT.parent,
    )
    output = test_run.stdout + test_run.stderr
    (reports / "validation.log").write_text(output, encoding="utf-8")
    match = re.search(r"Ran (\d+) tests", output)
    validation = {"command": "python -X utf8 submission/run_lab.py self-check",
                  "exit_code": test_run.returncode,
                  "tests_run": int(match.group(1)) if match else None,
                  "passed": test_run.returncode == 0}
    write_json(reports / "validation.json", validation)
    if test_run.returncode:
        raise RuntimeError("Validation failed; see reports/validation.log")
    redteam = json.loads((reports / "redteam.json").read_text(encoding="utf-8"))
    runs = []
    for path in sorted((ROOT / "data").iterdir()):
        if path.is_dir() and (path / "manifest.json").exists():
            audit = audit_run(path)
            write_json(reports / f"audit-{path.name}.json", audit)
            manifest = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
            stats = json.loads((path / "stats.json").read_text(encoding="utf-8"))
            runs.append((path, manifest, stats))
    main_path, manifest, stats = next(run for run in runs if run[0].name == "main")
    cfg = manifest["config"]
    model = manifest["runtime_lock"]["model"]
    runtime = manifest["runtime_lock"]["runtime"]
    accepted_records = read_jsonl(main_path / "accepted.jsonl")
    distinct_answers = len({json.dumps(record["schedule"], sort_keys=True) for record in accepted_records})
    stats_by_run = {path.name: s for path, _, s in runs}
    pilot_summaries = []
    for name, label in (("pilot-medium", "4 buổi học"), ("pilot-easy", "2 buổi học")):
        if name in stats_by_run:
            s = stats_by_run[name]
            pilot_summaries.append(f"{label}: {s['passes_before_dedupe']}/{s['attempts']} PASS, "
                                   f"{s['tasks_with_pass_and_fail']} task có cả PASS/FAIL")
    pilot_summary = "; ".join(pilot_summaries)
    pct = f"{stats['pass_rate_all_attempts']:.2%}"
    seed_end = cfg["seed_start"] + cfg["tasks"] - 1
    generation_command = (
        f"python -X utf8 submission/run_lab.py generate --run main "
        f"--tasks {cfg['tasks']} --attempts {cfg['attempts_per_task']} "
        f"--seed-start {cfg['seed_start']} --difficulty {cfg['difficulty']} "
        f"--temperature {cfg['temperature']} --max-tokens {cfg['max_tokens']}"
    )
    readme = f"""# LAB 19 — Dataset xếp lịch có ràng buộc

Nhóm xây environment xếp các buổi học vào phòng và khung giờ. Mỗi buổi dài đúng một khung giờ.
Model sinh lịch; code chấm từng ràng buộc rồi giữ lịch hợp lệ và loại trùng.

**Environment và verifier.** `lab19/environment.py` có `reset(seed)`, `step(action)`, `verify()`.
Verifier yêu cầu JSON thuần đúng schema, đủ mỗi buổi đúng một lần, ID hợp lệ, giờ rảnh,
phòng được phép, đủ sức chứa, không trùng phòng và không trùng giáo viên cùng giờ.
Task được sinh từ một phương án khả thi giữ kín; solver backtracking độc lập xác nhận có lời giải.
Solver và các fixture thử lách không được đưa vào dữ liệu model.

**Model và cấu hình.** [{{repo}}](https://huggingface.co/{model['repo']}) bản {model['quantization']},
llama.cpp `{runtime['release']}` CPU, chạy hoàn toàn local, không mất phí API.
Run chính: `{cfg['difficulty']}`, seed {cfg['seed_start']}–{seed_end}, {cfg['attempts_per_task']} lượt/task,
temperature {cfg['temperature']}, top_p {cfg['top_p']}, max_tokens {cfg['max_tokens']}.
Hash model, revision và runtime nằm trong `runtime.lock.json`; request/response lưu nguyên trong `data/main/raw.jsonl`.
Không ép grammar JSON và không sửa câu trả lời model trước khi chấm.
Pilot — {pilot_summary}. Run chính dùng mức `{cfg['difficulty']}` với {cfg['attempts_per_task']} lượt/task.
Quyết định được lưu trước run chính trong `reports/selection.json`; giữ nguyên cả hai pilot.

| Số liệu run chính | Giá trị |
|---|---:|
| Task / lượt chạy | {stats['tasks']} / {stats['attempts']} |
| PASS trước loại trùng / pass rate trên mọi lượt | {stats['passes_before_dedupe']} / {pct} |
| Mẫu giữ sau loại trùng | {stats['accepted_after_dedupe']} |
| Output FAIL / lỗi gọi model / mẫu trùng | {stats['failed_outputs']} / {stats['generation_errors']} / {stats['duplicates_removed']} |
| Task có PASS / task có cả PASS và FAIL | {stats['tasks_with_pass']} / {stats['tasks_with_pass_and_fail']} |
| Lịch trả lời khác nhau trong mẫu giữ (bỏ qua task ID) | {distinct_answers} |

**Tự thử lách.** {redteam['total']} ca thủ công gồm lịch hợp lệ, bỏ buổi, lặp ID, bịa phòng/giờ,
trùng phòng/giáo viên, thiếu sức chứa, giả cờ PASS, JSON trùng key, output rỗng/quá dài.
Kết quả {redteam['matched']}/{redteam['total']} đúng kỳ vọng; {redteam['false_accepts']} chấp nhận sai,
{redteam['false_rejects']} loại oan trong bộ ca này. Baseline minh họa chỉ tìm key `schedule`
để lọt {redteam['weak_demo_false_accepts']} ca sai; baseline này chưa từng lọc dataset.
Chi tiết: `reports/redteam.json`. Kiểm tra offline: {validation['tests_run']} tests PASS,
gồm 300 task có lời giải, kiểm tra trạng thái, timeout, loại trùng và phát hiện sửa số liệu.

**Chạy lại từ thư mục gốc** (Python 3.11+, chỉ dùng thư viện chuẩn):

```powershell
python -X utf8 submission/run_lab.py self-check
python -X utf8 submission/run_lab.py audit --run main
# Chỉ cần tải và mở server khi muốn sinh output mới:
python -X utf8 submission/scripts/setup_local.py
powershell -NoProfile -ExecutionPolicy Bypass -File submission/scripts/start_local.ps1
{generation_command}
powershell -NoProfile -ExecutionPolicy Bypass -File submission/scripts/stop_local.ps1
```

Run đã đủ sẽ được resume mà không gọi model thêm; đổi `--run main` thành tên mới để sinh lại.
`filter --run main` chấm lại output offline. Dữ liệu: `accepted.jsonl` (chat messages + lịch + replay),
`rejected.jsonl` (output gốc + lý do), `tasks.jsonl`, `graded.jsonl`, `stats.json`.
Loại trùng theo task ID và lịch đã sắp thứ tự event. Xem thêm [kết quả chi tiết](reports/RESULTS.md).

**Giới hạn.** Task nhỏ và tổng hợp, chỉ có ràng buộc cứng; chưa có thời lượng khác nhau,
ưu tiên mềm hoặc chứng minh lịch tối ưu. Model trả một lần; trace là replay từ lịch cuối,
không phải lịch sử tool call hay kiểm chứng lập luận. PASS chỉ xác nhận các điều kiện đã code;
{redteam['total']} ca thử không chứng minh verifier không còn lỗi. Chưa train model, chưa đánh giá khả năng
khái quát trên dữ liệu thực. Sampling seed không bảo đảm output giống từng byte;
chấm lại output lưu sẵn cho kết quả tái lập. Có dùng Codex hỗ trợ triển khai và kiểm tra.
Dataset chỉ phủ {stats['tasks_with_pass']}/{stats['tasks']} task có PASS, thiên về các task model giải được.
Có {distinct_answers} lịch trả lời khác nhau trong {stats['accepted_after_dedupe']} mẫu giữ; cần mở rộng độ đa dạng.

Nguồn: [đề bài](../README.md), [rubric](../RUBRIC.md),
[llama.cpp](https://github.com/ggml-org/llama.cpp), model Qwen Apache-2.0.
""".replace("{repo}", model["repo"])
    (ROOT / "README.md").write_text(readme, encoding="utf-8")

    lines = ["# Kết quả thực nghiệm LAB 19", "",
             "Mọi số dưới đây được tính từ output đã lưu; các run pilot được báo riêng với run chính.", "",
             "| Run | Độ khó | Seed | Task | Lượt | PASS | Giữ | Pass rate | Có cả PASS/FAIL |", "|---|---|---|---:|---:|---:|---:|---:|---:|"]
    for path, run_manifest, s in runs:
        c = run_manifest["config"]
        lines.append(f"| {path.name} | {c['difficulty']} | {c['seed_start']}–{c['seed_start']+c['tasks']-1} | "
                     f"{s['tasks']} | {s['attempts']} | {s['passes_before_dedupe']} | {s['accepted_after_dedupe']} | "
                     f"{s['pass_rate_all_attempts']:.2%} | {s['tasks_with_pass_and_fail']} |")
    lines += ["", "Pilot — " + pilot_summary + ".",
              f"Run chính dùng mức {cfg['difficulty']}, {cfg['attempts_per_task']} lượt/task, giữ nguyên mọi điều kiện kiểm tra.",
              "Quyết định và hash bằng chứng pilot được lưu trước run chính trong selection.json.",
              "Pilot dùng để chọn độ khó; run chính dùng dải seed khác và chạy toàn bộ task đã định trước.",
              "Task không có PASS vẫn được giữ trong tasks/raw/stats, không bị bỏ khỏi mẫu số.",
              "Run chính không phải một phép đánh giá held-out độc lập để chọn model; mục tiêu là tạo dataset.",
              "", "## Cách đếm", "",
              "- Pass rate trên mọi lượt = PASS trước dedupe / tổng lượt, gồm cả lỗi gọi model ở mẫu số.",
              "- Pass rate trên response = PASS / số response không có lỗi gọi model; ghi riêng trong stats.json.",
              "- Mẫu giữ = PASS trừ lịch trùng trong cùng task; đổi thứ tự các assignment vẫn là cùng lịch.",
              "- Task có cả PASS và FAIL chỉ tính output thất bại; lỗi kết nối không được dùng thay cho output FAIL.",
              "- Output bị cắt do hết token được loại với INCOMPLETE_GENERATION.", "",
              "## Lý do loại ở run chính", "", "| Lý do | Số mẫu |", "|---|---:|"]
    for reason, count in stats["rejection_reasons"].items():
        lines.append(f"| {reason} | {count} |")
    lines += ["", "## Theo task ở run chính", "", "| Task | Lượt | PASS | Output FAIL | Lỗi gọi model |", "|---|---:|---:|---:|---:|"]
    for t in stats["per_task"]:
        lines.append(f"| {t['task_id']} | {t['attempts']} | {t['passes']} | {t['failed_outputs']} | {t['errors']} |")
    if accepted_records:
        example = accepted_records[0]
        lines += ["", "## Mẫu được giữ thực tế", "",
                  f"Task `{example['task_id']}`, record `{example['record_id']}`; task đầy đủ và replay nằm trong accepted.jsonl.",
                  "", "```json", json.dumps({"schedule": example["schedule"]}, indent=2, ensure_ascii=False), "```", ""]
    lines += ["", "## Mẫu bị loại thực tế", ""]
    sampled_reasons = set()
    for record in read_jsonl(main_path / "rejected.jsonl"):
        reason = record["filter_reason"]
        if reason in sampled_reasons or reason == "DUPLICATE_VALID_SCHEDULE":
            continue
        sampled_reasons.add(reason)
        lines += [f"### {record['task_id']} — lượt {record['attempt']}", "",
                  f"`{reason}`: {record['verdict']['reason']}", "", "```text",
                  record["raw_output"] or str(record["error"]), "```", ""]
        if len(sampled_reasons) == 4:
            break
    lines += ["## Kiểm chứng và nguồn gốc", "",
              f"- Self-check: {validation['tests_run']} tests PASS; log đầy đủ ở validation.log.",
              f"- Red team: {redteam['matched']}/{redteam['total']} ca đúng kỳ vọng; kết quả giới hạn trong bộ ca đã thử.",
              "- audit-*.json kiểm lại output, verdict, dataset, thống kê, hash và prompt theo seed.",
              "- raw.jsonl giữ request/response thực, thời gian và sampling seed từng lượt.",
              "- manifest.json giữ cấu hình, thông tin runtime và hash code lúc bắt đầu.",
              "- Audit là kiểm tra nhất quán bằng code; không phải chứng thực mật mã nguồn gốc model.",
              "- Fixture của test, lời giải solver và baseline yếu không được tính vào số liệu dataset.", ""]
    (reports / "RESULTS.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote README and results from {len(runs)} audited runs; {validation['tests_run']} tests passed.")


if __name__ == "__main__":
    main()
