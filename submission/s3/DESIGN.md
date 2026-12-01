# ParcelFlow · Gợi ý làn phân loại kiện hàng

## 1. Ứng dụng, tải và SLO

Nhân viên vận hành dùng kết quả từ camera để đưa kiện vào một trong 10 làn. Trạm gửi một ảnh và mã lần quét. Gateway kiểm tra ảnh, chuẩn hóa crop 64×64 và gọi ResNet-18. Trạm nhận làn gợi ý cùng độ tin cậy. Với ảnh lỗi, kết quả quá hạn hoặc độ tin cậy thấp, trạm chuyển kiện sang làn kiểm thủ công.

Mốc thử nghiệm là **một trạm**. Thiết kế mở rộng lên **100 trạm**, mỗi trạm có thể gửi 6 ảnh/s khi kiện dồn vào băng chuyền. Lưu lượng đỉnh là **600 ảnh/s**, mỗi request mang một ảnh. Giả định trung bình 360 ảnh/s trong cửa sổ cao điểm 8 giờ và 45 ảnh/s trong 16 giờ còn lại. Trung bình ngày là 150 ảnh/s, nên đỉnh gấp 4 lần trung bình. Các giá trị này dùng làm kịch bản sizing cho trạm vận hành cùng vùng, cần kiểm lại bằng log camera.

SLO là **p95 ≤ 200 ms** từ khi trạm gửi ảnh đến khi nhận kết quả. Ngân sách ban đầu gồm 45 ms cho gateway, 100 ms cho inference và hàng đợi, 40 ms cho mạng và phản hồi, 15 ms dự phòng. Hệ thống đo p95 đầu cuối trực tiếp và theo dõi tỷ lệ từ chối hoặc chuyển kiểm thủ công riêng để thấy tác động khi quá tải.

## 2. Nút thắt và bằng chứng

- **CPU** ở khâu giải mã ảnh, kiểm tra và resize. S2 cho thấy với W1 Python thuần, processes đạt 2,16×, threads đạt 1,08×. Gateway dùng thư viện xử lý ảnh native và scale nhiều pod theo số tác vụ tiền xử lý đang chạy. Công suất gateway vẫn là giả định cần đo với ảnh JPEG thật. [Matrix S2](../../results/s2/matrix.json)
- **GPU** ở forward theo batch. S1 đo ResNet-18 batch 32 đạt **1.832,69 ảnh/s**, p95 **10,41 ms/batch** và cold start **0,217 s** trên RTX 3050 Ti. Bài test dùng CIFAR-10, nên các số này phản ánh pipeline benchmark. Độ chính xác phân làn sẽ được kiểm bằng ảnh kiện có nhãn tại kho. [Export S1](../../results/s1.json)
- **IO** ở nhận ảnh và chờ GPU trả kết quả. Trong replay S2, p95 chờ giảm từ **140 s** xuống **1 s** khi dùng queue thay CPU. Replay có tải và đơn vị thời gian riêng. Kết quả đó là căn cứ chọn tín hiệu hàng đợi, còn SLO 200 ms của ParcelFlow cần test đầu cuối. [Export S2](../../results/s2.json)

## 3. Sizing

Dùng `replicas = ceil(λ × share / (X × ρ))` và Little `L = λ × share × W`, với `W` là thời gian **trung bình** ở từng tầng. Cả hai tầng nhận toàn bộ 600 request/s ở đỉnh.

| Tầng | X mỗi replica | ρ | Replica tối thiểu / đỉnh | W trung bình | L ở đỉnh | Cold start giả định | λ × T_cold |
|---|---:|---:|---:|---:|---:|---:|---:|
| Gateway CPU | 250 req/s | 0,70 | 2 / 4 | 25 ms | 15 | 5 s | 3.000 |
| Inference L4 | 700 req/s | 0,60 | 1 / 2 | 50 ms | 30 | 20 s | 12.000 |

