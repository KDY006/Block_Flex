# Block Flex cho Android

Phase 3 đã hoàn thành. Trợ lý nổi đọc bàn cờ 8×8 và khay mảnh khi bạn chạm **Giải**. Hệ thống xin phép chia sẻ màn hình cho mỗi phiên. Ảnh được xử lý trên thiết bị và hiệu chỉnh được lưu trong vùng dữ liệu của ứng dụng.

Xem hướng dẫn từng bước để chép APK, cài qua USB, cấp quyền và hiệu chỉnh khung trên [điện thoại Android thật](../cach_chay.md#phase-3-cài-và-chạy-trên-điện-thoại-android-thật).

## Build và cài đặt

Mở thư mục `android/` trong Android Studio, chọn JDK 17 hoặc 21 và cài Android SDK Platform 35 cùng Build Tools 35.0.0. Chạy lệnh sau từ thư mục `android/` trong PowerShell để chỉ build APK debug.

```powershell
.\gradlew.bat :app:assembleDebug
```

Trên macOS hoặc Linux, dùng `sh gradlew :app:assembleDebug`. File sinh ra tại `app/build/outputs/apk/debug/app-debug.apk` cài được trên Android 8.0 trở lên. Chép APK sang điện thoại để mở bằng trình cài đặt Android hoặc dùng ADB. Khi cài qua ADB, cần Platform-Tools và thiết bị đã xác nhận kết nối.

```sh
adb devices -l
adb -d install -r app/build/outputs/apk/debug/app-debug.apk
```

## Dùng trợ lý nổi

1. Mở Block Flex, cấp quyền **Hiển thị trên ứng dụng khác** và bật thông báo nếu muốn điều khiển phiên từ thanh thông báo.
2. Chọn **Heuristic** để giải nhanh hoặc **MCTS** để mô phỏng các lượt kế tiếp.
3. Bấm **Bật trợ lý nổi** và xác nhận chia sẻ toàn bộ màn hình. Mở màn hình bàn cờ.
4. Chạm **Giải** khi bàn cờ và khay đã ổn định. Kéo nút sang cạnh còn trống nếu nút che vùng cần thao tác.
5. Nhấn giữ **Giải** để xem từng bước, ẩn hoặc hiện gợi ý, sửa ô 8×8, hiệu chỉnh khung hoặc dừng phiên.

Trong **Hiệu chỉnh khung**, chọn **Bàn cờ** hoặc **Khay**, kéo vùng để di chuyển hoặc kéo chốt góc dưới bên phải để đổi kích thước. Khi lưu, ứng dụng ghi `calibration_android.json` theo cùng cấu trúc với bản Windows và dùng hồ sơ theo hướng màn hình. Sau khi phiên chụp kết thúc, mở lại Block Flex và bấm **Bật trợ lý nổi** để xin quyền cho phiên mới.

## Kiểm thử

Từ thư mục `android/`, chạy các tác vụ sau trên Windows. Trên macOS hoặc Linux, thay `.\gradlew.bat` bằng `sh gradlew`.

```powershell
.\gradlew.bat :core:test :app:testDebugUnitTest :app:lintDebug :app:assembleDebug
```

- `:core:test` so sánh chỉ số, điểm và toàn bộ nước đi trên `../examples/*.txt` với kết quả Python. MCTS dùng seed và số lần mô phỏng cố định để kết quả có thể lặp lại. Từ gốc repo, chạy `python android/core/src/test/python/generate_parity.py` để tạo lại dữ liệu đối chiếu.
- `:app:testDebugUnitTest` kiểm tra nhận diện lưới và khay trên ảnh dựng và ảnh chụp bàn cờ mẫu từ Emulator API 34. Bộ ảnh gồm ba độ phân giải, màn hình ngang, tai thỏ mô phỏng và khay còn 1–3 mảnh. Bộ test cũng kiểm tra khả năng đọc và ghi hồ sơ hiệu chỉnh.
- Phase 3 đã được chạy trên Emulator API 34 với bàn cờ mẫu. Lượt thử xác nhận lớp phủ xuyên cảm ứng, chụp lại trong cùng phiên, lưu hiệu chỉnh, xoay màn hình và dọn lớp phủ khi Android thu hồi phiên chia sẻ.
