# Báo cáo cá nhân · Lab 17

## 1. Thông tin học viên

- Họ và tên: Khương Hoàng Nguyên
- MSSV: 2A202603987
- Repo bài nộp trên GitHub. [Repo cá nhân](https://github.com/NguyenGL03/K5-L3L4-Track2-Day17-KhuongHoangNguyen-2A202603987-GPU-Platform)
- Môi trường S1 và laptop S2: Windows 11, Python 3.13.17 trong `.venv`. S1 dùng RTX 3050 Ti Laptop GPU, PyTorch 2.11.0 và CUDA 12.8. [GPU](../../results/env.json) · [Laptop](../../results/local.json)
- Nguồn S1: benchmark ResNet-18 chạy trực tiếp trên GPU của laptop. [Baseline](../../results/s1/bench_baseline.json)

## 2. Tóm tắt cách làm

CP1 xác nhận PyTorch nhận GPU và laptop chạy được `spawn` cùng server IO cục bộ. Ở CP2, phần truyền dữ liệu và tính toán chiếm phần lớn thời gian mỗi bước train theo profile baseline. Ba lượt benchmark lần lượt thử fused SGD, tăng batch inference lên 32 và tăng số worker lên 2. Fused SGD cho mức tăng tốc train lớn nhất, còn hai worker làm hiệu năng giảm và được đưa về 0.

Kết quả `infer_b32` cung cấp cold start cho mô phỏng autoscale và throughput trên mỗi GPU cho bài thiết kế. Ở CP3, matrix chạy đủ 12 ô sau khi sửa spawn, process pool và async. Đường scaling W1 được dùng để fit Amdahl. Ở CP4, shard theo mã kiện đầy đủ và hai policy autoscale được kiểm tra trên laptop. CP5 dùng các số đo này để chọn tín hiệu scale, ước lượng công suất và phân tích cold start cho ParcelFlow. [Kết quả S1](../../results/s1.json) · [Kết quả S2](../../results/s2.json) · [Thiết kế ParcelFlow](../../submission/s3/DESIGN.md)

## 3. Kết quả và bằng chứng

### S1 — GPU

Profile baseline cho thấy trung vị mỗi bước train chờ dữ liệu 4,73 ms và dành 17,10 ms để truyền dữ liệu lên GPU và tính toán. Fused SGD nâng tốc độ train từ 755,87 lên 906,89 ảnh/s. Cả ba lượt thử đạt 100% độ khớp với tham chiếu FP32 trên trọng số của từng lượt. Lượt hai worker có cold start 8,898 s, so với 0,217 s ở cấu hình cùng batch inference 32 và không dùng worker. [Stack GPU](../../submission/s1/STACK.md) · [Phân tích các lượt thử](../../submission/s1/OPTIMISE.md)

- Bằng chứng baseline và profile. [Benchmark](../../results/s1/bench_baseline.json) · [Profile](../../results/s1/profile_baseline_summary.json)
- Benchmark theo thứ tự chạy. [`sgd_fused`](../../results/s1/bench_sgd_fused.json) · [`infer_b32`](../../results/s1/bench_infer_b32.json) · [`workers2`](../../results/s1/bench_workers2.json)
- Export `infer_b32` cho CP4/CP5. Throughput 1.832,69 ảnh/s là cao nhất trong ba lượt đã sửa. Batch inference là 32, p95 là 10,41 ms/batch và cold start là 0,217 s. [Dữ liệu S1](../../results/s1.json)

### S2 — Cụm worker

Dự đoán cho 8 worker được lưu tại commit `d681264` trước khi chạy matrix. Demo spawn chạy thành công sau khi chuyển phần tạo pool vào khối `__main__`. Matrix cuối đạt 12/12 ô. Chế độ nhanh nhất của W1, W2 và W3 lần lượt là processes (2,16×), threads (4,68×) và async (8,70×). Fit scaling W1 với 1/2/4/8 process cho `s = 0,3624`. [Dự đoán ban đầu](../../submission/s2/predictions.yaml) · [Matrix](../../results/s2/matrix.json) · [Scaling](../../results/s2/scale_w1_processes.json) · [Phân tích](../../submission/s2/FINDINGS.md)

Shard xử lý đúng một lần cả 6.000 kiện với imbalance 1,03×. Trên cùng trace và cold start 0,217 s, policy queue giảm p95 chờ từ 140 xuống 1 s, tăng mức sử dụng từ 223 lên 345 worker-giây và giảm chi phí mô phỏng từ 23.460,2 xuống 345,0. [Shard](../../results/s2/shard.json) · [Replay CPU](../../results/s2/autoscale_cpu_sim.json) · [Replay queue](../../results/s2/autoscale_queue_sim.json) · [Dữ liệu S2](../../results/s2.json)

### S3 — Thiết kế scale

ParcelFlow gợi ý làn phân loại từ ảnh kiện hàng. Thiết kế giả định 100 trạm, đỉnh 600 ảnh/s và SLO p95 200 ms. Sizing ở đỉnh là 4 replica gateway và 2 replica GPU L4. Lịch cấp thêm GPU trong 8 giờ cho 32 GPU-giờ/ngày, ước tính 22,62 USD/ngày cho node inference. [Tám câu hỏi thiết kế](../../submission/s3/DESIGN.md) · [Sizing YAML](../../submission/s3/design.yaml)

Manifest inference. [Deployment và PDB](../../submission/s3/manifests/inference-deployment.yaml) · [Service](../../submission/s3/manifests/inference-service.yaml) · [HPA](../../submission/s3/manifests/inference-hpa.yaml)

## 4. Quyết định kỹ thuật

ParcelFlow scale GPU theo hàng đợi vì replay S2 cho thấy tín hiệu này phản ứng rõ hơn với tải IO-bound. Tại đỉnh, một GPU có công suất mục tiêu `700 × 0,60 = 420 ảnh/s`. Hai GPU đủ cho 600 ảnh/s. Nếu công suất thực tế chỉ là 450 ảnh/s mỗi L4, công suất mục tiêu giảm xuống 270 ảnh/s và đỉnh cần `ceil(600/270) = 3` GPU. Công suất L4 và cold start 20 s là giả định cần kiểm chứng bằng tải kho thực. [S2](../../results/s2.json) · [Sizing](../../submission/s3/DESIGN.md#3-sizing)

## 5. Khó khăn và cách xử lý

Ở S1, hai worker làm cold start tăng lên 8,898 s và giảm throughput inference xuống 205,90 ảnh/s. Cấu hình export đưa số worker về 0. Ở S2, lambda cục bộ gây lỗi pickle và demo tạo pool khi process con import module. Sau khi sửa, demo chạy được và matrix đạt 12/12. [S1](../../submission/s1/OPTIMISE.md) · [S2](../../submission/s2/FINDINGS.md)

## 6. Tự đánh giá

- **CP1** đạt kiểm tra môi trường GPU, Python, `spawn` và IO. [GPU](../../results/env.json) · [Laptop](../../results/local.json)
- **CP2** có đủ bằng chứng theo `run.py status`. Ba lượt thử chạy trên GPU, đạt 100% độ khớp với tham chiếu FP32 và nằm trong ngưỡng loss của bộ chấm. Lượt train nhanh nhất tăng khoảng 20% so với baseline. Lượt inference nhanh nhất trong ba cấu hình thử đạt 0,94× baseline, nên kết quả hiện tại mới cho thấy cải thiện tốc độ train. Mỗi cấu hình được đo một lần trên cùng một laptop. [Phân tích benchmark](../../submission/s1/OPTIMISE.md)
- **CP3** đạt 12/12 ô matrix và có đủ bốn điểm scaling. Với W1, tăng từ 4 lên 8 process chỉ giảm khoảng 60 ms trong lượt đo, nên phần chi phí tuần tự và điều phối vẫn đáng kể. [Matrix](../../results/s2/matrix.json) · [Scaling](../../results/s2/scale_w1_processes.json)
- **CP4** đạt yêu cầu chia kiện và có đủ hai replay. Phần script S2 công khai đạt 30/30. Kết quả autoscale ghi nhận chi phí và thời gian chờ trong mô phỏng một giây mỗi bước. [Kết quả S2](../../results/s2.json)
- **CP5** đạt 19/19 kiểm tra nhất quán. Ba manifest được đối chiếu với schema Kubernetes 1.32.3. Thiết kế dùng giả định công suất L4, lưu lượng và chi phí để sizing trước khi kiểm thử đầu cuối. [Thiết kế](../../submission/s3/DESIGN.md)

`run.py status` đánh dấu đủ 14/14 mục. Tự chấm công khai đạt **61/67 điểm script**. Phần S1 có throughput inference 0,94× baseline và còn dưới ngưỡng tăng tốc tạm thời. Điểm chính thức còn phụ thuộc lượt chấm và vấn đáp của TA. [Tự chấm](../../results/score_public.json) · [Rubric](../../RUBRIC.md)

## 7. Tài liệu tham khảo

- Bản lưu dữ liệu gốc dùng để chuẩn bị tập benchmark. [CIFAR-10 trên Zenodo](https://zenodo.org/records/10089977)
- Tương thích cubin, PTX và driver dùng trong phân tích stack. [NVIDIA CUDA Compatibility](https://docs.nvidia.com/deploy/cuda-compatibility/) · [Hopper Compatibility Guide](https://docs.nvidia.com/cuda/hopper-compatibility-guide/)
- Thiết kế autoscale, startup và readiness. [Kubernetes HPA](https://kubernetes.io/docs/tasks/run-application/horizontal-pod-autoscale-walkthrough/) · [Kubernetes probes](https://kubernetes.io/docs/concepts/workloads/pods/probes/)
- Cấu hình L4 và giá node on-demand. [Máy G2](https://docs.cloud.google.com/compute/docs/accelerator-optimized-machines) · [Bảng giá Google Cloud](https://cloud.google.com/products/compute/pricing/accelerator-optimized?hl=en)
