# Kế hoạch Phát triển Dự án Block Blast Solver (Block_Flex)

## 1. Mục tiêu & Bài toán
* **Chuyển đổi bài toán:** Kế thừa tư duy mô hình hóa không gian trạng thái từ đồ án Sokoban sang trò chơi xếp khối **Block Blast!** (lưới $8 \times 8$).
* **Mục tiêu cốt lõi:** Tối ưu hóa khả năng **sinh tồn vô hạn** thay vì chỉ ăn điểm ngắn hạn — luôn giữ không gian trống liên thông để đặt hết bộ 3 mảnh mỗi lượt, tránh rơi vào trạng thái Game Over.
* **Biểu diễn trạng thái:**
  * `.` (dấu chấm): Ô trống.
  * `X`: Ô đã có gạch.
* **Mô hình Monorepo đa nền tảng:** Giữ nguyên phiên bản Python trên Windows Laptop (CLI `.txt` + chia sẻ màn hình iPhone/Android qua 3uTools) song song với việc mở rộng thêm ứng dụng **Android độc lập** trong thư mục `android/` (không cần cắm laptop khi chơi trên điện thoại Android).

---

## 2. Trạng thái Các Giai đoạn Đã Hoàn thành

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

## 3. Phase 3: Phát triển Ứng dụng Android Độc lập (`android/`)

### 3.1. Nguyên tắc Tổ chức Mã nguồn (Không ảnh hưởng bản cũ)
* Toàn bộ mã nguồn Python hiện tại (`src/`, `tests/`, `examples/`, `run_overlay.bat`, `solve.py`) **giữ nguyên hoàn toàn**, tiếp tục dùng cho iPhone + 3uTools hoặc Android mirror trên laptop.
* Thư mục mới **`android/`** là một dự án Android Studio / Gradle độc lập dùng chung tư duy kiến trúc, quy tắc heuristic và bộ thế cờ kiểm thử `examples/*.txt`.

```text
Block_Flex/
├── src/                  # Core Solver + OpenCV + PyQt6 Overlay (Windows/3uTools)
├── tests/                # Unit tests Python
├── examples/             # Thế cờ mẫu .txt (dùng đối chiếu chéo cho cả Python & Kotlin)
├── run_overlay.bat       # Khởi chạy bản chia sẻ màn hình trên laptop
├── solve.py              # CLI Phase 1
├── PLAN.md
└── android/              # [Phase 3] Dự án Kotlin Android độc lập
    ├── core/             # Module thuần Kotlin/JVM (Bitboard, Heuristic, MCTS + Unit Tests)
    └── app/              # Android App (MediaProjection, Vision, Calibration, Overlay Service)
```

### 3.2. Lựa chọn Công nghệ & Điểm Lưu ý Kỹ thuật trên Android
* **Ngôn ngữ:** **Kotlin** + **Coroutines** (`Dispatchers.Default` cho nhận diện & tìm kiếm để không block UI thread).
* **Lưu ý Bitboard 64-bit trên JVM/Kotlin:**
  * Kiểu `Long` trong Kotlin là số nguyên 64-bit **có dấu** (signed). Mọi phép dịch phải (như xóa hàng/cột, flood-fill, đếm `fit_3x3` / `isolated_holes`) bắt buộc phải dùng **`ushr`** (dịch bit không dấu) hoặc kiểu **`ULong`** để tránh lỗi mở rộng bit dấu khi ô `(7, 7)` (bit 63) có gạch.
* **SDK mục tiêu:** `minSdk = 26` (Android 8.0, hỗ trợ chuẩn `TYPE_APPLICATION_OVERLAY` và Notification Channel) — `targetSdk = 34/35` (Android 14/15).
* **Quyền hệ thống bắt buộc:**
  1. `SYSTEM_ALERT_WINDOW` ("Hiển thị trên các ứng dụng khác"): Vẽ nút nổi điều khiển và lớp phủ gợi ý đè lên Block Blast.
  2. `MediaProjection` + `FOREGROUND_SERVICE_MEDIA_PROJECTION` (`foregroundServiceType="mediaProjection"` bắt buộc trên Android 14+): Chụp 1 khung hình màn hình theo yêu cầu.
  3. `POST_NOTIFICATIONS` (Android 13+): Hiển thị thông báo trạng thái của Foreground Service khi trợ lý đang bật.
* **Xử lý Lệch Tọa độ Tai thỏ / Thanh Trạng thái (Display Cutout & Insets):**
  * `MediaProjection` chụp toàn bộ màn hình vật lý (tính từ góc `(0, 0)` bao gồm cả vùng status bar / tai thỏ).
  * Cửa sổ Overlay bắt buộc phải cấu hình `FLAG_LAYOUT_IN_SCREEN | FLAG_LAYOUT_NO_LIMITS` và `layoutInDisplayCutoutMode = LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES` để hệ tọa độ vẽ trùng khớp 1:1 với ảnh chụp.
