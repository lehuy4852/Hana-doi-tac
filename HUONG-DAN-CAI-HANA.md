# Hướng dẫn cài Hana lên VPS Hostinger

Mất khoảng 5 phút. Không cần biết lập trình, không cần có tên miền lúc cài.

## Cần chuẩn bị

- Một VPS Hostinger (gói KVM 2 trở lên), hệ điều hành **Ubuntu có Docker**.
- Tài khoản Claude (gói Pro/Max) hoặc ChatGPT để Hana dùng làm "bộ não".
- Tên miền riêng: **không bắt buộc**, gắn sau cũng được.

## Bước 1: Cài Hana

1. Vào **hPanel → VPS → Trình quản lý Docker**.
2. Bấm **Soạn thảo** → chọn **Soạn thảo từ URL**, dán đường link này:

   ```
   https://raw.githubusercontent.com/lehuy4852/Hana-cai-dat/main/hana-hostinger.yml
   ```

3. Ô **Environment**: để trống.
4. Bấm **Triển khai**, chờ 1–3 phút đến khi dự án báo **Đang chạy**.

## Bước 2: Tạo tài khoản quản trị (làm NGAY)

1. Trong Trình quản lý Docker, bấm nút **Mở** của dự án. Hoặc gõ vào trình duyệt: `http://<IP-VPS>:7777`.
2. Màn **"Chào mừng tới Hana"** hiện ra: đặt tên đăng nhập và mật khẩu.
3. Chọn bộ não AI (Claude hoặc ChatGPT) và đăng nhập.

> Ai mở link trước sẽ tạo được tài khoản quản trị. Vì vậy hãy làm bước này ngay sau khi cài xong.

## Bước 3: Gắn tên miền riêng (tuỳ chọn)

1. Ở nơi quản lý tên miền, tạo **bản ghi A**: tên `hana` (hoặc tên bạn muốn), trỏ về **IP của VPS**.
2. Trong Hana: **Cài đặt → Tên miền**, nhập tên miền, ví dụ `hana.tencuaban.com`. Hana sẽ kiểm tra và hướng dẫn tiếp.
3. Quay lại Trình quản lý Docker → dự án Hana → **Quản lý** → ô Environment, thêm dòng:

   ```
   DOMAIN_NAME=hana.tencuaban.com
   ```

4. Bấm **Triển khai** lại. Chờ 1–3 phút rồi mở `https://hana.tencuaban.com`.

Dữ liệu (tài khoản, trợ lý, bộ nhớ, kết nối) **không mất** khi triển khai lại.

## Cập nhật bản mới

Trong Hana bấm **Cập nhật**. Hana tự tải bản mới và khởi động lại, dữ liệu giữ nguyên.

## Lưu ý quan trọng

- **Không xoá** các ổ dữ liệu `hana-data`, `hana-brains` trong Docker: đó là toàn bộ dữ liệu của bạn.
- **Không bấm "Đặt lại nguồn" / cài lại hệ điều hành VPS**: thao tác này xoá sạch máy chủ.
- Nên bật **sao lưu** hoặc tạo **ảnh chụp nhanh** VPS trong hPanel sau khi cài xong.
- Chứng chỉ HTTPS không lên? Mở cổng **80** và **443** ở **hPanel → VPS → Tường lửa**.
