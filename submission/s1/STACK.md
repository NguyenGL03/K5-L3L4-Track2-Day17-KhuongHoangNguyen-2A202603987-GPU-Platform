# CP2 · Stack GPU

CP2 chạy trên Windows 11 với Python 3.13.17 trong `.venv`. PyTorch nhận thiết bị CUDA và benchmark xác nhận cả train lẫn inference chạy trên GPU. [Kết quả kiểm tra môi trường](../../results/env.json) · [Benchmark baseline](../../results/s1/bench_baseline.json)

```text
NVIDIA GeForce RTX 3050 Ti Laptop GPU · 4 GiB · compute capability 8.6 (sm_86)
  ↓
Driver NVIDIA 610.62
  ↓
CUDA runtime 12.8 của bản PyTorch cu128
  ↓
cuDNN 9.19.0
  ↓
PyTorch 2.11.0+cu128 · torchvision 0.26.0+cu128 · ResNet-18
```

Driver cung cấp quyền truy cập GPU cho CUDA runtime. PyTorch gọi các thư viện CUDA, trong đó cuDNN cung cấp các phép toán mạng nơ-ron như convolution. `torch.version.cuda` báo phiên bản CUDA của bản build PyTorch. Giá trị cuDNN `91900` trong `env.json` tương ứng với phiên bản 9.19.0. [Cách mã hóa phiên bản cuDNN](https://docs.nvidia.com/deeplearning/cudnn/backend/v9.20.0/developer/misc.html#version-checking-against-cudnn-version)

## Wheel CUDA yêu cầu driver mới hơn

Nếu driver nằm dưới mức tương thích mà runtime cần, khởi tạo CUDA có thể trả về `cudaErrorInsufficientDriver` (35), thường hiện dưới dạng `CUDA driver version is insufficient for CUDA runtime version`. Lỗi nằm ở giao diện giữa driver NVIDIA và CUDA runtime của wheel. Cần dùng driver đủ mới hoặc wheel CUDA tương thích với driver hiện có. [Mã lỗi CUDA](https://docs.nvidia.com/cuda/cuda-runtime-api/cuda_runtime_api/group__CUDART__TYPES.html) · [Tương thích giữa driver và CUDA](https://docs.nvidia.com/deploy/cuda-compatibility/)

## Image chỉ chứa kernel build cho `sm_90`

`sm_90` là đích biên dịch cho GPU Hopper, compute capability 9.0. GPU đo trong lab là Ampere `sm_86`. Nếu image chỉ mang cubin `sm_90`, khi gọi kernel trên GPU này có thể gặp `cudaErrorNoKernelImageForDevice` (209). PTX đích `compute_90` cũng yêu cầu GPU đạt compute capability 9.0 trở lên. Image cần chứa kernel tương thích với `sm_86`, chẳng hạn một cubin build cho chính kiến trúc đó. [Tương thích kiến trúc CUDA](https://docs.nvidia.com/cuda/hopper-compatibility-guide/#application-compatibility-on-hopper-architecture) · [Mã lỗi CUDA](https://docs.nvidia.com/cuda/cuda-runtime-api/cuda_runtime_api/group__CUDART__TYPES.html)
