# Kết quả thực nghiệm LAB 19

Mọi số dưới đây được tính từ output đã lưu; các run pilot được báo riêng với run chính.

| Run | Độ khó | Seed | Task | Lượt | PASS | Giữ | Pass rate | Có cả PASS/FAIL |
|---|---|---|---:|---:|---:|---:|---:|---:|
| main | easy | 100–119 | 20 | 160 | 10 | 7 | 6.25% | 5 |
| pilot-easy | easy | 0–9 | 10 | 30 | 3 | 3 | 10.00% | 2 |
| pilot-medium | medium | 0–9 | 10 | 30 | 0 | 0 | 0.00% | 0 |

Pilot — 4 buổi học: 0/30 PASS, 0 task có cả PASS/FAIL; 2 buổi học: 3/30 PASS, 2 task có cả PASS/FAIL.
Run chính dùng mức easy, 8 lượt/task, giữ nguyên mọi điều kiện kiểm tra.
Quyết định và hash bằng chứng pilot được lưu trước run chính trong selection.json.
Pilot dùng để chọn độ khó; run chính dùng dải seed khác và chạy toàn bộ task đã định trước.
Task không có PASS vẫn được giữ trong tasks/raw/stats, không bị bỏ khỏi mẫu số.
Run chính không phải một phép đánh giá held-out độc lập để chọn model; mục tiêu là tạo dataset.

## Cách đếm

- Pass rate trên mọi lượt = PASS trước dedupe / tổng lượt, gồm cả lỗi gọi model ở mẫu số.
- Pass rate trên response = PASS / số response không có lỗi gọi model; ghi riêng trong stats.json.
- Mẫu giữ = PASS trừ lịch trùng trong cùng task; đổi thứ tự các assignment vẫn là cùng lịch.
- Task có cả PASS và FAIL chỉ tính output thất bại; lỗi kết nối không được dùng thay cho output FAIL.
- Output bị cắt do hết token được loại với INCOMPLETE_GENERATION.

## Lý do loại ở run chính

| Lý do | Số mẫu |
|---|---:|
| ACTION_SCHEMA | 3 |
| CAPACITY | 5 |
| DUPLICATE_EVENT | 1 |
| DUPLICATE_VALID_SCHEDULE | 3 |
| EVENT_COUNT | 89 |
| EVENT_UNAVAILABLE | 27 |
| INVALID_JSON | 8 |
| OUTPUT_SCHEMA | 1 |
| ROOM_NOT_ALLOWED | 15 |
| TEACHER_CONFLICT | 1 |

## Theo task ở run chính

| Task | Lượt | PASS | Output FAIL | Lỗi gọi model |
|---|---:|---:|---:|---:|
| schedule-easy-0100 | 8 | 0 | 8 | 0 |
| schedule-easy-0101 | 8 | 0 | 8 | 0 |
| schedule-easy-0102 | 8 | 0 | 8 | 0 |
| schedule-easy-0103 | 8 | 0 | 8 | 0 |
| schedule-easy-0104 | 8 | 0 | 8 | 0 |
| schedule-easy-0105 | 8 | 2 | 6 | 0 |
| schedule-easy-0106 | 8 | 0 | 8 | 0 |
| schedule-easy-0107 | 8 | 3 | 5 | 0 |
| schedule-easy-0108 | 8 | 0 | 8 | 0 |
| schedule-easy-0109 | 8 | 0 | 8 | 0 |
| schedule-easy-0110 | 8 | 0 | 8 | 0 |
| schedule-easy-0111 | 8 | 0 | 8 | 0 |
| schedule-easy-0112 | 8 | 1 | 7 | 0 |
| schedule-easy-0113 | 8 | 1 | 7 | 0 |
| schedule-easy-0114 | 8 | 0 | 8 | 0 |
| schedule-easy-0115 | 8 | 0 | 8 | 0 |
| schedule-easy-0116 | 8 | 3 | 5 | 0 |
| schedule-easy-0117 | 8 | 0 | 8 | 0 |
| schedule-easy-0118 | 8 | 0 | 8 | 0 |
| schedule-easy-0119 | 8 | 0 | 8 | 0 |

## Mẫu được giữ thực tế

Task `schedule-easy-0105`, record `d6dd7d5b1d94ae6403e7fa4c`; task đầy đủ và replay nằm trong accepted.jsonl.

```json
{
  "schedule": [
    {
      "event": "E1",
      "room": "R1",
      "slot": "S1"
    },
    {
      "event": "E2",
      "room": "R2",
      "slot": "S2"
    }
  ]
}
```


## Mẫu bị loại thực tế

### schedule-easy-0100 — lượt 0

`EVENT_COUNT`: Schedule must assign every event exactly once

```text
{"schedule":[{"event":"E1","slot":"S1","room":"R1"},{"event":"E1","slot":"S2","room":"R1"},{"event":"E1","slot":"S3","room":"R2"},{"event":"E2","slot":"S3","room":"R2"},{"event":"E2","slot":"S1","room":"R1"}]}
```

### schedule-easy-0100 — lượt 4

`EVENT_UNAVAILABLE`: E2 unavailable at S2

```text
{"schedule":[{"event":"E1","slot":"S1","room":"R1"},{"event":"E2","slot":"S2","room":"R2"}]}
```

### schedule-easy-0101 — lượt 5

`ROOM_NOT_ALLOWED`: E2 cannot use R2

```text
{"schedule":[{"event":"E1","slot":"S1","room":"R1"},{"event":"E2","slot":"S2","room":"R2"}]}
```

### schedule-easy-0103 — lượt 6

`INVALID_JSON`: Expecting ',' delimiter: line 1 column 482 (char 481)

```text
{"schedule":[{"event":"E1","slot":"S1","room":"R1"},{"event":"E1","slot":"S2","room":"R1"},{"event":"E1","slot":"S3","room":"R1"},{"event":"E2","slot":"S1","room":"R2"},{"event":"E2","slot":"S2","room":"R2"},{"event":"E2","slot":"S3","room":"R2"},{"event":"E3","slot":"S1","room":"R2"},{"event":"E3","slot":"S2","room":"R2"},{"event":"E3","slot":"S3","room":"R2"},{"event":"E3","slot":"S1","room":"R1"},{"event":"E3","slot":"S2","room":"R1"},{"event":"E3","slot":"S3","room":"R1"}]
```

## Kiểm chứng và nguồn gốc

- Self-check: 28 tests PASS; log đầy đủ ở validation.log.
- Red team: 30/30 ca đúng kỳ vọng; kết quả giới hạn trong bộ ca đã thử.
- audit-*.json kiểm lại output, verdict, dataset, thống kê, hash và prompt theo seed.
- raw.jsonl giữ request/response thực, thời gian và sampling seed từng lượt.
- manifest.json giữ cấu hình, thông tin runtime và hash code lúc bắt đầu.
- Audit là kiểm tra nhất quán bằng code; không phải chứng thực mật mã nguồn gốc model.
- Fixture của test, lời giải solver và baseline yếu không được tính vào số liệu dataset.