- **Gateway** cần `ceil(600 / 175) = 4` pod. Hai pod ngoài cao điểm để gateway còn một pod phục vụ khi có pod mất Ready.
- **Inference** cần `ceil(600 / 420) = 2` GPU. Giả định mỗi L4 giữ được 700 req/s, lấy khoảng 40% throughput S1 rồi làm tròn xuống theo 100 để chừa chi phí RPC, batch chưa đầy và xử lý ảnh. Cần xác nhận bằng load test trên L4 ở 600 req/s, với ảnh thật, batch timeout và ngưỡng p95 đã đặt.
- **Cold start** 20 s là ngân sách giả định từ lúc tạo pod đến lúc model Ready trên node đã cấp. Khi phải tạo node GPU, cần đo thêm thời gian cấp node. Nếu chỉ có một GPU Ready ở đỉnh, công suất mục tiêu là 420 req/s và phần dồn thêm là `(600 − 420) × 20 = 3.600` request. Chờ đến lúc đó sẽ vượt SLO, nên giữ trước hai GPU Ready trong cửa sổ cao điểm và chuyển kiện quá hạn sang làn thủ công.

## 4. Kiến trúc và tín hiệu scale

```mermaid
flowchart LR
  C["Camera tại trạm"] --> G["Gateway CPU Deployment"]
  G -->|"Ảnh hợp lệ + hạn xử lý"| S["Headless Service / EndpointSlice"]
  S --> I["GPU Deployment: hàng đợi giới hạn → batch ≤32 → ResNet-18"]
  I -->|"Gợi ý làn và độ tin cậy"| G
  G -->|"Làn gợi ý hoặc kiểm thủ công"| C
  I -. "queue_depth theo pod" .-> H["HPA / Custom Metrics API"]
  H -. "số replica" .-> I
```

Gateway ưu tiên pod Ready có ít request đang xử lý, theo EndpointSlice. Mỗi pod GPU giữ tối đa 32 yêu cầu chờ, tạo batch đến 32 ảnh và chờ gom batch tối đa 10 ms. Yêu cầu chờ quá 40 ms hết hạn. Trạm ghép phản hồi theo mã lần quét để kết quả trễ hoặc trùng không kích hoạt nhầm làn.

