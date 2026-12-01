# S2 · Kết quả CP3

## Dự đoán và matrix

Dự đoán 9 ô dùng 8 worker theo gợi ý của `check local` và được lưu tại commit `d681264` trước khi chạy matrix. Bản cuối có cùng checksum dự đoán với commit đó. [Dự đoán](predictions.yaml) · [Matrix](../../results/s2/matrix.json)

Matrix starter có 8/12 ô hợp lệ. Ba ô process lỗi vì lambda nằm trong `run_processes` không thể pickle. Demo spawn cũng tạo pool ở cấp module, khiến process con thử tạo pool khi import. Sau khi chuyển phần tạo pool của demo vào khối `__main__`, gửi hàm workload có thể pickle đến process và thêm giới hạn đồng thời cho async, demo chạy thành công và matrix đạt 12/12 ô. [Demo spawn](../../lab/s2/demo_spawn.py) · [Các executor](../../lab/s2/executors.py)

Speed-up bằng thời gian tuần tự chia cho thời gian của chế độ tương ứng. Chênh lệch bằng speed-up đo được trừ dự đoán.

| Workload | Chế độ | Dự đoán | Đo được | Chênh lệch | Thời gian (s) |
|---|---|---:|---:|---:|---:|
| W1 Python thuần | Threads | 0,95× | 1,08× | +0,13× | 2,177 |
| W1 Python thuần | Processes | 3,00× | 2,16× | −0,84× | 1,088 |
| W1 Python thuần | Async | 1,00× | 1,02× | +0,02× | 2,296 |
| W2 SHA-256 | Threads | 3,00× | 4,68× | +1,68× | 0,371 |
| W2 SHA-256 | Processes | 2,00× | 2,02× | +0,02× | 0,856 |
| W2 SHA-256 | Async | 1,00× | 1,00× | +0,00× | 1,728 |
| W3 IO nội bộ | Threads | 6,00× | 8,51× | +2,51× | 0,876 |
| W3 IO nội bộ | Processes | 4,00× | 4,94× | +0,94× | 1,508 |
| W3 IO nội bộ | Async | 7,00× | 8,70× | +1,70× | 0,857 |

Thời gian tuần tự lần lượt là 2,350 s (W1), 1,733 s (W2) và 7,452 s (W3). [Thời gian gốc](../../results/s2/matrix.json)

- **W1** giữ GIL trong vòng lặp Python. Threads và async đều gần 1×, phù hợp với việc các threads chia sẻ GIL và phần tính toán đồng bộ chiếm event loop. Processes đạt 2,16×, thấp hơn 3,00× dự đoán. Với 16 tác vụ, chi phí tạo pool `spawn`, chuyển tác vụ và chờ kết quả có thể ảnh hưởng đáng kể đến thời gian đo.
- **W2** nhả GIL khi hàm SHA-256 xử lý từng khối lớn trong C. Threads đạt 4,68×, cao hơn dự đoán 3,00×. Số đo phù hợp với việc nhiều thread cùng băm và có chi phí khởi tạo thấp hơn process pool. Processes và async sát dự đoán. Trong phép đo async của W2, hàm băm vẫn được gọi đồng bộ trên một event loop.
- **W3** chủ yếu chờ socket, nên cả ba chế độ chồng được thời gian chờ giữa các yêu cầu. Threads và async đều vượt dự đoán, với chênh lệch giữa hai chế độ chỉ khoảng 19 ms trong lượt này. Processes cũng vượt dự đoán nhưng thời gian vẫn cao hơn threads và async khoảng 0,63–0,65 s. Tỷ lệ lớn hơn 8× có thể xuất hiện vì thời gian trên từng yêu cầu, chi phí socket và lập lịch khác nhau giữa lượt tuần tự và lượt đồng thời. Async vẫn giới hạn 8 tác vụ đang chạy. [Workload](../../lab/s2/workloads.py) · [Cách đo](../../lab/s2/measure.py)

## Scaling W1 với processes và hệ số Amdahl

Phép đo scaling dùng thời gian **1 process** làm mẫu số của speed-up `S(n) = T(1)/T(n)`. Lượt tuần tự trong matrix là một phép đo riêng. [Đường scaling](../../results/s2/scale_w1_processes.json)

| Số process | Thời gian (s) | Speed-up | Hiệu suất `S(n)/n` |
|---:|---:|---:|---:|
| 1 | 2,648 | 1,00× | 100,0% |
| 2 | 2,020 | 1,31× | 65,5% |
| 4 | 1,234 | 2,15× | 53,6% |
| 8 | 1,174 | 2,26× | 28,2% |

