# Hướng dẫn cài đặt và chạy Block Flex

Block Flex đã hoàn thành cả ba giai đoạn. Trên điện thoại Android, dùng **Phase 3** để chạy trợ lý nổi trực tiếp. Trên laptop Windows, dùng **Phase 1** để giải file thế cờ hoặc **Phase 2** để đọc màn hình điện thoại đang trình chiếu, kể cả iPhone.

- [Cài và chạy trên điện thoại Android thật](#phase-3-cài-và-chạy-trên-điện-thoại-android-thật)
- [Giải file thế cờ trên Windows](#2-cách-chạy-phase-1-core-solver-qua-file-txt-cli)
- [Dùng trợ lý với màn hình trình chiếu trên Windows](#3-cách-chạy-phase-2-trợ-lý-chia-sẻ-màn-hình-opencv--pyqt6-overlay)

## Phase 3: Cài và chạy trên điện thoại Android thật

Cần điện thoại chạy **Android 8.0 (API 26) trở lên** và đã cài game Block Blast. **Block Flex** là APK riêng với tên gói `dev.blockflex`. Sau khi cài, trợ lý chụp và xử lý ảnh ngay trên điện thoại. Bạn có thể rút cáp USB trước khi chơi.

### 1. Lấy APK

Nếu đã có `app-debug.apk` do bạn hoặc người quản lý dự án build, chuyển sang bước cài. Nếu mới lấy mã nguồn, hãy build APK trên máy tính.

1. Mở thư mục `android/` bằng Android Studio. Trong **SDK Manager**, cài **Android SDK Platform 35** và **SDK Build-Tools 35.0.0**. Cài thêm **Android SDK Platform-Tools** nếu muốn cài qua USB.
2. Chọn **JDK 17 hoặc 21** cho Gradle. Khi chạy bằng PowerShell, đặt `JAVA_HOME` trỏ đến thư mục JDK tương ứng và `ANDROID_HOME` trỏ đến thư mục Android SDK hiển thị trong **SDK Manager** nếu chưa cấu hình SDK. Android Studio có thể lưu đường dẫn SDK vào `android/local.properties`.
3. Sau khi Android Studio đồng bộ Gradle, chạy lệnh sau trong PowerShell tại thư mục gốc `Block_Flex`. Lần build đầu cần mạng để Gradle tải các thành phần còn thiếu.

```powershell
.\android\gradlew.bat -p android :app:assembleDebug
```

APK debug nằm tại `android/app/build/outputs/apk/debug/app-debug.apk`. Đây là file sinh ra sau khi build. Trên macOS hoặc Linux, chạy `sh gradlew :app:assembleDebug` từ thư mục `android/`.

### 2. Cài lên điện thoại

#### Cách A: Mở file APK trên điện thoại

1. Chép `app-debug.apk` vào thư mục **Tải xuống** của điện thoại, chẳng hạn qua cáp USB ở chế độ **Truyền tệp**.
2. Mở file bằng ứng dụng quản lý tệp và bấm **Cài đặt**. Nếu Android yêu cầu quyền **Cài ứng dụng không rõ nguồn gốc**, cấp quyền cho ứng dụng quản lý tệp đang mở đúng file APK này, quay lại và xác nhận cài.
3. Mở **Block Flex** từ danh sách ứng dụng. Cách cài này dùng trình cài đặt của Android và có thể thực hiện với USB debugging đang tắt.

#### Cách B: Cài bằng ADB qua USB

1. Vào **Cài đặt → Giới thiệu điện thoại**, chạm **Số bản dựng** 7 lần để bật **Tùy chọn nhà phát triển**. Tên mục và vị trí có thể khác tùy hãng.
2. Trong **Tùy chọn nhà phát triển**, bật **Gỡ lỗi USB**. Cắm cáp truyền dữ liệu, mở khóa điện thoại và xác nhận hộp thoại **Cho phép gỡ lỗi USB?** cho máy tính đang dùng.
3. Chạy các lệnh sau từ thư mục gốc `Block_Flex`. Dòng có trạng thái `device` xác nhận ADB đã sẵn sàng. Sau khi lệnh cài trả về `Success`, mở **Block Flex** trên điện thoại.

```powershell
adb devices -l
adb -d install -r .\android\app\build\outputs\apk\debug\app-debug.apk
```

Nếu PowerShell không tìm thấy `adb`, thêm `platform-tools` của Android SDK vào `PATH` hoặc gọi trực tiếp `& "$env:ANDROID_HOME\platform-tools\adb.exe"` với cùng tham số. Cờ `-d` chọn điện thoại USB khi chỉ có một thiết bị thật kết nối. Nếu có nhiều điện thoại, thay `-d` bằng `-s` theo sau là số sê-ri từ `adb devices -l`. Bạn cũng có thể chọn điện thoại trong Android Studio rồi bấm **Run** với cấu hình `app`. [Hướng dẫn kết nối thiết bị của Android Developers](https://developer.android.com/studio/run/device)

### 3. Cấp quyền và giải lượt đầu tiên

1. Trong **Block Flex**, bấm **Cho phép hiển thị trên ứng dụng khác**. Bật quyền cho **Block Flex** ở trang cài đặt Android rồi quay lại ứng dụng.
2. Bấm **Cho phép thông báo** nếu muốn xem trạng thái hoặc tắt trợ lý từ thanh thông báo. Trên Android 13 trở lên, có thể cần xác nhận hộp thoại cấp quyền.
3. Chọn **Heuristic · nhanh** để bắt đầu hoặc **MCTS · mô phỏng lượt sau** cho thế cờ khó. Bấm **Bật trợ lý nổi**. Xác nhận yêu cầu chia sẻ màn hình của Android. Nếu hệ thống cho chọn phạm vi, chọn **Toàn bộ màn hình** để tọa độ lớp phủ khớp với ảnh chụp. [Tài liệu MediaProjection của Android](https://developer.android.com/media/grow/media-projection)
4. Mở game **Block Blast** đến màn hình thấy rõ bàn cờ và khay. Chờ hiệu ứng dừng rồi chạm nút nổi **Giải**. Nếu nút che một phần bàn cờ, kéo nút về mép còn trống.
5. Đặt các mảnh theo số thứ tự và màu gợi ý trên bàn cờ và khay. Bước 1 màu xanh lá, bước 2 màu vàng cam và bước 3 màu xanh dương. Bạn kéo thả mảnh trực tiếp trong game qua lớp phủ. Chạm **Giải** lần nữa khi sang lượt mới hoặc muốn tính lại với các mảnh còn trong khay.

### 4. Hiệu chỉnh và điều khiển lớp phủ

- **Hiệu chỉnh khung**. Khi game đang mở, nhấn giữ **Giải** rồi chọn **Hiệu chỉnh khung**. Chọn **Bàn cờ** và kéo khung cho khít 8×8 ô. Chạm nút chọn vùng để chuyển sang **Khay** và căn khung bao trọn cả ba vị trí, kể cả các vị trí đang trống. Kéo cả vùng để di chuyển hoặc kéo chốt ở góc dưới bên phải để đổi kích thước. Bấm **Lưu**, sau đó chạm lại **Giải**. Ứng dụng lưu hiệu chỉnh riêng theo hướng màn hình.
- **Bước kế tiếp**. Mỗi lần bấm chuyển từ hiện tất cả sang từng bước rồi trở lại hiện tất cả. Dùng mục này khi hai gợi ý chồng lên nhau sau một lần xóa hàng hoặc cột.
- **Ẩn gợi ý / Hiện gợi ý**. Bật lại nếu nút **Giải** hoạt động mà bạn không thấy lớp phủ.
- **Sửa bàn cờ 8×8**. Sau khi chụp bàn cờ, mở lưới, chạm vào ô bị nhận sai rồi bấm **Giải lại**. Nếu nhận sai hình dạng mảnh, hiệu chỉnh lại **Khay** và chụp mới.
- **Tắt trợ lý**. Dừng phiên từ menu nhấn giữ, màn hình Block Flex hoặc thông báo nếu đã bật. Khi Android kết thúc phiên chia sẻ, mở Block Flex và bấm **Bật trợ lý nổi** để xác nhận phiên mới.

### 5. Xử lý lỗi thường gặp

| Hiện tượng | Cách kiểm tra |
| --- | --- |
| `SDK location not found` khi build | Mở `android/` trong Android Studio để chọn SDK, hoặc kiểm tra `ANDROID_HOME` trỏ đúng vào thư mục SDK chứa `platforms/android-35`. |
| `adb devices -l` trống hoặc hiện `unauthorized` | Kiểm tra cáp truyền dữ liệu và Gỡ lỗi USB. Mở khóa máy và xác nhận khóa gỡ lỗi. Trên Windows, cài driver USB của hãng nếu hệ điều hành chưa nhận thiết bị. |
| `INSTALL_FAILED_UPDATE_INCOMPATIBLE` | Dùng APK ký bằng cùng khóa với bản đang cài. Nếu muốn thay bản cũ bằng APK ký bằng khóa khác, gỡ bản cũ sẽ xóa dữ liệu của Block Flex, gồm hồ sơ hiệu chỉnh. |
| Cài xong nhưng không có nút nổi | Mở Block Flex, kiểm tra quyền **Hiển thị trên ứng dụng khác** và bấm lại **Bật trợ lý nổi** để xác nhận chia sẻ màn hình. |
| Khung lệch hoặc thiếu mảnh | Chụp khi hiệu ứng đã kết thúc. Mở **Hiệu chỉnh khung**, căn lại cả bàn cờ và khay theo hướng màn hình đang dùng, rồi chụp lại. |
| Phiên chụp kết thúc hoặc Android báo cần cấp lại quyền | Mở Block Flex rồi bấm **Bật trợ lý nổi** để tạo phiên mới. |

---

## 1. Chuẩn bị môi trường cho Phase 1 và Phase 2 trên Windows

* **Python:** Phiên bản `>= 3.11` (khuyên dùng `py -3.11` trên Windows).
  * **Phase 1 (`.txt` CLI):** Chỉ dùng thư viện chuẩn Python, không cần cài thư viện ngoài.
  * **Phase 2 (OpenCV + PyQt6 Overlay):** Chạy trên Windows 10/11 với các gói `PyQt6`, `opencv-contrib-python`, `numpy`, `pillow`, `pywin32` (khai báo tại `pyproject.toml` dưới mục `[project.optional-dependencies] vision`).
* **Kiểm thử:** `pytest >= 8.0`.

Cài đặt toàn bộ gói cần thiết (nếu máy chưa có) và kiểm tra nhanh trong PowerShell tại thư mục gốc `Block_Flex`:
```powershell
py -3.11 -m pip install -e ".[vision,dev]"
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
# Chạy mặc định bằng HeuristicSolver
py -3.11 solve.py examples/sample_basic.txt

# Chạy bằng MCTSSolver (mô phỏng nhiều lượt tương lai, phù hợp thế cờ khó)
py -3.11 solve.py examples/sample_combo.txt --solver mcts --simulations 120 --time-limit 1.5

# In tọa độ dạng 0..7 và kiểm tra chặt phải có đủ 3 mảnh
py -3.11 solve.py examples/sample_order_matters.txt --zero-based --strict-three
```
*(Nếu đã cài bằng `py -3.11 -m pip install -e .`, có thể gọi ngắn gọn `block-blast examples/sample_basic.txt` hoặc `python -m block_blast ...`).*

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
* **Phần tổng quan:** Tên thuật toán, thời gian xử lý (`ms`), hệ tọa độ (`1-based` là hàng `1..8`, cột `1..8`), số mảnh đặt được và tổng số đường ăn. Khi không thể đặt hết khay, chương trình báo **Không có lời giải cho lượt hiện tại** và ghi số mảnh đặt được tối đa.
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

### 3.3. Chọn cửa sổ & Hiệu chỉnh khung lần đầu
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
  * Nếu đã đặt một hoặc hai mảnh, đợi hiệu ứng trên bàn cờ kết thúc rồi nhấn `F8`. Gợi ý mới dùng đúng những ô khay còn mảnh và đánh số lại từ bước 1. Nếu không thể đặt hết khay, lớp phủ hiện **Không có lời giải cho lượt này**.
* **`F9` (Chuyển Bước):** Đổi giữa hiển thị tất cả các bước còn lại và xem từng bước. Dùng khi một bước sau cần đặt vào vùng vừa xóa gạch.
* **`F10` (Ẩn / Hiện Overlay):** Bật hoặc tắt nhanh lớp phủ gợi ý trên màn hình.

Các tiện ích đi kèm trên cửa sổ điều khiển:
* **Thuật toán:** Chuyển nhanh giữa `Heuristic (Nhanh < 0.1s)` và `MCTS (Mô phỏng 6 lượt ~1.2s)`.
* **Kiểm tra & Sửa nhanh bàn cờ 8x8:** Nếu lỡ bấm `F8` đúng lúc hiệu ứng ngôi sao/combo che mất ô làm OpenCV đọc nhầm, bấm trực tiếp vào ô đó trên lưới mini để lật `.` ↔ `X` — lời giải và Overlay cập nhật ngay lập tức.
* **Mở ảnh test... & Lưu `.txt`:** Mở ảnh chụp màn hình (`.png`/`.jpg`) để test offline hoặc xuất thế cờ đang nhận diện ra file `.txt` dùng cho Phase 1.

---

## 4. Chạy kiểm thử tự động

Từ thư mục gốc, chạy bộ kiểm thử Python cho CLI và trợ lý Windows.
```powershell
py -3.11 -m pytest -v
```
Các file test nằm trong `tests/`:
* `tests/test_models.py`, `tests/test_parser.py`, `tests/test_heuristics.py`, `tests/test_solver.py` (Phase 1).
* `tests/test_vision.py`, `tests/test_app.py` (Phase 2).

Để kiểm thử và build lại ứng dụng Android, chạy từ thư mục gốc.

```powershell
.\android\gradlew.bat -p android :core:test :app:testDebugUnitTest :app:lintDebug :app:assembleDebug
```

Bộ kiểm thử Android đối chiếu hai thuật toán với Python và kiểm tra ảnh bàn cờ mẫu, gồm ảnh từ Emulator API 34 ở nhiều độ phân giải. Chi tiết nằm trong [tài liệu Android](android/README.md).
