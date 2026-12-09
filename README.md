# Block Blast Solver (`Block_Flex`)

Ứng dụng hỗ trợ chơi game **Block Blast!** (lưới $8 \times 8$) theo hướng **tối ưu khả năng sinh tồn vô hạn** — tính toán thứ tự đặt cả bộ 3 mảnh ghép mỗi lượt sao cho kích hoạt combo ăn gạch đúng lúc và luôn giữ được không gian trống liên thông an toàn.

**Cả ba giai đoạn đã hoàn thành.** Để chơi trực tiếp trên điện thoại Android 8.0 trở lên, xem [cách build, cài APK và bật trợ lý nổi](cach_chay.md#phase-3-cài-và-chạy-trên-điện-thoại-android-thật).

---

## Tính năng & Kiến trúc Cốt lõi

* **Mô hình trạng thái Bitboard 64-bit:** Đóng gói bàn cờ $8 \times 8$ và 3 khối gạch bằng thao tác bit song song (kiểm tra hợp lệ, đặt gạch và xóa đồng thời hàng/cột đầy ở tốc độ cao).
* **Hai chiến lược giải thuật (`Solver` OOP):**
  * **`HeuristicSolver`:** Duyệt hoán vị thứ tự đặt 3 mảnh kèm khử trùng trạng thái, đánh giá độ an toàn qua số ô trống, khả năng chứa khối `3x3` / `2x2` / `1x5` / `5x1`, số lỗ kẹt `1x1`, vùng trống liên thông lớn nhất (flood-fill) và độ gọn biên (`< 0.1s`).
  * **`MCTSSolver`:** Sử dụng Monte Carlo Tree Search (UCB1 + Common Random Numbers) mô phỏng nhiều lượt tương lai ngẫu nhiên để ước lượng xác suất sống sót ở các thế cờ hẹp.
* **Trợ lý Windows:** OpenCV nhận diện bàn cờ và khay mảnh trên cửa sổ trình chiếu. PyQt6 hiển thị gợi ý qua lớp phủ xuyên chuột khi bấm `F8`.
* **Trợ lý Android độc lập:** Kotlin xử lý ảnh tại chỗ và giải với 1–3 mảnh còn trong khay. Chạm **Giải** để chụp theo yêu cầu và vẽ gợi ý xuyên cảm ứng. Nhấn giữ để hiệu chỉnh khung, sửa ô hoặc xem từng bước.

---

## Trạng thái các giai đoạn

| Giai đoạn | Mô tả | Trạng thái |
| :--- | :--- | :--- |
| **Phase 1** | **Core Solver (`.txt` CLI):** Bộ giải thuật OOP (`Board`, `HeuristicSolver`, `MCTSSolver`) đọc thế cờ từ file `.txt` và xuất lời giải ASCII chi tiết. | Hoàn thành |
| **Phase 2** | **OpenCV + PyQt6 Screen Overlay (Windows):** Đọc màn hình điện thoại qua **3uTools / trình chiếu**, hiệu chỉnh khung trực quan, phím tắt `F8`/`F9`/`F10` và lưới sửa nhanh 8x8. | Hoàn thành |
| **Phase 3** | **Ứng dụng Android độc lập (`android/`)** dùng Kotlin, `MediaProjection` và `TYPE_APPLICATION_OVERLAY`. | Hoàn thành |

---

## Cấu trúc Thư mục Dự án

```text
Block_Flex/
├── src/block_blast/
│   ├── models.py, parser.py       # Mô hình Bitboard 64-bit & parser file .txt
│   ├── pieces.py, heuristics.py   # Danh mục mảnh chuẩn & hàm đánh giá sinh tồn
│   ├── solver.py                  # HeuristicSolver & MCTSSolver
│   ├── cli.py, formatter.py       # Giao diện dòng lệnh & xuất ASCII (Phase 1)
│   ├── vision/                    # Chụp màn hình Windows, calibration, OpenCV (Phase 2)
│   └── app/                       # PyQt6 Overlay, CalibrationDialog & Control Window
├── examples/                      # Thế cờ .txt mẫu để chạy thử & kiểm thử chéo
├── tests/                         # Bộ kiểm thử pytest (Core, Vision, PyQt6 GUI)
├── solve.py                       # Script chạy nhanh Phase 1 (.txt CLI)
├── run_overlay.py, run_overlay.bat# Script khởi chạy nhanh Phase 2 (Overlay)
├── android/                       # Dự án Kotlin và Gradle
│   ├── core/                      # Bitboard và hai bộ giải
│   └── app/                       # Chụp màn hình, nhận diện, hiệu chỉnh và lớp phủ
├── PLAN.md                        # Kiến trúc và kết quả triển khai các giai đoạn
└── cach_chay.md                   # Hướng dẫn chi tiết cách cài đặt & chạy từng Phase
```

---

## Bắt đầu Nhanh

* [Cài và chạy trên điện thoại Android thật](cach_chay.md#phase-3-cài-và-chạy-trên-điện-thoại-android-thật)
* [Cài môi trường và chạy CLI hoặc trợ lý Windows](cach_chay.md#1-chuẩn-bị-môi-trường-cho-phase-1-và-phase-2-trên-windows)
* [Build và kiểm thử dự án Android](android/README.md)

```powershell
# Phase 1: Giải nhanh từ file .txt mẫu
py -3.11 solve.py examples/sample_order_matters.txt

# Phase 2: Mở trợ lý Overlay trên Windows (dùng cho iPhone/3uTools hoặc chia sẻ màn hình)
py -3.11 run_overlay.py

# Chạy bộ kiểm thử Python sau khi cài nhóm phụ thuộc vision và dev
py -3.11 -m pytest -v
```
