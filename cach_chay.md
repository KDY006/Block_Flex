# Hướng dẫn Chi tiết Cách Chạy Dự án (Phase 1 & Phase 2)

Tài liệu này hướng dẫn từng bước cách chuẩn bị môi trường, chạy **Phase 1 (Core Solver `.txt` CLI)**, chạy **Phase 2 (OpenCV + PyQt6 Overlay khi chia sẻ màn hình điện thoại lên laptop)** và chạy bộ kiểm thử tự động.

---

## 1. Yêu cầu & Kiểm tra Môi trường

* **Python:** Phiên bản `>= 3.11` (khuyên dùng `py -3.11` trên Windows).
  * **Phase 1 (`.txt` CLI):** Chỉ dùng thư viện chuẩn Python, không cần cài thư viện ngoài.
  * **Phase 2 (OpenCV + PyQt6 Overlay):** Chạy trên Windows 10/11 với các gói `PyQt6`, `opencv-contrib-python`, `numpy`, `pillow`, `pywin32` (khai báo tại `pyproject.toml` dưới mục `[project.optional-dependencies] vision`).
* **Kiểm thử:** `pytest >= 8.0`.

Cài đặt toàn bộ gói cần thiết (nếu máy chưa có) và kiểm tra nhanh trong PowerShell tại thư mục gốc `Block_Flex`:
```powershell
pip install -e ".[vision,dev]"
py -3.11 -c "import PyQt6, cv2, numpy, PIL.ImageGrab, win32gui; print('OK')"
```

---

## 2. Cách chạy Phase 1: Core Solver qua File `.txt` (CLI)

Chế độ này đọc trực tiếp trạng thái bàn cờ và các mảnh gạch từ file `.txt`, giải bằng `HeuristicSolver` hoặc `MCTSSolver` và in kết quả ra terminal.

### 2.1. Định dạng file `.txt` đầu vào
1. **Bàn cờ $8 \times 8$:** Đúng **8 dòng**, mỗi dòng đúng **8 ký tự**:
   * `.` (dấu chấm): Ô trống.
   * `X` (hoặc `x`): Ô đã có gạch.
   * *(Tùy chọn)* Có thể cách nhau bằng khoảng trắng cho dễ đọc (ví dụ `. X . . . . . .`).
2. **Dòng trống ngăn cách:** Để ít nhất **1 dòng trống** giữa bàn cờ và từng mảnh gạch.
3. **Các mảnh gạch chờ (1 đến 3 mảnh):**
   * Mỗi mảnh là một ma trận `.` và `X` (không dùng dấu cách bên trong dòng của mảnh; các ô trống trong hình chữ nhật bao mảnh phải ghi bằng `.`).
   * Các mảnh cách nhau bởi ít nhất **1 dòng trống**.
4. **Chú thích:** Dòng bắt đầu bằng `//` hoặc `#` được bỏ qua.

Xem sẵn 3 thế cờ mẫu trong thư mục `examples/`:
* `examples/sample_basic.txt` — Thế cờ cơ bản có ăn hàng và cột.
* `examples/sample_order_matters.txt` — Thế cờ hẹp bắt buộc đặt đúng thứ tự mảnh mới sống.
* `examples/sample_combo.txt` — Thế cờ ăn chéo nhiều đường.

### 2.2. Lệnh chạy CLI
```powershell
# Chạy mặc định bằng HeuristicSolver (nhanh < 0.1s)
py -3.11 solve.py examples/sample_basic.txt

# Chạy bằng MCTSSolver (mô phỏng nhiều lượt tương lai, phù hợp thế cờ khó)
py -3.11 solve.py examples/sample_combo.txt --solver mcts --simulations 120 --time-limit 1.5

# In tọa độ dạng 0..7 và kiểm tra chặt phải có đủ 3 mảnh
py -3.11 solve.py examples/sample_order_matters.txt --zero-based --strict-three
```
*(Nếu đã cài `pip install -e .`, có thể gọi ngắn gọn `block-blast examples/sample_basic.txt` hoặc `python -m block_blast ...`).*

### 2.3. Bảng tham số dòng lệnh
| Tham số | Mặc định | Ý nghĩa |
| :--- | :--- | :--- |
| `input_file` | *(Bắt buộc)* | Đường dẫn file `.txt` chứa bàn cờ và các mảnh gạch. |
| `--solver` | `heuristic` | Chọn thuật toán: `heuristic` (nhanh) hoặc `mcts` (Monte Carlo Tree Search). |
| `--simulations` | `120` | Số lượt mô phỏng tối đa khi dùng `--solver mcts`. |
| `--time-limit` | `1.5` | Giới hạn thời gian chạy (giây) của `--solver mcts`. |
| `--rollout-depth` | `6` | Số lượt tương lai mô phỏng trong mỗi rollout của MCTS. |
| `--zero-based` | Tắt (`1-based`) | Hiển thị tọa độ `0..7` thay vì `1..8`. |
| `--strict-three` | Tắt | Báo lỗi nếu file input không có đúng 3 mảnh gạch. |
| `--seed` | `None` | Khóa seed ngẫu nhiên cho MCTS để tái lập cùng một kết quả. |

### 2.4. Cách đọc kết quả xuất ra
* **Phần tổng quan:** Tên thuật toán, thời gian xử lý (`ms`), hệ tọa độ (`1-based` là hàng `1..8`, cột `1..8`), số mảnh đặt được và tổng số đường ăn. Nếu thấy `CẢNH BÁO GAME OVER`, chương trình sẽ gợi ý chuỗi đặt được nhiều mảnh nhất có thể.
* **Các bước (`Bước 1`, `Bước 2`, `Bước 3`):**
  * Tọa độ `(row, col)` là **góc trên-bên trái của khung chữ nhật bao mảnh** (kể cả khi ô góc đó là `.` ở khối chữ `L`, `T`, `S/Z`).
  * Ký hiệu `@` trên bàn cờ đánh dấu vị trí đặt các ô của mảnh mới. Nếu bước đó kích hoạt ăn hàng/cột, chương trình in thêm bàn cờ sau khi xóa gạch để đối chiếu bước tiếp theo.

