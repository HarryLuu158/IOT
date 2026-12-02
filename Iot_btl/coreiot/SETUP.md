# Kết nối CoreIOT cho tủ thiết bị

Máy chủ CoreIOT do nhóm hoặc giảng viên cung cấp. Dùng tài khoản tenant có quyền tạo thiết bị. Hai tên thiết bị con trong mã là `Cabinet-Sensor` và `Cabinet-Fan`. Dùng một tenant thử nghiệm riêng khi gửi dữ liệu mô phỏng.

1. Tạo device profile **Cabinet** cho hai node con. Tạo thiết bị **Cabinet-Gateway**, bật **Is gateway** và lấy access token của gateway. Kiểm tra thông tin MQTT trong màn hình kết nối của tenant.
2. Từ thư mục gốc, cài `python -m pip install -r requirements-cloud.txt`. Đặt `COREIOT_HOST`, `COREIOT_TOKEN` và `NODE_KEY`. Mặc định bridge dùng TLS và cổng 8883. Nếu tenant cấp CA riêng, đặt `COREIOT_CA` trỏ tới file PEM. Với broker lab chỉ cung cấp MQTT trên 1883, đặt `COREIOT_TLS=0` và `COREIOT_PORT=1883`. Kết nối đó truyền token dưới dạng rõ trên mạng.
3. Chạy `python -m gateway --host 0.0.0.0 --cloud` cho phần cứng hoặc `python -m gateway --demo --cloud` để thử bằng hai node mô phỏng. Trạng thái CoreIOT trên dashboard chuyển từ “đang kết nối” sang “đã kết nối” khi broker chấp nhận phiên MQTT.
4. Kiểm tra hai thiết bị trong **Devices** và **Latest telemetry**. Với cảm biến, kiểm tra `temperature`, `humidity`, `condition`, `hot`, `forecastWarning`, `forecast10s`. Trường dự báo xuất hiện sau khi có ít nhất bốn mẫu trải trên sáu giây. Với node quạt, kiểm tra `mode`, `target` và `fan`.
5. Tạo dashboard từ thư viện widget của tenant. Chọn **Time series line chart** cho hai trường nhiệt độ thực và dự báo trên cùng trục °C. Dùng thẻ độ ẩm riêng và thẻ trạng thái `fan` của Cabinet-Fan. Tạo ba nút RPC hoặc dùng RPC Debug Terminal với thiết bị đích Cabinet-Fan. Chọn two-way, method `setMode`, params theo bảng bên dưới. Dùng `getMode` với `{}` để đọc chế độ.
6. Chụp màn hình hai node, đồ thị, phản hồi RPC và đầu ra được xác nhận sau lần heartbeat tiếp theo. Giữ tên thiết bị và thời gian trong khung hình. Ghi lại lần rút mạng WAN và phát lại telemetry khi kết nối lại.

| Nút | Params |
|---|---|
| Tự động | `{"mode":"auto"}` |
| Buộc bật | `{"mode":"on"}` |
| Buộc tắt | `{"mode":"off"}` |

## Thông điệp mẫu

Gateway khai báo hai node qua `v1/gateway/connect`. Mỗi bản telemetry có timestamp Unix mili giây do gateway gán khi nhận. Khi bật cloud, SQLite giữ bản ghi theo thứ tự đến tới khi MQTT trả PUBACK. Mất kết nối ngay sau PUBACK có thể làm phát lại một bản có cùng timestamp. Gateway đăng ký hai tên logic sau khi kết nối MQTT. Trạng thái kết nối logic này không chứng minh board còn hoạt động. Hãy xem tuổi của mẫu cuối và heartbeat.

```json
{"Cabinet-Sensor":[{"ts":1794542400000,"values":{"temperature":35.1,"humidity":48.2,"condition":"warm","hot":true}}]}
```

```json
{"device":"Cabinet-Fan","data":{"id":27,"method":"setMode","params":{"mode":"on"}}}
```

Gateway trả về trên cùng topic `v1/gateway/rpc`:

```json
{"device":"Cabinet-Fan","id":27,"data":{"accepted":true,"mode":"on"}}
```

`accepted` xác nhận gateway đã lưu chế độ; telemetry `fan` xác nhận đầu ra mà firmware đã đặt. Phần cứng hiện không có cảm biến RPM. Các bước dựng dashboard trên tenant là cấu hình thủ công; project chưa cung cấp bản export từ tenant, RuleChain thông báo hoặc OTA.

Tài liệu chính thức: [CoreIOT kết nối thiết bị](https://coreiot.io/docs/ket-noi-va-gui-du-lieu/), [dashboard](https://coreiot.io/docs/hien-thi-du-lieu-tren-dashboard/), [RPC](https://coreiot.io/docs/dieu-khien-thiet-bi-voi-rpc/), [Gateway MQTT API](https://thingsboard.io/docs/reference/gateway-mqtt-api/).
