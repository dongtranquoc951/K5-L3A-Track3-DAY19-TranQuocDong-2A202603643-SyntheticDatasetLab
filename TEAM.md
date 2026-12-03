# Team

LAB 19 · Dataset từ environment của bạn. Nhóm 1–3 người · 105 phút trong buổi · nộp 12:45–13:00.

Hai phần: **environment** (task + verifier) và **dataset** (sinh → chấm → lọc). Nộp ba thứ: code, dataset, README một trang. Cách chấm: [RUBRIC.md](RUBRIC.md).

## Thông tin nhóm

- Tên nhóm: N1N
- Lớp: `L3A`
- Nơi nộp (repo, notebook hoặc thư mục; hình thức tự do, miễn người khác mở ra và hiểu được):
- Task nhóm chọn:

## Thành viên

Họ tên đầy đủ và MSSV của mọi thành viên. Nhóm một người chỉ điền dòng 1; nhóm hai người để trống dòng 3.

Vai do nhóm tự chia theo hai phần của lab:

- **Environment:** task, `reset` / action / `step`, chỗ model làm việc.
- **Verifier:** code trả PASS hoặc FAIL kèm lý do, và một ca đã thử lừa verifier (kết quả, và cách vá nếu lách được).
- **Dataset và README:** số lượt sinh, số giữ, vài mẫu bị loại kèm lý do, giới hạn còn thiếu.

| STT | Họ và tên | MSSV | Vai |
| --: | --------- | ---- | --- |
|   1 | Trần Quốc Đông | 2A202603643 | Environment, verifier, sinh/chấm/lọc dataset và README — bài cá nhân |

## Cá nhân

Mỗi thành viên tự viết một mục bên dưới (chép mẫu, đổi tiêu đề thành họ tên không dấu và MSSV, ví dụ `## NguyenVanAn-20241234`).

## TranQuocDong-2A202603643

Bài cá nhân LAB 19 — ngày 03/12/2026, lớp L3A. Đề tài: sinh dataset xếp lịch có ràng buộc bằng model local.

### Phần việc phụ trách

Tôi phụ trách cả hai phần của lab, từ xây dựng environment và verifier đến chạy model, lọc dataset, kiểm tra kết quả và viết README.

| Phần việc | File thực hiện |
|---|---|
| Tạo task, quản lý state, `reset` / `step` / `verify`, solver tham chiếu | [submission/lab19/environment.py](submission/lab19/environment.py) |
| Thử lách verifier và các ca biên | [submission/lab19/redteam.py](submission/lab19/redteam.py) |
| Gọi model local, lưu output, chấm, loại trùng và audit | [submission/lab19/pipeline.py](submission/lab19/pipeline.py), [submission/run_lab.py](submission/run_lab.py) |
| Kiểm thử environment, verifier và pipeline | [submission/tests/test_lab19.py](submission/tests/test_lab19.py) |
| Chuẩn bị runtime/model local và tổng hợp báo cáo | [submission/scripts/](submission/scripts/), [submission/README.md](submission/README.md), [submission/reports/RESULTS.md](submission/reports/RESULTS.md) |

### Đóng góp cụ thể

Tôi chọn task xếp các buổi học vào phòng và khung giờ; mỗi buổi kéo dài đúng một khung giờ. Task được sinh từ một phương án khả thi giữ kín, sau đó dùng solver backtracking tham chiếu xác nhận có lời giải. Lời giải tham chiếu không được đưa vào prompt hoặc tính vào dataset do model sinh.

Verifier yêu cầu output là JSON đúng schema và kiểm tra: mỗi buổi được xếp đúng một lần; ID buổi, phòng và giờ tồn tại; buổi học và phòng đều rảnh; phòng nằm trong danh sách được phép và đủ sức chứa; không trùng phòng hoặc giáo viên cùng giờ. Thao tác không hợp lệ bị từ chối và không làm thay đổi state.

Tôi thực hiện 30 ca kiểm tra gồm các lịch hợp lệ và các cách thử lách. Ví dụ:

- JSON có hai key `schedule`: verifier trả **FAIL — `INVALID_JSON`**, lý do trùng key.
- Output tự thêm `"passed": true`: trả **FAIL — `OUTPUT_SCHEMA`**; kết quả chấm được quyết định bằng code.
- Hai buổi dùng cùng phòng, cùng giờ: trả **FAIL — `ROOM_CONFLICT`**.

Kết quả cả 30 ca đúng kỳ vọng, không có chấp nhận sai hoặc loại oan trong bộ ca đã thử. Tôi cũng tạo baseline minh họa chỉ kiểm tra output chứa key `schedule`; baseline này để lọt 23 ca sai và không được dùng lọc dataset. Verifier dùng thực tế đọc JSON chặt, từ chối key trùng và kiểm tra các ràng buộc. Bộ ca hiện tại chưa phát hiện lỗi cần vá ở verifier thực tế; kết quả này không chứng minh verifier không còn lỗ hổng.

