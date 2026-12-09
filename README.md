# Block Blast Solver

Ứng dụng hỗ trợ chơi game **Block Blast!** ($8 \times 8$) tối ưu hóa khả năng **sinh tồn vô hạn**.

Xem chi tiết kiến trúc tại [PLAN.md](PLAN.md) và hướng dẫn sử dụng chi tiết tại [cach_chay.md](cach_chay.md).

## Phase 2: Chơi thực tế trên iPhone qua 3uTools (OpenCV + PyQt6 Overlay)

1. Kết nối iPhone với laptop bằng dây cáp USB và bật trình chiếu màn hình trên **3uTools** (AirPlayer).
2. Mở ứng dụng trợ lý bằng cách nhấp đúp **`run_overlay.bat`** hoặc chạy:
   ```powershell
   py -3.11 run_overlay.py
   ```
3. Chọn cửa sổ **3uTools / AirPlayer**, bấm **Hiệu chỉnh khung (Calibrate)** để tự động nhận diện lưới $8 \times 8$ và khay 3 mảnh (chỉ cần làm 1 lần, tự lưu vào `calibration.json`).
4. Khi gặp thế cờ khó, nhấn phím tắt toàn cục **`F8`** để chụp khung hình, nhận diện bằng OpenCV và vẽ gợi ý trực tiếp lên màn hình 3uTools:
   * **`F8`**: Chụp màn hình 3uTools & Giải ngay (Overlay hiện Bước 1 xanh lá, Bước 2 cam, Bước 3 xanh dương).
   * **`F9`**: Chuyển chế độ xem Overlay (`Tất cả 3 bước` ↔ `Bước 1` → `Bước 2` → `Bước 3`).
   * **`F10`**: Ẩn / Hiện nhanh lớp phủ Overlay.

---

## Phase 1: Core Solver (`.txt` Input -> Console Output)

```powershell
# Chạy bằng HeuristicSolver (nhanh < 0.1s)
py -3.11 solve.py examples/sample_order_matters.txt

# Chạy bằng MCTSSolver (mô phỏng nhiều lượt tương lai)
py -3.11 solve.py examples/sample_combo.txt --solver mcts --simulations 120 --time-limit 1.5
```

### Chạy kiểm thử (Unit Tests)
```powershell
pytest -v
```
