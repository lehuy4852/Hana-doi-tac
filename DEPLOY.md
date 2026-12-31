# Cài Hana trên máy chủ (VPS)

***Tiếng Việt** · [English](DEPLOY.en.md)*

> **An toàn:** Hana chạy trợ lý AI với toàn quyền trong máy chủ, nên luôn bắt đăng nhập. Tạo tài khoản quản trị ngay sau khi cài.

## Cài trên Hostinger

Vào **hPanel → VPS → Trình quản lý Docker → Soạn thảo từ URL**, dán link rồi bấm **Triển khai**:

```
https://raw.githubusercontent.com/lehuy4852/Hana-doi-tac/main/hana-hostinger.yml
```

Từng bước chi tiết: [Hướng dẫn cài Hana](HUONG-DAN-CAI-HANA.md).

## Cài trên VPS khác

Máy cần có Docker. Chạy trong một thư mục trống:

```bash
curl -fsSL https://raw.githubusercontent.com/lehuy4852/Hana-doi-tac/main/hana-hostinger.yml -o docker-compose.yml
docker compose up -d
```

Mở `http://<IP-VPS>:7777` và tạo tài khoản quản trị.

## Ô Environment

Tất cả đều tuỳ chọn. Để trống vẫn chạy.

| Biến | Dùng để |
|---|---|
| `DOMAIN_NAME` | Tên miền riêng, ví dụ `hana.tencuaban.com` |
| `HANA_ADMIN_USER` | Tên đăng nhập quản trị, mặc định `admin` |
| `HANA_ADMIN_PASSWORD` | Mật khẩu quản trị, đặt sẵn hoặc đặt lại khi quên |
| `HANA_AUTO_UPDATE` | `true` để Hana tự cập nhật mỗi ngày |
| `HANA_NAME`, `HANA_HOST_PORT` | Cài nhiều bản trên một VPS: mỗi bản một tên và một cổng |

## Tên miền và HTTPS

1. Tạo **bản ghi A** trỏ tên miền về IP của VPS.
2. Trong Hana: **Cài đặt → Tên miền & SSL**, nhập tên miền rồi bấm **Lưu & kiểm tra**.
3. Thêm `DOMAIN_NAME=hana.tencuaban.com` vào ô **Environment** rồi **Triển khai** lại.
4. Cổng 80 và 443 phải mở trong tường lửa của VPS.

Xem thêm [Thương hiệu & tên miền riêng](docs/15-thuong-hieu-ten-mien.md).

## Cập nhật

Trong Hana bấm **Cập nhật**. Không thấy nút thì bấm **Triển khai** lại trong Trình quản lý Docker, hoặc trên VPS khác chạy `docker compose up -d --pull always`. Bản cài cũ chưa bật Watchtower: `docker compose --profile update up -d`.

Muốn khỏi bấm nút, đặt `HANA_AUTO_UPDATE=true`. Hana sẽ tự khởi động lại mỗi khi có bản mới.

Dữ liệu giữ nguyên khi cập nhật. **Không xoá** hai ổ `hana-data`, `hana-brains` và **không cài lại hệ điều hành**.

## Quên mật khẩu

Đặt `HANA_ADMIN_PASSWORD` bằng mật khẩu mới (từ 8 ký tự) trong ô Environment, **Triển khai** lại, đăng nhập, rồi xoá dòng đó và triển khai lần nữa. Chi tiết: [Bảo mật tài khoản](docs/14-bao-mat-tai-khoan.md).