Gateway scale theo concurrency của riêng bước tiền xử lý. GPU scale theo `parcelflow_queue_depth`, HPA dùng mục tiêu trung bình 12 tác vụ chờ mỗi pod, với khoảng 1–4 pod. CPU utilization hữu ích để chẩn đoán, còn queue phản ánh trực tiếp phần việc đang chờ GPU. Vận hành tăng floor lên 2 GPU và kiểm tra readiness trước đầu ca. HPA xử lý tải ngoài dự kiến, với cửa sổ ổn định scale-down 180 s. Prometheus Adapter cần đưa metric theo pod vào Custom Metrics API. [Kubernetes HPA](https://kubernetes.io/docs/tasks/run-application/horizontal-pod-autoscale-walkthrough/#autoscaling-on-multiple-metrics-and-custom-metrics)

Ở mức 3× đỉnh, cần 5 GPU theo công thức và 11 gateway. Với giới hạn hiện tại 4 GPU, hệ thống sẽ giới hạn lượng ảnh nhận theo từng trạm, trả tín hiệu quá tải và chuyển phần còn lại sang làn kiểm thủ công đến khi có thêm quota.

## 5. GPU và quota

Chọn **NVIDIA L4 24 GiB**, mỗi pod dành riêng một GPU trên node GKE Standard `g2-standard-4` tại vùng triển khai gần kho. Mức sử dụng dự kiến là 1 GPU ngoài cao điểm và 2 GPU khi mở ca, giới hạn HPA là 4 GPU. Dành quota tối đa 5 GPU cho node pool phục vụ, gồm một GPU dự phòng để rollout với `maxSurge: 1`. Dùng GPU riêng để giảm biến động độ trễ do tranh chấp. Tác vụ huấn luyện của đội khác dùng pool riêng và quota Kueue riêng nếu cùng cụm. [Cấu hình G2](https://docs.cloud.google.com/compute/docs/accelerator-optimized-machines#g2-vms) · [GPU trên GKE](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/gpus)

## 6. Manifest inference

- [Deployment và PDB](manifests/inference-deployment.yaml) xin đúng một GPU mỗi pod. Startup và readiness gọi `/readyz`, endpoint phải trả HTTP 503 cho đến khi đã kiểm checksum, load trọng số lên GPU và chạy warm-up thành công. `/livez` chỉ kiểm khả năng tiến triển của tiến trình.
- [Headless Service](manifests/inference-service.yaml) cung cấp endpoint cho gateway và giữ điều kiện Ready.
- [HPA](manifests/inference-hpa.yaml) trỏ cùng Deployment và nhận metric hàng đợi qua Custom Metrics API.

Container image trong manifest là tên mẫu. Khi triển khai, cần build image kèm trọng số đã duyệt và các endpoint trên, tham chiếu image digest, cài nguồn metric và cấu hình node pool L4. [Kubernetes probes](https://kubernetes.io/docs/concepts/workloads/pods/probes/)

## 7. Phát hiện lỗi và xử lý

| Tình huống | Phát hiện | Phản ứng |
|---|---|---|
| Camera một trạm bị mờ hoặc cháy sáng | Trên 2% ảnh lỗi trong 5 phút theo trạm | Yêu cầu chụp lại một lần. Ảnh vẫn lỗi thì dùng làn thủ công và báo trạm. |
| Nhiều trạm xả kiện đồng thời | Tuổi yêu cầu chờ vượt 40 ms hoặc tỷ lệ từ chối tăng | Bỏ yêu cầu đã quá hạn, đưa kiện sang kiểm thủ công, tăng replica khi còn quota. |
| Model mới lỗi checksum hoặc warm-up CUDA | Thiếu pod Ready, log lỗi warm-up hoặc `model_load_failure` | Giữ pod bản cũ phục vụ, dừng rollout và quay về image/model digest trước. |
| Thay đổi bao bì làm phân loại nhầm | Tỷ lệ confidence dưới 0,8 tăng gấp đôi hoặc audit thấy nhầm làn trên 1% | Chuyển nhóm ảnh lỗi sang kiểm thủ công, lấy mẫu gán nhãn và rollback nếu phát hiện lỗi theo phiên bản. |

## 8. Chi phí và phương án rẻ hơn

Giá tham chiếu on-demand của `g2-standard-4` tại Iowa là **0,706832276 USD/giờ** cho một VM có một L4. Dự toán tính riêng node inference, gồm GPU và VM host, ngoài ra còn có chi phí gateway, mạng, đĩa và vận hành cụm. [Bảng giá Google Cloud](https://cloud.google.com/products/compute/pricing/accelerator-optimized?hl=en)

| Kịch bản | GPU-giờ/ngày | Chi phí inference/ngày |
|---|---:|---:|
| 1 GPU cả ngày | 24 | 16,96 USD |
| 2 GPU cả ngày ở peak | 48 | 33,93 USD |
| 1 GPU nền và GPU thứ hai trong cửa sổ 8 giờ, gồm prewarm | 32 | 22,62 USD |

Ngày giả định có `150 × 86.400 = 12.960.000` request. Cấu hình theo ca tốn khoảng **0,001745 USD/1.000 request** tiền node inference. Chi phí thực tế tăng nếu HPA cấp thêm GPU hoặc node giữ lâu sau khi pod giảm.

Phương án rẻ hơn là dùng mã vạch đọc được và đã đối chiếu với bảng tuyến để quyết định sớm ở gateway. Một GPU đủ công suất mục tiêu nếu ít nhất `1 − 420/600 = 30%` ảnh đi qua nhánh mã vạch. Với giả định 40%, đỉnh GPU giảm xuống 360 req/s, dùng 24 GPU-giờ/ngày và tốn khoảng **0,001309 USD/1.000 request** đầu vào, tiết kiệm 25% tiền node inference. Cần đo tỷ lệ đọc được trong giờ cao điểm, bổ sung kiểm tra sai tuyến và quay về lịch hai GPU khi tỷ lệ đi sớm dưới 30%.
