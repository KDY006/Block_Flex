# Hướng dẫn Chi tiết Cách Chạy Dự án Block Blast Solver

Tài liệu này hướng dẫn đầy đủ cả **2 chế độ sử dụng**:
1. **Phase 2 (Chơi thực tế trên iPhone + 3uTools):** Chụp màn hình cửa sổ 3uTools theo yêu cầu (`F8`), nhận diện bằng OpenCV và vẽ gợi ý đè trực tiếp lên màn hình (`PyQt6 Overlay`).
2. **Phase 1 (Core Solver qua file `.txt`):** Nhập bàn cờ và mảnh gạch bằng file `.txt` để chạy phân tích dòng lệnh.

---

## 1. Yêu cầu Môi trường
* **Hệ điều hành:** Windows 10 / Windows 11 (khi dùng chế độ 3uTools Overlay).
* **Python:** `Python 3.11` (`py -3.11 --version`).
  * **Phase 1 (`.txt` CLI):** Chỉ dùng thư viện chuẩn Python, không cần cài thêm gói ngoài.
  * **Phase 2 (OpenCV + PyQt6 Overlay):** Cần các gói `PyQt6`, `opencv-contrib-python`, `numpy`, `pillow`, `pywin32` (hoặc cài qua `pip install -e ".[vision]"`).

Kiểm tra nhanh môi trường trong PowerShell tại thư mục gốc `Block_Flex`:
```powershell
py -3.11 -c "import PyQt6, cv2, numpy, PIL.ImageGrab, win32gui; print('OK')"
```

---

## 2. Chạy Hệ thống Thực tế trên iPhone với 3uTools (Phase 2)

### Bước 1: Chuẩn bị màn hình trên laptop
1. Kết nối iPhone với laptop qua dây cáp USB.
2. Mở **3uTools** -> bật **Screen Mirror / AirPlayer** và mở game **Block Blast!** trên iPhone.
3. Đặt cửa sổ 3uTools ở vị trí cố định dễ nhìn (bạn vẫn có thể di chuyển cửa sổ 3uTools sau này, Overlay sẽ tự bám theo).

### Bước 2: Khởi động Trợ lý Overlay
Nhấp đúp file **`run_overlay.bat`** ở thư mục gốc, hoặc chạy lệnh trong PowerShell:
```powershell
py -3.11 run_overlay.py
```

### Bước 3: Chọn cửa sổ & Hiệu chỉnh khung lần đầu (10 giây)
1. Ở mục **1. Cửa sổ 3uTools / iPhone Mirror**, chọn cửa sổ 3uTools / AirPlayer trong danh sách (bấm **Làm mới** nếu bạn mới mở 3uTools).
2. Bấm **Hiệu chỉnh khung (Calibrate)**:
   * Bấm **Tự động tìm khung (Auto-Detect)** để OpenCV tự bắt lưới $8 \times 8$ và vùng khay 3 mảnh bên dưới.
   * Kéo các góc/khung **Xanh Lá** cho khít đúng 64 ô của bàn cờ $8 \times 8$, và khung **Xanh Dương** bao trọn 3 mảnh gạch chờ bên dưới.
   * Bấm **Kiểm tra nhận diện (Test Detect)** để xem trước các chữ `X` và 3 mảnh gạch nhận diện được. Nếu thiếu/dư ô do độ sáng màn hình, điều chỉnh **Ngưỡng màu Bàn cờ** hoặc **Ngưỡng màu Khay mảnh** (hoặc **Tỉ lệ ô khay / ô bảng**).
   * Bấm **Lưu cấu hình** -> thông số tự động lưu vào `calibration.json` để các lần mở sau dùng lại ngay.

### Bước 4: Dùng phím tắt toàn cục khi chơi
Khi đang chơi trên iPhone (dù cửa sổ 3uTools đang được focus hay không):
* **`F8` (Chụp & Giải ngay):** Chụp một khung hình duy nhất từ cửa sổ 3uTools (không tốn CPU chạy nền), nhận diện bàn cờ $8 \times 8$ + tối đa 3 mảnh còn lại trong khay, chạy Solver và vẽ gợi ý trực tiếp lên cửa sổ 3uTools:
  * **Bước 1:** Màu **Xanh Lá** (có số `1` trên bàn cờ và nhãn `Bước 1` dưới khay).
  * **Bước 2:** Màu **Vàng Cam** (`2`).
  * **Bước 3:** Màu **Xanh Dương** (`3`).
