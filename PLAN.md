# Kế hoạch Phát triển Dự án Block Blast Solver (Block_Flex)

## 1. Mục tiêu & Bài toán
* **Chuyển đổi bài toán:** Kế thừa tư duy mô hình hóa không gian trạng thái từ đồ án Sokoban sang trò chơi xếp khối **Block Blast!** (lưới $8 \times 8$).
* **Mục tiêu cốt lõi:** Tối ưu hóa khả năng **sinh tồn vô hạn** thay vì chỉ ăn điểm ngắn hạn — luôn giữ không gian trống liên thông để đặt hết bộ 3 mảnh mỗi lượt, tránh rơi vào trạng thái Game Over.
* **Biểu diễn trạng thái:**
  * `.` (dấu chấm): Ô trống.
  * `X`: Ô đã có gạch.
* **Mô hình Monorepo đa nền tảng:** Giữ nguyên phiên bản Python trên Windows Laptop (CLI `.txt` + chia sẻ màn hình iPhone/Android qua 3uTools) song song với ứng dụng **Android độc lập** trong thư mục `android/` (không cần cắm laptop khi chơi trên điện thoại Android).

---

## 2. Phase 1 và Phase 2 đã hoàn thành

### Phase 1: Core Solver (`src/block_blast/` — Đã hoàn thành)
* **Mô hình OOP & Bitboard 64-bit:** `Board`, `Piece`, `GameState`, `MoveStep`, `TurnPlan` dùng thao tác bit song song (kiểm tra hợp lệ, đặt gạch, xóa đồng thời nhiều hàng/cột đầy).
* **Đọc/Ghi `.txt` & CLI:** `solve.py` đọc bàn cờ $8 \times 8$ và 1–3 mảnh chờ từ file `.txt`, in hướng dẫn từng bước kèm tọa độ và bàn cờ ASCII sau mỗi bước.
* **Thuật toán tìm kiếm:**
  * `HeuristicSolver`: Duyệt hoán vị thứ tự đặt 3 mảnh kết hợp khử trùng trạng thái và hàm đánh giá sinh tồn (ô trống, chỗ `3x3`/`2x2`/`1x5`/`5x1`, lỗ kẹt `1x1`, vùng trống liên thông qua flood-fill, độ gọn biên).
  * `MCTSSolver`: Mô phỏng nhiều lượt tương lai ngẫu nhiên từ `PieceCatalog` bằng UCB1 + Common Random Numbers để chọn nước đi có xác suất sống sót cao nhất.

### Phase 2: Trợ lý Chia sẻ Màn hình Laptop (`OpenCV + PyQt6 Overlay` — Đã hoàn thành)
* **Chụp màn hình theo yêu cầu (On-demand):** Tìm cửa sổ `3uTools` / `AirPlayer` / mirror, hỗ trợ Per-Monitor DPI, chụp 1 khung hình khi nhấn `F8` (ẩn khỏi API chụp màn hình bằng `WDA_EXCLUDEFROMCAPTURE`).
* **Nhận diện cục bộ bằng OpenCV:** `auto_detect_layout` (tìm lưới $8 \times 8$ bằng ảnh tích phân), phân loại 64 ô theo CIE Lab + HSV và tách 3 mảnh ở khay dưới (hỗ trợ cả giữa lượt chỉ còn 1–2 mảnh).
* **Giao diện Overlay & Bảng điều khiển:** `OverlayWindow` trong suốt xuyên chuột (`F8` Giải, `F9` Chuyển xem từng bước, `F10` Ẩn/Hiện), hộp thoại hiệu chỉnh trực quan `calibration.json` và lưới mini 8x8 bấm để sửa tay khi có hiệu ứng bay che ô.

---

## 3. Phase 3: Ứng dụng Android độc lập (`android/`) — Đã hoàn thành

