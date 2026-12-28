# LaserScan

## Cài đặt (Windows 11)
```
pip install -r requirements.txt
```

## Chạy giao diện
```
python run_gui.py          # với phần cứng
python run_gui.py --sim    # mô phỏng, không cần phần cứng
```
Trình tự: Kết nối → Điều khiển (về gốc X, Y; jog đến góc mẫu; "Đặt gốc mẫu") → Mẫu quét (chọn loại, nhập tham số, mã mẫu, dòng nuôi) → "Lập kế hoạch / xem trước" → "Chạy viền" (laser tắt) để kiểm tra vị trí → CHẠY.
Ngôn ngữ giao diện (Tiếng Việt / English) chọn trong tab Cấu hình, khởi động lại để áp dụng.
Dữ liệu (config.json, recipes/, runs/, last_recipe.json) nằm ngay trong thư mục chương trình (cạnh run_gui.py).

Mỗi lần chạy tạo một thư mục trong `runs/` gồm: recipe.json, config.json, plan.json (kế hoạch + bảng liều), events.csv (thời điểm gửi lệnh, bật/tắt laser từng đường), comm.log (toàn bộ lệnh serial), result.json.

## Hiệu chuẩn (tab Hiệu chuẩn), làm theo thứ tự
1. **Tốc độ f(S)** cho từng trục: phần mềm đo thời gian lệnh→"OK" ở hai quãng đường cho nhiều mã S, rồi tính hz_per_code (trễ cố định tự triệt tiêu).
2. **Trễ bắt đầu và khe hở**: nạp mẫu đi–về, chạy trên mẫu thử, đo dưới kính hiển vi độ dịch d của đường về so với đường đi ở hai tốc độ, nhập vào. Mô hình d = 2·v·ε + B cho sai số trễ ε và khe hở B. Phần mềm cộng dồn hiệu chỉnh, nên có thể lặp lại đến khi d ≈ 0.
3. **Chẩn đoán**: đo trễ PC↔Arduino; thử gửi lệnh Y khi X đang chạy.

Định nghĩa các đại lượng trong bảng liều:
- E_lin = P/v (J/mm): năng lượng trên một đơn vị chiều dài đường quét.
- D = P/(v·p) (J/cm²): năng lượng trung bình trên diện tích raster. Đúng với mọi phân bố cường độ chùm.
- τ = w_eff/v (s): thời gian một điểm nằm trong vết.
- overlap = 1 − p/w_eff.

## Mẫu thử không cần phần cứng
`python tools/plan_demo.py` (ví dụ có sẵn), hoặc `python tools/plan_demo.py examples/test.gcode`.
Định dạng CSV: `L,x1,y1,x2,y2,v` (đường bắn, phải song song trục) và `D,x,y,t` (điểm chiếu t giây).
G-code: G0/G1 X Y F (mm/phút), M3/M4 bật, M5 tắt, G4 P(ms) dừng, G90/G91.

## Nạp firmware Arduino
1. Mở `firmware/laser_gate/laser_gate.ino` bằng Arduino IDE, chọn board **Arduino Mega 2560**, nạp.
2. Nối dây:
   - Chân **D8** → TTL in của bộ nguồn laser; GND Arduino → GND của TTL.
   - **Điện trở 10 kΩ từ D8 xuống GND** (bắt buộc, giữ laser tắt khi Mega reset).
   - Nếu TTL của bộ nguồn là mức thấp = bật: đặt `LASER_ACTIVE_HIGH = false` và đổi điện trở thành kéo lên 5 V.
   - Interlock (tùy chọn): công tắc thường đóng giữa D2 và GND, rồi đặt `IL_ENABLED = true`.
3. Kiểm tra bằng Serial Monitor (115200, kết thúc dòng "Newline"): gõ `ID?` sẽ nhận `ID LASERGATE 1.0`.

