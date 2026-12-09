# Trạm nhiệt cho tủ thiết bị

Hai YoloUNO phối hợp qua gateway trên PC hoặc Raspberry Pi. Node cảm biến đo nhiệt độ, độ ẩm bằng DHT20/AHT20 và phân loại từng mẫu bằng TinyML. Gateway lưu lịch sử, dự báo nhiệt độ sau 10 giây và điều khiển node quạt. Dashboard cho thấy lệnh yêu cầu, đầu ra node xác nhận và thời gian xảy ra sự kiện.

## Chạy ngay trên máy tính

Từ thư mục chứa README, dùng Python 3.10 trở lên. Chế độ mô phỏng chỉ dùng thư viện chuẩn.

```bash
python3 -m gateway --demo
```

Mở **http://127.0.0.1:8080**. Khóa demo là `demo`. Dữ liệu mới xuất hiện mỗi 2 giây. Theo dõi khoảng 40 giây để thấy cả hai lần chuyển ngưỡng. Thử **Bật**, **Tắt** rồi trả về **Tự động**. Có thể dùng `--port 8081` nếu cổng đã bận. Dừng bằng Ctrl+C. Dữ liệu lưu ở `data/demo.sqlite3`; thêm `--db <đường-dẫn>` để bắt đầu phiên độc lập.

![Dashboard chạy bằng hai node mô phỏng](evidence/dashboard.png)

## Phần cứng và dây nối

| Thành phần | Số lượng | Kết nối |
|---|---:|---|
| YoloUNO ESP32-S3 | 2 | USB cấp nguồn từng board, cùng Wi-Fi 2.4 GHz với gateway |
| Module DHT20 / AHT20 I²C | 1 | Node sensor: 3V3 → VCC, GND → GND, GPIO11 → SDA, GPIO12 → SCL, địa chỉ 0x38 |
| Module MOSFET logic 3.3 V, active-high, có bảo vệ tải cảm | 1 | Node fan: GPIO2 → IN, GND chung với module và nguồn quạt |
| Quạt DC 5 V, nguồn 5 V phù hợp dòng quạt | 1 | Nguồn → cọc nguồn module, quạt → cọc tải theo ký hiệu của module |
| PC hoặc Raspberry Pi | 1 | Gateway và nơi lưu SQLite |

Dùng ký hiệu **GPIO của ESP32-S3** khi đối chiếu pinout của bản board đang có. Với breakout qua dây rời, cấp 3.3 V và dùng pull-up I²C lên 3.3 V. GPIO2 chỉ cấp tín hiệu cho mạch công suất. Có thể dùng LED nối tiếp điện trở 330 Ω từ GPIO2 xuống GND để thử logic trước khi lắp quạt. Khi đó ghi rõ demo bằng LED.

## Nạp hai board

Cài PlatformIO Core hoặc dùng terminal của PlatformIO IDE. Bản build đã kiểm tra dùng Espressif 32 8.0.0 và Arduino-ESP32 3.3.12. Project dùng profile ESP32-S3-DevKitC-1 với phân vùng 4 MB, không dùng PSRAM và khai báo GPIO tường minh. Kiểm tra cấu hình flash theo phiên bản YoloUNO thực tế.

```bash
cp firmware/include/config.example.h firmware/include/config.h
```

Điền SSID, mật khẩu, `GATEWAY_URL` dạng `http://<IP-LAN-PC>:8080` và `NODE_KEY` vào config.h. Dùng cùng khóa trên gateway. Cho phép hai board truy cập cổng TCP 8080 của PC trên LAN lab.

```bash
export NODE_KEY='thay-bang-khoa-trong-config.h'
python3 -m gateway --host 0.0.0.0
```

Ở terminal thứ hai, build cả hai firmware. Cắm từng board hoặc chỉ định đúng cổng sau `--upload-port` trong lệnh upload.

```bash
pio run -d firmware
pio device list
pio run -d firmware -e sensor -t upload
# Đổi sang board điều khiển quạt
pio run -d firmware -e fan -t upload
pio device monitor -b 115200
```