* **`F9` (Chuyển chế độ xem bước):** Chuyển qua lại giữa **Hiện tất cả 3 bước** và **Chỉ hiện từng bước (Bước 1 → Bước 2 → Bước 3)** — rất hữu ích khi Bước 2 hoặc Bước 3 đặt đè vào vùng vừa được ăn gạch ở Bước 1.
* **`F10` (Ẩn / Hiện Overlay):** Ẩn nhanh lớp phủ sau khi xem xong, hoặc bật lại.

### Các tiện ích bổ sung trên Bảng điều khiển
* **Chọn thuật toán:** `Heuristic (Nhanh < 0.1s)` hoặc `MCTS (Mô phỏng 6 lượt ~1.2s)` cho các thế cờ cực hẹp.
* **Bảng sửa nhanh 8x8 (Click `.` ↔ `X`):** Nếu lỡ bấm `F8` đúng lúc hiệu ứng ngôi sao/combo bay qua che mất 1 ô làm OpenCV nhận nhầm, chỉ cần bấm trực tiếp vào ô đó trên lưới mini để lật `.` ↔ `X` — hệ thống giải lại ngay lập tức và cập nhật Overlay.
* **Mở ảnh test... & Lưu `.txt`:** Cho phép mở ảnh chụp màn hình (`.png`/`.jpg`) để test offline hoặc xuất thế cờ vừa chụp ra file `.txt`.

---

## 3. Chạy Core Solver qua File `.txt` (Phase 1)

### Quy tắc định dạng file `.txt`
1. **Bàn cờ $8 \times 8$:** Đúng 8 dòng, mỗi dòng 8 ký tự `.` (ô trống) và `X` (có gạch).
2. **Dòng trống ngăn cách**, theo sau là 1 đến 3 mảnh gạch chờ (mỗi mảnh là ma trận `.` và `X`, cách nhau bởi dòng trống; không dùng dấu cách bên trong dòng của mảnh gạch).
3. Dòng bắt đầu bằng `//` hoặc `#` được bỏ qua như chú thích.

Xem sẵn 3 file mẫu trong `examples/`:
* `examples/sample_basic.txt`
* `examples/sample_order_matters.txt`
* `examples/sample_combo.txt`

### Lệnh chạy CLI
```powershell
# HeuristicSolver (mặc định, < 0.1s)
py -3.11 solve.py examples/sample_basic.txt

# MCTSSolver (mô phỏng nhiều lượt tương lai)
py -3.11 solve.py examples/sample_combo.txt --solver mcts --simulations 120 --time-limit 1.5

# Tọa độ 0-based (0..7) và kiểm tra chặt đúng 3 mảnh
py -3.11 solve.py examples/sample_order_matters.txt --zero-based --strict-three
```

| Tham số | Mặc định | Ý nghĩa |
| :--- | :--- | :--- |
| `input_file` | *(Bắt buộc)* | Đường dẫn tới file `.txt` chứa bàn cờ và các mảnh gạch. |
| `--solver` | `heuristic` | `heuristic` (nhanh) hoặc `mcts` (Monte Carlo Tree Search). |
| `--simulations` | `120` | Số lượt mô phỏng tối đa khi dùng `--solver mcts`. |
| `--time-limit` | `1.5` | Giới hạn thời gian chạy (giây) của `--solver mcts`. |
| `--rollout-depth` | `6` | Số lượt tương lai mô phỏng trong mỗi rollout của MCTS. |
| `--zero-based` | Tắt (`1-based`) | Bật nếu muốn in tọa độ từ `0..7` thay vì `1..8`. |
| `--strict-three` | Tắt | Báo lỗi nếu file `.txt` không có đúng 3 mảnh gạch. |
| `--seed` | `None` | Khóa seed ngẫu nhiên cho MCTS để tái lập kết quả. |

---

## 4. Chạy Bộ Kiểm thử Tự động (Unit Tests)
```powershell
pytest -v
```