Fit bình phương tối thiểu theo thời gian tương đối `T(n)/T(1) = s + (1 − s)/n` ở các điểm 2, 4 và 8 process cho **`s = 0,3624`**. Có thể tái tính bằng `x = 1 − 1/n`, `y = T(n)/T(1) − 1/n` và `s = Σ(xy)/Σ(x²)`. Hệ số hiệu dụng khoảng **36,2%** gộp phần tuần tự và chi phí của phép chạy, bao gồm tạo process và điều phối. Khi tăng từ 4 lên 8 process, thời gian chỉ giảm khoảng 0,060 s, trong khi hiệu suất giảm từ 53,6% xuống 28,2%. Fit dựa trên một lượt đo ở mỗi mức song song trên cùng laptop.


## CP4 · Shard và autoscale

### Chia kiện giữa các process

Khóa theo kho tạo nhóm lớn tới 2.761 kiện trong tập 6.000 kiện. Hash chuỗi mặc định của Python còn có thể khác nhau giữa các process spawn, trong khi mỗi process cần tính cùng một rank cho cùng mã kiện. Shard mới dùng toàn bộ mã kiện, băm bằng BLAKE2b 64 bit rồi lấy modulo số worker. Với 4 process, số kiện theo rank 0–3 là **1.525, 1.447, 1.481 và 1.547**. Cả 6.000 kiện được xử lý đúng một lần, không mất hoặc trùng. Imbalance bằng nhóm lớn nhất chia cho trung bình, `1.547 / 1.500 ≈ 1,03×`, đạt ngưỡng 1,25×. [Mã shard](../../lab/s2/shard.py) · [Kết quả shard](../../results/s2/shard.json)

### Policy CPU và policy hàng đợi

Cả hai replay dùng seed **1720**, cold start **0,217 s** từ CP2 và phục vụ cùng **1.766** tác vụ. Chi phí mô phỏng bằng worker-giây cộng 0,2 lần tổng số giây mà tác vụ chờ vượt SLO 2 giây. [Kết quả S1](../../results/s1.json) · [Cách mô phỏng](../../lab/s2/sim.py)

| Chỉ số | CPU | Queue |
|---|---:|---:|
| p95 thời gian chờ (s) | 140 | 1 |
| Tỷ lệ chờ quá 2 giây | 90,66% | 0,00% |
| Đỉnh hàng đợi (tác vụ) | 1.160 | 46 |
| Worker-giây | 223 | 345 |
| Số lần điều chỉnh quy mô | 0 | 10 |
| Chi phí mô phỏng | 23.460,2 | 345,0 |

Policy CPU giữ một worker vì mức sử dụng CPU của worker IO-bound trong mô phỏng đạt tối đa 15%, thấp hơn mục tiêu 60%. Hàng đợi dồn lên 1.160 tác vụ và mô phỏng chạy tổng cộng 223 giây để xử lý hết. [Replay CPU](../../results/s2/autoscale_cpu_sim.json)

Policy queue dùng biến thiên hàng đợi giữa hai lần ra quyết định để ước lượng tốc độ đến và dự báo backlog tại thời điểm worker mới sẵn sàng. Worker Ready góp công suất hiện tại, còn worker đang khởi động chỉ được tính trong tổng số worker đã yêu cầu. Policy giữ công suất khi còn hàng đợi và giảm một worker mỗi lần ra quyết định sau khi hàng đợi rỗng ít nhất hai chu kỳ hoặc một cold start, lấy khoảng dài hơn. [Mã policy](../../lab/s2/policy.py)

Policy queue dùng thêm **122 worker-giây**, giảm p95 chờ **139 giây** và giảm **98,53%** chi phí theo công thức của lab trên trace này. Không có tác vụ nào chờ quá SLO, nên chi phí queue bằng worker-giây. Kiểm tra thêm 90 tổ hợp từ 30 seed và cold start 10/20/40 giây cho thấy chi phí queue thấp hơn CPU trong cả 90 trường hợp. Tỷ lệ chi phí queue/CPU có trung vị 8,57% và cao nhất 35,29%. Các kết quả này lấy từ replay theo bước một giây. [Replay queue](../../results/s2/autoscale_queue_sim.json) · [Kết quả S2 đã export](../../results/s2.json)