Tôi sử dụng **Qwen2.5-0.5B-Instruct Q4_K_M**, chạy local bằng **llama.cpp b12939 trên CPU**, không dùng API trả phí. Hai pilot được chạy trước để chọn độ khó: mức 4 buổi học đạt 0/30 PASS; mức 2 buổi học đạt 3/30 PASS. Từ đó tôi chọn mức 2 buổi và tăng lên 8 lượt/task cho run chính, dùng dải seed 100–119 riêng với pilot. Quyết định được lưu trong [selection.json](submission/reports/selection.json) trước khi chạy run chính.

| Đợt chạy | Task | Lượt sinh | PASS trước loại trùng | Giữ sau lọc | Output FAIL | Mẫu trùng bị loại |
|---|---:|---:|---:|---:|---:|---:|
| Pilot 4 buổi học | 10 | 30 | 0 | 0 | 30 | 0 |
| Pilot 2 buổi học | 10 | 30 | 3 | 3 | 27 | 0 |
| Run chính: 2 buổi học | 20 | 160 | 10 | 7 | 150 | 3 |

Run chính dùng temperature 0.8, top_p 0.9 và max_tokens 384, đạt pass rate **10/160 = 6,25%**. Có 150 output FAIL và 3 lịch hợp lệ bị loại do trùng, nên file `rejected.jsonl` có **153 dòng**; file `accepted.jsonl` có **7 dòng**. Không có lỗi gọi model. Các lý do FAIL gồm sai số lượng buổi (89), giờ không phù hợp (27), phòng không được phép (15), JSON không hợp lệ (8), thiếu sức chứa (5), sai schema assignment (3), trùng buổi (1), sai schema output (1) và trùng giáo viên (1). Loại trùng theo task ID và lịch đã chuẩn hóa thứ tự buổi học.

Tôi lưu nguyên request/response và sampling seed từng lượt để chấm lại; giữ riêng số liệu pilot với run chính. Có dùng **Codex** hỗ trợ đọc đề, triển khai code, viết test và tổng hợp báo cáo; nội dung sử dụng AI cũng được ghi trong README. Số liệu báo cáo lấy từ output và log thực tế.

### Bằng chứng

Code và dữ liệu của lab nằm trong commit **`e161248`** (`upload lab day 19`). Các bằng chứng có thể mở trực tiếp:

- [Task](submission/data/main/tasks.jsonl), [output gốc của run chính](submission/data/main/raw.jsonl), [manifest cấu hình](submission/data/main/manifest.json) và [thống kê](submission/data/main/stats.json).
- [7 mẫu được giữ](submission/data/main/accepted.jsonl) và [153 mẫu bị loại kèm lý do](submission/data/main/rejected.jsonl).
- [Kết quả 30 ca thử verifier](submission/reports/redteam.json).
- [Log kiểm thử](submission/reports/validation.log), [kết quả 28 tests PASS](submission/reports/validation.json) và [audit run chính](submission/reports/audit-main.json).
- [Báo cáo chi tiết theo từng task và các output bị loại thực tế](submission/reports/RESULTS.md); [hash và nguồn model/runtime](submission/runtime.lock.json).

Từ thư mục gốc repository, người đọc có thể tính lại kết quả bằng output đã lưu, không cần mở server hoặc gọi model:

```powershell
python -X utf8 submission/run_lab.py filter --run main
python -X utf8 submission/run_lab.py audit --run main
python -X utf8 submission/run_lab.py self-check
```

Lệnh `filter` tính lại **160 lượt, 10 PASS, giữ 7 mẫu và loại 153 mẫu**. Lệnh `audit` kiểm tra lại 160 record và 7 mẫu giữ; kết quả đã kiểm là **PASS**, hash code khớp manifest. Bộ self-check đã chạy đạt **28 tests PASS**, gồm kiểm tra 300 task sinh ra đều có lời giải, các trường hợp biên, trạng thái sau thao tác sai, timeout, loại trùng và phát hiện sửa số liệu.

Giới hạn và phần chưa thực hiện: dataset chỉ có mẫu giữ từ **5/20 task**, với **2 lịch trả lời khác nhau** trong 7 mẫu, nên độ đa dạng còn thấp. Task chỉ có ràng buộc cứng và thời lượng một khung giờ; chưa xử lý ưu tiên mềm hoặc đánh giá lịch tối ưu. Trace lưu trong dataset là replay từ câu trả lời cuối của model, không phải lịch sử model gọi tool nhiều bước. Tôi chưa train model, chưa đánh giá trên dữ liệu thực và chưa kiểm chứng lập luận của model. Những giới hạn này cũng được ghi trong [README bài nộp](submission/README.md).
