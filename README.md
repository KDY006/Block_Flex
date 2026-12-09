# Block Blast Solver (`Block_Flex`)

Ứng dụng hỗ trợ chơi game **Block Blast!** (lưới $8 \times 8$) theo hướng **tối ưu khả năng sinh tồn vô hạn** — tính toán thứ tự đặt cả bộ 3 mảnh ghép mỗi lượt sao cho kích hoạt combo ăn gạch đúng lúc và luôn giữ được không gian trống liên thông an toàn.

---

## Tính năng & Kiến trúc Cốt lõi

* **Mô hình trạng thái Bitboard 64-bit:** Đóng gói bàn cờ $8 \times 8$ và 3 khối gạch bằng thao tác bit song song (kiểm tra hợp lệ, đặt gạch và xóa đồng thời hàng/cột đầy ở tốc độ cao).
* **Hai chiến lược giải thuật (`Solver` OOP):**
  * **`HeuristicSolver`:** Duyệt hoán vị thứ tự đặt 3 mảnh kèm khử trùng trạng thái, đánh giá độ an toàn qua số ô trống, khả năng chứa khối `3x3` / `2x2` / `1x5` / `5x1`, số lỗ kẹt `1x1`, vùng trống liên thông lớn nhất (flood-fill) và độ gọn biên (`< 0.1s`).
  * **`MCTSSolver`:** Sử dụng Monte Carlo Tree Search (UCB1 + Common Random Numbers) mô phỏng nhiều lượt tương lai ngẫu nhiên để ước lượng xác suất sống sót ở các thế cờ hẹp.
* **Nhận diện hình ảnh cục bộ (OpenCV):** Tự động tìm lưới $8 \times 8$ và khay 3 mảnh trên màn hình trình chiếu điện thoại, phân loại ô bằng CIE Lab + HSV (không phụ thuộc API ngoài, chạy hoàn toàn offline).
* **Lớp phủ màn hình trong suốt (PyQt6 Overlay):** Hiển thị gợi ý bước `1 → 2 → 3` bằng màu sắc trực tiếp trên cửa sổ game, xuyên chuột và kích hoạt theo yêu cầu (`F8`) để tiết kiệm tài nguyên.

---

## Lộ trình Các Giai đoạn (Phases)

| Giai đoạn | Mô tả | Trạng thái |
| :--- | :--- | :--- |
| **Phase 1** | **Core Solver (`.txt` CLI):** Bộ giải thuật OOP (`Board`, `HeuristicSolver`, `MCTSSolver`) đọc thế cờ từ file `.txt` và xuất lời giải ASCII chi tiết. | Hoàn thành |
| **Phase 2** | **OpenCV + PyQt6 Screen Overlay (Windows):** Đọc màn hình điện thoại qua **3uTools / trình chiếu**, hiệu chỉnh khung trực quan, phím tắt `F8`/`F9`/`F10` và lưới sửa nhanh 8x8. | Hoàn thành |
| **Phase 3** | **Ứng dụng Android Độc lập (`android/`):** Port sang Kotlin + `MediaProjection` + `TYPE_APPLICATION_OVERLAY` để chơi trực tiếp trên Android không cần cắm laptop. | Đang lên kế hoạch |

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
├── PLAN.md                        # Thiết kế kỹ thuật & lộ trình Phase 3 (Android)
└── cach_chay.md                   # Hướng dẫn chi tiết cách cài đặt & chạy từng Phase
```

---

## Bắt đầu Nhanh

* **Xem hướng dẫn chạy chi tiết cho Phase 1 & Phase 2:** [cach_chay.md](cach_chay.md)
* **Xem kế hoạch kiến trúc & lộ trình mở rộng Android (Phase 3):** [PLAN.md](PLAN.md)

```powershell
# Phase 1: Giải nhanh từ file .txt mẫu
py -3.11 solve.py examples/sample_order_matters.txt

# Phase 2: Mở trợ lý Overlay trên Windows (dùng cho iPhone/3uTools hoặc chia sẻ màn hình)
py -3.11 run_overlay.py

# Chạy toàn bộ unit tests
pytest -v
```