Mở [hướng dẫn cài và chạy trên điện thoại Android thật](cach_chay.md#phase-3-cài-và-chạy-trên-điện-thoại-android-thật) để build hoặc cài APK, cấp quyền và giải lượt đầu tiên.

### 3.1. Tổ chức mã nguồn

```text
Block_Flex/
├── src/                  # Core Solver + OpenCV + PyQt6 Overlay (Windows/3uTools)
├── tests/                # Unit tests Python
├── examples/             # Thế cờ mẫu dùng chung để đối chiếu Python và Kotlin
├── run_overlay.bat       # Khởi chạy bản chia sẻ màn hình trên laptop
├── solve.py              # CLI Phase 1
└── android/              # Dự án Android Studio độc lập, dùng Gradle Wrapper
    ├── core/             # Kotlin/JVM: Bitboard, Heuristic, MCTS và JUnit
    └── app/              # Android: MediaProjection, vision, hiệu chỉnh và lớp phủ
```

Module `:core` dùng `Long` cho bitboard 64-bit và `ushr` cho các phép dịch phải để xử lý đúng ô `(7, 7)` ở bit 63. Hai bộ giải Kotlin dùng cùng bộ mảnh, chỉ số heuristic và các thế cờ mẫu với phiên bản Python. Nhận diện và giải chạy trên `Dispatchers.Default`.

### 3.2. Chụp màn hình và nhận diện

- **SDK và quyền.** `minSdk = 26`, `compileSdk = 35` và `targetSdk = 35`. Người dùng cấp quyền hiển thị trên ứng dụng khác (`SYSTEM_ALERT_WINDOW`) và xác nhận chia sẻ màn hình mỗi khi bắt đầu phiên mới. Foreground Service khai báo kiểu `mediaProjection`. Quyền `POST_NOTIFICATIONS` trên Android 13 trở lên dùng để hiện trạng thái và nút dừng trong thông báo.
- **Chụp theo yêu cầu.** Ứng dụng yêu cầu chia sẻ toàn bộ màn hình để giữ chung hệ tọa độ với lớp phủ. Khi người dùng chạm **Giải**, nút nổi và gợi ý được ẩn, ứng dụng chờ 60 ms, lấy một khung hình qua `ImageReader` rồi tách bề mặt nhận ảnh khỏi `VirtualDisplay`. Sau đó trợ lý hiện lại và vẽ kết quả mới.
- **Tọa độ lớp phủ.** `HintOverlayView` dùng `FLAG_LAYOUT_IN_SCREEN`, `FLAG_LAYOUT_NO_LIMITS` và chế độ cutout `SHORT_EDGES` trên phiên bản hỗ trợ. Lớp phủ dùng `FLAG_NOT_TOUCHABLE` và `FLAG_NOT_FOCUSABLE`. Trên Android 12 trở lên, độ mờ cửa sổ nằm trong ngưỡng hệ thống cho phép thao tác đi xuyên qua.
- **Nhận diện cục bộ.** `KotlinBoardVisionDetector` hiện thực `BoardVisionDetector`. `AutoDetectLayout` dò lưới 8×8 bằng ảnh tích phân. Bộ nhận diện lấy mẫu CIE Lab và HSV từ `PixelFrame`, dùng đóng hình thái 3×3 và thành phần liên thông để tách các mảnh ở ba vị trí khay. Khay có thể còn 1–3 mảnh giữa lượt.

### 3.3. Điều khiển và hiệu chỉnh

1. `MainActivity` hiển thị trạng thái quyền, cho chọn **Heuristic** hoặc **MCTS** và khởi chạy `OverlayForegroundService` sau khi Android cấp quyền chụp.
2. `FloatingBubbleView` bám mép màn hình. Chạm **Giải** để chụp và tính lời giải. Nhấn giữ để mở các mục **Bước kế tiếp**, **Ẩn gợi ý / Hiện gợi ý**, **Sửa bàn cờ 8×8**, **Hiệu chỉnh khung** và **Tắt trợ lý**.
3. `HintOverlayView` đánh số nước đi và làm nổi bật mảnh tương ứng trong khay. Các bước lần lượt dùng màu xanh lá, vàng cam và xanh dương.
4. `CalibrationOverlay` mở ảnh vừa chụp và khung gợi ý tự động. Người dùng kéo hoặc đổi kích thước khung bàn cờ và khay. Hồ sơ `calibration_android.json` nằm trong dữ liệu riêng của ứng dụng, có cùng cấu trúc JSON với bản Windows và được lưu theo chiều xoay màn hình.
5. Khi màn hình xoay, trợ lý bỏ gợi ý cũ và cập nhật kích thước capture trong phiên đang hoạt động. Khi Android thu hồi phiên chia sẻ, dịch vụ đóng lớp phủ. Người dùng mở Block Flex để xin quyền cho một phiên mới.

### 3.4. Kết quả kiểm thử và đóng gói

- **Module `:core`.** JUnit đối chiếu bitboard, chỉ số heuristic và chuỗi nước đi của cả hai bộ giải trên toàn bộ `examples/*.txt`. So sánh MCTS dùng seed và số lượt mô phỏng cố định.
- **Nhận diện trên Android.** JUnit chạy trên ảnh dựng và ảnh chụp bàn cờ mẫu từ Emulator API 34, gồm nhiều độ phân giải, màn hình ngang, tai thỏ mô phỏng và các lượt còn 1–3 mảnh.
- **Luồng trên thiết bị.** Emulator API 34 đã xác nhận chụp và giải, thao tác xuyên lớp phủ, chụp lại, sửa ô, lưu hiệu chỉnh, giải sau khi xoay và dọn lớp phủ khi hệ thống thu hồi phiên. Phạm vi xác minh là máy ảo với bàn cờ mẫu.
- **APK debug.** Tác vụ `:app:assembleDebug` tạo `android/app/build/outputs/apk/debug/app-debug.apk`. Tác vụ kiểm thử và Lint được ghi trong [tài liệu Android](android/README.md).