Lưu ý: firmware dùng watchdog phần cứng (250 ms). Bootloader rất cũ của một số board Mega clone bị lỗi reset liên tục khi dùng watchdog. Nếu LED nháy liên tục sau khi nạp, cần nạp lại bootloader mới (optiboot).

## Thử phần cứng (chạy trong thư mục gốc)
| Lệnh | Việc làm |
|---|---|
| `python tools/hwtest.py scan` | Dò cổng Arduino và MOC-01, lưu vào `config.json` trong thư mục chương trình |
| `python tools/hwtest.py moc` | Đọc vị trí và trạng thái về gốc |
| `python tools/hwtest.py home` | Về gốc X rồi Y |
| `python tools/hwtest.py jog X 1.0 0.5` | Dịch X +1 mm ở 0,5 mm/s |
| `python tools/hwtest.py laser` | Bật laser 0,5 s (có hỏi xác nhận) |
| `python tools/hwtest.py rtt` | Đo trễ PC ↔ Arduino |
| `python tools/hwtest.py speedcal X` | Hiệu chuẩn tốc độ trục X |
| `python tools/hwtest.py both` | Chẩn đoán: gửi lệnh Y khi X đang chạy |

Thêm `--sim` vào bất kỳ lệnh nào để chạy mô phỏng, không cần phần cứng.

Trước khi chạy: đặt hệ số vi bước (`microstep`) trong `config.json` trùng với DIP ở mặt sau controller. Đặt latency timer của cổng COM về 1 ms (Device Manager → Port → Advanced), nếu driver có mục này.

## Cấu trúc
- `laserscan/config.py` – toàn bộ tham số, lưu/nạp JSON (bảng dòng nuôi → công suất, hiệu chuẩn tốc độ, độ trễ…)
- `laserscan/ports.py` – tự dò cổng COM
- `laserscan/moc.py` – điều khiển MOC-01, kèm bộ mô phỏng
- `laserscan/laser.py` – điều khiển Arduino, kèm bộ mô phỏng
- `laserscan/timing.py` – chờ thời gian chính xác trên Windows

## Danh mục file
| File | Nội dung |
|---|---|
| `run_gui.py` | Khởi động giao diện |
| `laserscan/gui.py` | Giao diện PySide6: kết nối, điều khiển, mẫu quét, hiệu chuẩn, cấu hình |
| `laserscan/i18n.py` | Chuỗi giao diện tiếng Việt / tiếng Anh |
| `laserscan/config.py` | Tham số hệ thống, lưu/nạp `config.json` |
| `laserscan/paths.py` | Vị trí file dữ liệu (thư mục chương trình) |
| `laserscan/ports.py` | Tự dò cổng COM của Arduino và MOC-01 |
| `laserscan/moc.py` | Điều khiển bộ MOC-01 qua RS232, kèm bộ mô phỏng |
| `laserscan/laser.py` | Bật/tắt laser qua Arduino, kèm bộ mô phỏng |
| `laserscan/timing.py` | Chờ thời gian chính xác trên Windows |
| `laserscan/patterns.py` | Bộ sinh mẫu quét, đọc CSV / G-code |
| `laserscan/recipe.py` | Công thức quét (recipe), lưu/nạp JSON |
| `laserscan/planner.py` | Lập kế hoạch chuyển động, overscan, khử khe hở, bảng liều |
| `laserscan/executor.py` | Chạy kế hoạch trên phần cứng, ghi log mỗi lần chạy |
| `laserscan/calib.py` | Hiệu chuẩn tốc độ, trễ, khe hở; chẩn đoán hai trục |
| `firmware/laser_gate/laser_gate.ino` | Firmware Arduino Mega: bật/tắt TTL, watchdog, interlock |
| `tools/hwtest.py` | Thử phần cứng từ dòng lệnh |
| `tools/plan_demo.py` | Xem trước kế hoạch, không cần phần cứng |
| `examples/` | File mẫu CSV và G-code |

Dữ liệu người dùng (`config.json`, `recipes/`, `runs/`, `last_recipe.json`) không đưa lên repo (xem `.gitignore`).