---

## 3. Cách chạy Phase 2: Trợ lý Chia sẻ Màn hình (`OpenCV + PyQt6 Overlay`)

Chế độ này dùng trực tiếp khi chơi Block Blast trên **iPhone (qua 3uTools AirPlayer)** hoặc **Android (qua `scrcpy` / giả lập)** trên laptop Windows.

### 3.1. Chuẩn bị màn hình trên laptop
1. Kết nối điện thoại với laptop và mở cửa sổ trình chiếu (ví dụ: cắm dây iPhone, bật **3uTools** -> **AirPlayer** và mở game **Block Blast!**).
2. Không phóng to toàn màn hình che mất bảng điều khiển nếu muốn theo dõi lưới sửa nhanh bên cạnh; nếu kéo di chuyển cửa sổ 3uTools sau khi giải, Overlay sẽ tự động bám theo vị trí mới.

### 3.2. Khởi động ứng dụng
Nhấp đúp vào **`run_overlay.bat`** ở thư mục gốc hoặc chạy trong PowerShell:
```powershell
py -3.11 run_overlay.py
```
*(Nếu thấy thông báo nhỏ ở console về `SetProcessDpiAwarenessContext() failed: Access is denied`, có thể bỏ qua vì PyQt6 và hệ thống đều đã bật chung chế độ DPI Awareness v2).*

### 3.3. Chọn cửa sổ & Hiệu chỉnh khung lần đầu (10 giây)
1. Ở mục **1. Cửa sổ 3uTools / iPhone Mirror**, chọn đúng cửa sổ trình chiếu (ví dụ `[Mirror] 3uAirPlayer`). Nếu mới mở 3uTools sau khi bật app, bấm **Làm mới**.
2. Bấm **Hiệu chỉnh khung (Calibrate)**:
   * Bấm **Tự động tìm khung (Auto-Detect)** để OpenCV tự định vị bàn cờ $8 \times 8$ và khay 3 mảnh bên dưới.
   * Kéo các góc của khung **Xanh Lá** cho khít đúng 64 ô lưới $8 \times 8$, và khung **Xanh Dương** bao trọn cả 3 ô mảnh chờ bên dưới.
   * Bấm **Kiểm tra nhận diện (Test Detect)** để xem trước chữ `X` và hình dạng 3 mảnh tách được. Nếu thiếu hoặc dư ô, tinh chỉnh **Ngưỡng màu Bàn cờ**, **Ngưỡng màu Khay mảnh** hoặc **Tỉ lệ ô khay / ô bảng**.
   * Bấm **Lưu cấu hình** -> thông số được lưu vào `calibration.json` để các lần mở sau dùng lại ngay.

### 3.4. Phím tắt toàn cục & Bảng điều khiển khi chơi
Hệ thống hỗ trợ phím tắt toàn cục trên Windows ngay cả khi bạn đang thao tác ở cửa sổ khác:
* **`F8` (Chụp & Giải ngay):** Chụp một khung hình duy nhất từ cửa sổ trình chiếu (không chạy nền liên tục), nhận diện bàn cờ $8 \times 8$ cùng 1–3 mảnh còn lại trong khay và vẽ gợi ý đè lên game:
  * **Bước 1:** Màu **Xanh Lá** (`1`).
  * **Bước 2:** Màu **Vàng Cam** (`2`).
  * **Bước 3:** Màu **Xanh Dương** (`3`).
* **`F9` (Chuyển Bước):** Đổi qua lại giữa **Hiện tất cả 3 bước** và **Chỉ hiện từng bước (Bước 1 → Bước 2 → Bước 3)** — rất hữu ích khi Bước 2 hoặc 3 đặt đè vào vùng vừa ăn gạch ở Bước 1.
* **`F10` (Ẩn / Hiện Overlay):** Bật hoặc tắt nhanh lớp phủ gợi ý trên màn hình.

Các tiện ích đi kèm trên cửa sổ điều khiển:
* **Thuật toán:** Chuyển nhanh giữa `Heuristic (Nhanh < 0.1s)` và `MCTS (Mô phỏng 6 lượt ~1.2s)`.
* **Kiểm tra & Sửa nhanh bàn cờ 8x8:** Nếu lỡ bấm `F8` đúng lúc hiệu ứng ngôi sao/combo che mất ô làm OpenCV đọc nhầm, bấm trực tiếp vào ô đó trên lưới mini để lật `.` ↔ `X` — lời giải và Overlay cập nhật ngay lập tức.
* **Mở ảnh test... & Lưu `.txt`:** Mở ảnh chụp màn hình (`.png`/`.jpg`) để test offline hoặc xuất thế cờ đang nhận diện ra file `.txt` dùng cho Phase 1.

---

## 4. Chạy Bộ Kiểm thử Tự động (Unit Tests)

Chạy toàn bộ các bài kiểm thử (Bitboard, Parser `.txt`, Heuristics, Solver, OpenCV Vision và PyQt6 GUI):
```powershell
pytest -v
```
Các file test nằm trong `tests/`:
* `tests/test_models.py`, `tests/test_parser.py`, `tests/test_heuristics.py`, `tests/test_solver.py` (Phase 1).
* `tests/test_vision.py`, `tests/test_app.py` (Phase 2).
