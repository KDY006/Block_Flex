# Kế hoạch Xây dựng Ứng dụng Hỗ trợ Chơi Game Block Blast (Block Blast Solver)

## 1. Mục tiêu & Bài toán
* **Chuyển đổi bài toán:** Kế thừa tư duy mô hình hóa không gian trạng thái từ dự án giải game Sokoban sang trò chơi giải đố thả khối **Block Blast!** (lưới kích thước $8 \times 8$).
* **Mục tiêu cốt lõi:** Tối ưu hóa khả năng **sinh tồn vô hạn** thay vì chỉ tối đa hóa điểm số đơn thuần. Đảm bảo người chơi luôn có đủ không gian trống để đặt hết bộ 3 mảnh ghép được cấp mỗi lượt, tránh rơi vào trạng thái "chết" (game over).
* **Biểu diễn trạng thái (State Representation):** Sử dụng ký hiệu đơn giản hóa tương tự Sokoban:
  * `.` (dấu chấm): Ô trống.
  * `X`: Ô đã có gạch.

## 2. Lộ trình Phát triển (2 Giai đoạn)

### Phase 1: Core Solver (MVP - Đọc/Ghi qua `.txt`)
* **Mục tiêu:** Xây dựng nhân giải thuật (Core Engine) chính xác, tốc độ cao để kiểm thử trực tiếp với game Block Blast trên iPhone (hiển thị qua 3uTools).
* **Định dạng Input (`.txt`):**
  * Bàn cờ $8 \times 8$ biểu diễn bằng `.` và `X`.
  * Cách nhau 1 dòng trống, theo sau là 3 khối gạch chờ (mỗi khối là ma trận nhỏ `.` và `X`, cách nhau 1 dòng trống).
* **Định dạng Output (Console):**
  * In ra thứ tự đặt 3 mảnh kèm tọa độ `(row, col)` (ví dụ: `Bước 1: Mảnh 2 tại (row, col)`).
  * Hiển thị số hàng/cột ăn được (clear line) và vẽ lại bàn cờ ASCII sau mỗi bước.

### Phase 2: Tự động hóa & Giao diện Phủ (OpenCV + PyQt Overlay)
* **Hình thức hoạt động:** Ứng dụng chạy độc lập bên ngoài dưới dạng cửa sổ phủ trong suốt (**Screen Overlay** sử dụng Python và thư viện PyQt) đè lên cửa sổ 3uTools, không can thiệp vào mã nguồn hay bộ nhớ của game.
* **Cơ chế kích hoạt theo yêu cầu (On-demand):**
  * Không chụp màn hình liên tục để tránh lãng phí bộ nhớ và tài nguyên CPU.
  * Người dùng nhấn phím tắt / nút bấm khi gặp thế cờ khó; ứng dụng chụp một khung hình duy nhất, phân tích và vẽ gợi ý vị trí đặt gạch trực tiếp lên lớp phủ màn hình.
* **Nhận diện trạng thái bằng OpenCV (Local):**
  1. Chụp khung hình vùng chơi game trên cửa sổ 3uTools.
  2. Cắt (crop) lưới bàn cờ $8 \times 8$ thành 64 ô riêng biệt và trích xuất hình dạng 3 khối gạch chờ bên dưới.
  3. Phân tích màu sắc hoặc mật độ điểm ảnh trên từng ô để ánh xạ thành ma trận ký tự (`.` và `X`).

## 3. Thuật toán Tìm kiếm & Mô phỏng
* **Tính chất đặc thù của Block Blast:**
  * Thứ tự đặt 3 mảnh ghép trong một lượt (ví dụ: `1 -> 3 -> 2` so với `1 -> 2 -> 3`) có tính chất quyết định trong không gian hẹp, vì việc đặt một mảnh có thể làm đầy hàng/cột, kích hoạt cơ chế **ăn gạch (clear line)** và giải phóng không gian cho các mảnh tiếp theo.
* **Chiến lược triển khai tăng tiến:**
  1. **Heuristic Solver (Ưu tiên làm trước):** Duyệt toàn bộ hoán vị thứ tự đặt 3 mảnh ($3! = 6$ thứ tự) và các vị trí hợp lệ, kết hợp hàm đánh giá (heuristic) đo lường độ "an toàn" và diện tích trống của bàn cờ (tốc độ < 0.1s, dễ tinh chỉnh trọng số).
  2. **Monte Carlo Tree Search (MCTS):** Nâng cấp trên cùng interface OOP để mô phỏng ngẫu nhiên nhiều lượt tiếp theo, tính toán xác suất sống sót và ưu tiên các bước đi tạo chuỗi combo giải phóng không gian tối ưu.

## 4. Thiết kế Hướng đối tượng (OOP) & Lộ trình GitHub
* **Cấu trúc OOP:** Tổ chức mã nguồn theo mô hình hướng đối tượng tương tự đồ án Sokoban:
  * Lớp `Board` / `State`: Đóng gói trạng thái lưới $8 \times 8$, danh sách 3 khối gạch hiện có, các phương thức kiểm tra hợp lệ, cập nhật trạng thái khi đặt gạch và xóa hàng/cột đầy.
  * Lớp `Solver`: Tách biệt các chiến lược giải (`HeuristicSolver`, `MCTSSolver`) dùng chung một interface.
* **Chiến lược phát triển trên GitHub:** Xây dựng theo lộ trình tăng tiến từ Phase 1 (Core Solver + Heuristic -> MCTS) đến Phase 2 (OpenCV + PyQt Overlay) để thể hiện rõ quá trình nghiên cứu và cải tiến kỹ thuật.
