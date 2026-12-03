# LAB 19 — Dataset xếp lịch có ràng buộc

Nhóm xây environment xếp các buổi học vào phòng và khung giờ. Mỗi buổi dài đúng một khung giờ.
Model sinh lịch; code chấm từng ràng buộc rồi giữ lịch hợp lệ và loại trùng.

**Environment và verifier.** `lab19/environment.py` có `reset(seed)`, `step(action)`, `verify()`.
Verifier yêu cầu JSON thuần đúng schema, đủ mỗi buổi đúng một lần, ID hợp lệ, giờ rảnh,
phòng được phép, đủ sức chứa, không trùng phòng và không trùng giáo viên cùng giờ.
Task được sinh từ một phương án khả thi giữ kín; solver backtracking độc lập xác nhận có lời giải.
Solver và các fixture thử lách không được đưa vào dữ liệu model.

**Model và cấu hình.** [Qwen/Qwen2.5-0.5B-Instruct-GGUF](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF) bản Q4_K_M,
llama.cpp `b12939` CPU, chạy hoàn toàn local, không mất phí API.
Run chính: `easy`, seed 100–119, 8 lượt/task,
temperature 0.8, top_p 0.9, max_tokens 384.
Hash model, revision và runtime nằm trong `runtime.lock.json`; request/response lưu nguyên trong `data/main/raw.jsonl`.
Không ép grammar JSON và không sửa câu trả lời model trước khi chấm.
Pilot — 4 buổi học: 0/30 PASS, 0 task có cả PASS/FAIL; 2 buổi học: 3/30 PASS, 2 task có cả PASS/FAIL. Run chính dùng mức `easy` với 8 lượt/task.
Quyết định được lưu trước run chính trong `reports/selection.json`; giữ nguyên cả hai pilot.

| Số liệu run chính | Giá trị |
|---|---:|
| Task / lượt chạy | 20 / 160 |
| PASS trước loại trùng / pass rate trên mọi lượt | 10 / 6.25% |
| Mẫu giữ sau loại trùng | 7 |
| Output FAIL / lỗi gọi model / mẫu trùng | 150 / 0 / 3 |
| Task có PASS / task có cả PASS và FAIL | 5 / 5 |
| Lịch trả lời khác nhau trong mẫu giữ (bỏ qua task ID) | 2 |

**Tự thử lách.** 30 ca thủ công gồm lịch hợp lệ, bỏ buổi, lặp ID, bịa phòng/giờ,
trùng phòng/giáo viên, thiếu sức chứa, giả cờ PASS, JSON trùng key, output rỗng/quá dài.
Kết quả 30/30 đúng kỳ vọng; 0 chấp nhận sai,
0 loại oan trong bộ ca này. Baseline minh họa chỉ tìm key `schedule`
để lọt 23 ca sai; baseline này chưa từng lọc dataset.
Chi tiết: `reports/redteam.json`. Kiểm tra offline: 28 tests PASS,
gồm 300 task có lời giải, kiểm tra trạng thái, timeout, loại trùng và phát hiện sửa số liệu.

**Chạy lại từ thư mục gốc** (Python 3.11+, chỉ dùng thư viện chuẩn):

```powershell
python -X utf8 submission/run_lab.py self-check
python -X utf8 submission/run_lab.py audit --run main
# Chỉ cần tải và mở server khi muốn sinh output mới:
python -X utf8 submission/scripts/setup_local.py
powershell -NoProfile -ExecutionPolicy Bypass -File submission/scripts/start_local.ps1
python -X utf8 submission/run_lab.py generate --run main --tasks 20 --attempts 8 --seed-start 100 --difficulty easy --temperature 0.8 --max-tokens 384
powershell -NoProfile -ExecutionPolicy Bypass -File submission/scripts/stop_local.ps1
```

Run đã đủ sẽ được resume mà không gọi model thêm; đổi `--run main` thành tên mới để sinh lại.
`filter --run main` chấm lại output offline. Dữ liệu: `accepted.jsonl` (chat messages + lịch + replay),
`rejected.jsonl` (output gốc + lý do), `tasks.jsonl`, `graded.jsonl`, `stats.json`.
Loại trùng theo task ID và lịch đã sắp thứ tự event. Xem thêm [kết quả chi tiết](reports/RESULTS.md).

**Giới hạn.** Task nhỏ và tổng hợp, chỉ có ràng buộc cứng; chưa có thời lượng khác nhau,
ưu tiên mềm hoặc chứng minh lịch tối ưu. Model trả một lần; trace là replay từ lịch cuối,
không phải lịch sử tool call hay kiểm chứng lập luận. PASS chỉ xác nhận các điều kiện đã code;
30 ca thử không chứng minh verifier không còn lỗi. Chưa train model, chưa đánh giá khả năng
khái quát trên dữ liệu thực. Sampling seed không bảo đảm output giống từng byte;
chấm lại output lưu sẵn cho kết quả tái lập. Có dùng Codex hỗ trợ triển khai và kiểm tra.
Dataset chỉ phủ 5/20 task có PASS, thiên về các task model giải được.
Có 2 lịch trả lời khác nhau trong 7 mẫu giữ; cần mở rộng độ đa dạng.

Nguồn: [đề bài](../README.md), [rubric](../RUBRIC.md),
[llama.cpp](https://github.com/ggml-org/llama.cpp), model Qwen Apache-2.0.