* **Tránh tự chụp đè lên Overlay cũ:**
  * Android không có API đồng nhất kiểu `WDA_EXCLUDEFROMCAPTURE` như Windows cho `MediaProjection`.
  * Quy trình chụp an toàn: Tạm ẩn `HintOverlayView` (`View.INVISIBLE`) -> chờ ~50ms (qua 1–2 nhịp VSync) -> lấy 1 frame sạch từ `ImageReader` -> khôi phục lại Overlay -> phân tích và vẽ lời giải mới.
* **Xử lý ảnh (Computer Vision):**
  * **Hướng ưu tiên:** Viết thuần Kotlin trên `Bitmap` / `IntArray` (chuyển CIE Lab + HSV cục bộ, ảnh tích phân cho auto-detect, Connected Components + Morphological Close `3x3` cho tách 3 mảnh). Vì chỉ xử lý 64 vùng mẫu nhỏ và 3 ô khay kích thước nhỏ, tốc độ thực thi vẫn đạt ~20–40ms mà giữ file APK gọn nhẹ (< 5 MB), không cần đóng gói thư viện `.so` nặng của OpenCV NDK. *(Giữ giao diện trừu tượng `BoardVisionDetector` để có thể thay bằng OpenCV Android SDK nếu cần sau này).*

### 3.3. Kiến trúc Ứng dụng Android & Trải nghiệm Người dùng
1. **`MainActivity` (Màn hình thiết lập & cấp quyền):**
   * Checklist kiểm tra & xin từng quyền (`Overlay`, `Screen Capture`, `Notification`) rõ ràng cho người dùng.
   * Chọn thuật toán mặc định (`Heuristic` siêu nhanh hoặc `MCTS` cho thế cờ hẹp).
   * Nút **"Bật Trợ lý nổi (Start Overlay)"** khởi chạy `OverlayForegroundService` và thu gọn app để người dùng mở game Block Blast.
2. **Hộp thoại Hiệu chỉnh Khung (`CalibrationActivity` / `CalibrationOverlay`):**
   * Chụp 1 màn hình mẫu khi đang mở Block Blast, chạy `AutoDetectLayout` (port từ Python) rồi cho người dùng kéo/chỉnh khung $8 \times 8$ và khay 3 mảnh trực tiếp bằng ngón tay.
   * Lưu cấu hình vào JSON nội bộ (`calibration_android.json`) theo chuẩn tương thích với bản laptop.
3. **`OverlayForegroundService` (Chạy nền tiết kiệm pin, kích hoạt On-demand):**
   * **Nút Nổi (Floating Bubble):** Kéo thả dọc cạnh màn hình (tự hút về mép trái/phải để không che bàn cờ).
     * Chạm 1 lần: **Chụp & Giải ngay** (tương đương `F8` trên laptop).
     * Nút phụ nhỏ cạnh bong bóng (hoặc bấm giữ / thanh công cụ thu gọn): **Chuyển xem từng bước (`All -> 1 -> 2 -> 3`)**, **Ẩn/Hiện gợi ý**, **Mở lưới sửa nhanh 8x8**, **Tắt dịch vụ**.
   * **Lớp Phủ Gợi Ý (`HintOverlayView`):**
     * Gắn cờ `FLAG_NOT_TOUCHABLE | FLAG_NOT_FOCUSABLE` để **xuyên cảm ứng hoàn toàn** — người chơi vuốt thả gạch trực tiếp qua lớp phủ như bình thường.
     * Vẽ khung màu theo bước (`Bước 1` Xanh lá, `Bước 2` Vàng cam, `Bước 3` Xanh dương), đánh số `1 / 2 / 3` trên bàn cờ và làm nổi bật mảnh tương ứng ở khay bên dưới.

### 3.4. Lộ trình Triển khai Chi tiết Cho Phase 3 (Android)
* **Bước 3.1 — Module `:core` (Kotlin thuần + JUnit Tests):**
  * Port `models`, `pieces`, `heuristics`, `solver` (`HeuristicSolver`, `MCTSSolver`) sang Kotlin dùng `ULong` / `ushr`.
  * Viết bộ test JUnit đối chiếu kết quả bitboard, chỉ số heuristic và lời giải trên các thế cờ mẫu `examples/*.txt` khớp 100% với bản Python.
* **Bước 3.2 — Module nhận diện hình ảnh (`vision`):**
  * Port `CalibrationProfile`, `auto_detect_layout`, phân loại 64 ô CIE Lab/HSV và bộ tách 3 mảnh khay dưới sang Kotlin.
  * Kiểm thử tự động trên tập ảnh chụp màn hình Android (đa dạng độ phân giải, có tai thỏ, khay trống 1–2 ô giữa lượt).
* **Bước 3.3 — `MediaProjection` + `OverlayForegroundService` + UI:**
  * Triển khai `MainActivity`, cơ chế ẩn-chụp-hiện `ImageReader`, `FloatingBubbleView`, `HintOverlayView` xuyên cảm ứng và màn hình hiệu chỉnh bằng thao tác chạm.
* **Bước 3.4 — Kiểm thử thực tế trên thiết bị Android:**
  * Test trên máy Android thật (hoặc Android Emulator), tinh chỉnh độ trễ ẩn-chụp, xử lý vòng đời Android 14+ khi token `MediaProjection` hết hạn hoặc xoay màn hình, và đóng gói file `.apk` cài đặt.
