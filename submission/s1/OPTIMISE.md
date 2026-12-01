# CP2 · Tối ưu pipeline ResNet-18

## Baseline và nút thắt

Benchmark train một epoch trên 10.000 ảnh và đo inference trên 2.000 ảnh. Baseline dùng batch 16 cho cả hai pha và `NUM_WORKERS=0`. Baseline và profile được chạy trên RTX 3050 Ti trước khi sửa pipeline. [Benchmark baseline](../../results/s1/bench_baseline.json) · [Profile baseline](../../results/s1/profile_baseline_summary.json)

Profile train ghi trung vị **4,73 ms chờ batch** và **17,10 ms truyền dữ liệu CPU→GPU cộng với tính toán** mỗi bước. Nhóm thứ hai chiếm khoảng 78% tổng hai trung vị. Trace ghi các sự kiện `aten::convolution_backward` và `Optimizer.step#SGD.step`, nên giả thuyết đầu tiên tập trung vào chi phí cập nhật SGD. Profile gộp truyền và tính trong cùng một khoảng đo, nên hai chi phí này chưa có số tách riêng. [Cách thu profile](../../lab/s1/bench.py#L161-L197)

## Kết quả theo thứ tự chạy

Mỗi tag thêm một thay đổi so với tag ngay trước. Batch train giữ ở 16. Inference ảnh/s được tính từ cả lượt đo, gồm lấy batch và chuyển dữ liệu. Đồng hồ p95 tính theo batch và bắt đầu sau khi chuyển dữ liệu lên GPU. Cold start đi từ khởi tạo model và nạp trọng số vào model đến khi batch đầu tiên chạy xong. [Cách đo](../../lab/s1/bench.py#L103-L139)

| Tag | Thay đổi | Train (ảnh/s) | Loss cuối epoch | Infer (ảnh/s) | p95 (ms/batch) | Cold start (s) | Khớp FP32 |
|---|---|---:|---:|---:|---:|---:|---:|
| [baseline](../../results/s1/bench_baseline.json) | Cấu hình ban đầu | 755,87 | 1,8040 | 1.947,86 | 4,91 | 0,224 | 100% |
| [sgd_fused](../../results/s1/bench_sgd_fused.json) | Thêm `fused=True` cho SGD | 906,89 | 1,8193 | 1.604,11 | 9,14 | 0,204 | 100% |
| [infer_b32](../../results/s1/bench_infer_b32.json) | `INFER_BATCH` từ 16 lên 32 | 883,35 | 1,8519 | 1.832,69 | 10,41 | 0,217 | 100% |
| [workers2](../../results/s1/bench_workers2.json) | `NUM_WORKERS` từ 0 lên 2 | 545,38 | 1,9274 | 205,90 | 46,40 | 8,898 | 100% |

Cả ba lượt thử chạy trên CUDA và vượt ngưỡng khớp dự đoán 98%. Benchmark so từng lượt với tham chiếu FP32 dùng cùng trọng số checkpoint của lượt đó. `loss_tail_mean` là loss trung bình của 20% bước cuối epoch. Cả ba lượt nằm dưới trần của bộ chấm, bằng 1,15 lần loss baseline, xấp xỉ 2,0745. Mỗi cấu hình có một lần đo. [Tham chiếu FP32](../../lab/s1/bench.py#L65-L80) · [Ngưỡng loss](../../grader/evaluate.py#L20-L38)

### `sgd_fused` · Chi phí cập nhật trọng số

Giả thuyết là gộp các phép cập nhật giúp giảm chi phí thực thi bước SGD. Với `fused=True`, train tăng từ 755,87 lên 906,89 ảnh/s (+20,0%) và thời gian epoch giảm từ 13,23 xuống 11,03 giây. Thay đổi nằm ở optimizer dùng khi train, nên chênh lệch inference giữa hai lượt cần phép đo lặp lại trước khi quy nguyên nhân. [PyTorch SGD](https://docs.pytorch.org/docs/2.11/generated/torch.optim.SGD.html)

### `infer_b32` · Throughput và độ trễ theo batch

Giả thuyết là chạy nhiều ảnh trong một lần forward giúp phân bổ chi phí theo batch trên nhiều ảnh hơn. Khi tăng batch inference từ 16 lên 32, throughput inference tăng từ 1.604,11 lên 1.832,69 ảnh/s (+14,3%) so với `sgd_fused`. p95 theo batch tăng từ 9,14 lên 10,41 ms. Baseline vẫn cho throughput inference cao nhất và p95 thấp nhất trong bốn lượt.

### `workers2` · Thử nghiệm kém hiệu quả

Giả thuyết là hai worker có thể chuẩn bị batch song song, giảm thời gian GPU chờ dữ liệu. So với `infer_b32`, train giảm từ 883,35 xuống 545,38 ảnh/s (−38,3%) và inference giảm từ 1.832,69 xuống 205,90 ảnh/s (−88,8%). Cold start tăng từ 0,217 lên 8,898 giây. Trên Windows, `spawn` khởi tạo interpreter mới và gửi dataset cho worker qua pickle. Benchmark tạo iterator mới cho lượt inference tính giờ, nên chi phí khởi tạo worker có thể góp vào cả cold start lẫn throughput. Đây là cách giải thích phù hợp với số đo hiện có. Pipeline được đưa về `NUM_WORKERS=0` sau phép thử. [Cơ chế DataLoader trên Windows](https://docs.pytorch.org/docs/2.11/data.html#platform-specific-behaviors)

## Lượt xuất cho các checkpoint sau

Chọn `infer_b32` vì đây là lượt thử hợp lệ có throughput inference cao nhất trong ba cấu hình đã thay đổi, đồng thời train nhanh hơn baseline khoảng 17%. Throughput inference của lượt chọn bằng 0,94× baseline. Pipeline hiện tại khớp hash `3120e35d775b4403` trong benchmark của lượt này. CLI export `X_gpu = 1.832,69 ảnh/s`, batch 32, p95 `10,41 ms/batch` và `T_cold = 0,217 s` để làm đầu vào cho CP4/CP5. [Pipeline](../../lab/s1/pipeline.py) · [Kết quả export](../../results/s1.json)