Serial in địa chỉ IP khi kết nối. Mở dashboard trên PC, nhập khóa điều khiển. Mở IP của board quạt trên trình duyệt cùng LAN, đăng nhập `operator` với mật khẩu bằng `NODE_KEY`. Giao diện trên board hiển thị đầu ra và gửi yêu cầu đổi chế độ qua gateway. Kết nối HTTP trong LAN lab dùng khóa chung và không mã hóa.

## Hành vi điều khiển

- Sensor đọc hai giá trị và kiểm tra CRC mỗi 5 giây. Khi đọc lỗi, firmware bỏ mẫu.
- Quạt gửi heartbeat mỗi giây, báo đầu ra hiện tại rồi nhận giá trị cần đặt. Ở chế độ tự động, từ 35 °C trở lên quạt bật; từ 32 °C trở xuống quạt tắt. Trong khoảng giữa, giữ trạng thái nhiệt trước.
- Khi gateway thiếu mẫu mới trong 15 giây, chế độ tự động yêu cầu bật quạt. Khi node quạt mất liên lạc với gateway trên 15 giây, firmware tự bật dù chế độ trước đó là gì. Khi gateway vẫn phản hồi, lệnh thủ công có hiệu lực cho đến khi đổi chế độ.
- Nhãn TinyML và dự báo là thông tin giám sát. Quyết định bật/tắt dùng ngưỡng nhiệt xác định. Đầu ra GPIO được xác nhận ở heartbeat tiếp theo. Việc kiểm tra tốc độ quay cần thêm tachometer.
- SQLite lưu sự kiện chuyển trạng thái, mẫu và chế độ quạt. Khi chạy với `--cloud`, gateway giữ telemetry chưa được MQTT xác nhận trong hàng đợi bền vững. Theo dõi dung lượng đĩa khi chạy dài ngày.

## CoreIOT, AI và kiểm thử

[Cấu hình CoreIOT](coreiot/SETUP.md) có hướng dẫn tạo gateway, hai thiết bị con, dashboard và RPC. Chỉ tính năng cloud cần cài `requirements-cloud.txt`.

```bash
python3 -m unittest discover -v
python3 -m tests.measure
python3 ai/train.py
```

Lệnh cuối tái tạo `ai/model.json` và `firmware/include/model.h` từ bộ dữ liệu tổng hợp xác định. Để thu mẫu mới, chạy gateway với phần cứng, tự gán nhãn theo kịch bản thực nghiệm, rồi thu ít nhất 5 mẫu mỗi lớp:

```bash
python3 ai/collect.py normal labeled.csv --count 50
python3 ai/collect.py warm labeled.csv --count 50
python3 ai/collect.py humid labeled.csv --count 50
python3 ai/train.py --csv labeled.csv
pio run -d firmware -e sensor -t upload
```

Đổi điều kiện tủ trước mỗi lần thu. File CSV có timestamp, nhiệt độ, độ ẩm và nhãn tham chiếu. Script xuất ma trận nhầm lẫn theo thứ tự normal/warm/humid. Số liệu trong báo cáo dùng bộ tổng hợp đi kèm; với dữ liệu thật cần thêm một phiên đo độc lập để kiểm tra tổng quát hóa.

## Minh chứng và hồ sơ nộp

| Thư mục | Nội dung |
|---|---|
| `firmware/` | Hai target build dùng chung mã nguồn ESP32-S3 |
| `gateway/` | API, SQLite, bộ dự báo, dashboard, bridge MQTT và hai node mô phỏng |
| `ai/` | Thu mẫu, huấn luyện, mô hình đã xuất |
| `tests/` | Kiểm thử chức năng và phép đo HTTP loopback |
| `coreiot/` | Thiết lập tenant và mẫu thông điệp |
| `evidence/` | Video mô phỏng, ảnh dashboard, kết quả build, kiểm thử và số liệu gốc |
| `report/` | Báo cáo PDF và bản Word để nhóm cập nhật |

Video mô phỏng nằm tại [evidence/demo.webm](evidence/demo.webm). Để hoàn tất hồ sơ môn học, nhóm bổ sung ảnh đấu dây và video chạy trên board, kiểm chứng hai chiều trên tenant, điền thành viên và tỷ lệ đóng góp thực tế, cập nhật link video/GitHub rồi xuất PDF theo tên `[ClassCode]_[GroupCode]_IoTReport.pdf`.
