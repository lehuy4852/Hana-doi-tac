# Nhật ký cập nhật

***Tiếng Việt** · [English](CHANGELOG.en.md)*

Lịch sử phiên bản Hana. Bản mới nhất ở trên cùng. Xem ngay trong app tại **Cài đặt → Cập nhật**.

Định dạng: mỗi phiên bản là một khối `## [x.y.z] - ngày`, bên dưới nhóm thay đổi theo `### Thêm mới / Sửa lỗi / Cải thiện / Bảo mật`.

## [1.3.0] - 2026-12-31
### Bảo mật
- **Gói cài không còn mang mã đọc được.** Phần máy chủ được biên dịch, giao diện được nén lại, nên người mở gói cài ra không đọc được mã. Hana chạy y như cũ.
- **Cập nhật qua kho cài đặt riêng.** File cài, số phiên bản và nhật ký cập nhật nằm ở kho công khai `lehuy4852/Hana-cai-dat`. Link cài mới: `https://raw.githubusercontent.com/lehuy4852/Hana-cai-dat/main/hana-hostinger.yml`. Máy đã cài không cần làm gì, vẫn bấm Cập nhật như cũ.

## [1.2.0] - 2026-12-31
### Thêm mới
- **Mỗi nhân viên một tài khoản riêng.** Vào Nâng cao → Phân quyền nhân sự → Thêm nhân viên tự chủ. Người đó đăng nhập ở `/staff`, tự nối nick Zalo, tự tạo và dạy trợ lý, tự bật bot. Bạn thấy hết trợ lý, nick Zalo và lịch sử thay đổi của từng người, bỏ được từng quyền, dừng bot hoặc khoá tài khoản bất cứ lúc nào. Nhân viên không thấy bộ não khác, Fanpage hay cài đặt.
- **Trợ lý Zalo đọc được bình chọn trong nhóm.** Hỏi là biết ai chọn lựa chọn nào và ai chưa chọn.
- **Chi phí theo từng trợ lý.** Trang Mức dùng cho biết mỗi trợ lý dùng bao nhiêu.

## [1.1.1] - 2026-12-31
### Sửa lỗi
- **Nút Hướng dẫn mở được.** Các link hướng dẫn trong Hana trước đây dẫn tới trang không tồn tại. Giờ hướng dẫn mở ngay trong Hana và luôn khớp với phiên bản đang chạy.
- **Lệnh nâng cao chạy được.** Lệnh lùi phiên bản và lệnh lấy lại file cài trỏ đúng gói Hana. Lệnh gõ trong terminal nay là `hana`; lệnh cũ vẫn chạy.
- **Bộ hướng dẫn dùng đúng tên Hana.** Phần cài đặt được viết lại gọn theo đúng cách cài Hana.

## [1.1.0] - 2026-12-25
### Thêm mới
- **Trang Đăng bài: tự đăng lên Page từ link Google Drive.** Dán link thư mục Drive cho từng Page một lần. Mỗi thư mục con là một bài, tên thư mục là ngày giờ đăng (ví dụ `26-12 19h00`), bên trong có ảnh hoặc một video kèm file caption. Hana quét 15 phút một lần, hiện lịch theo Page rồi tự đăng đúng giờ. Bài thiếu giờ, thiếu caption hoặc thiếu ảnh không bị đăng và được báo kèm cách sửa.
- **Báo vào nhóm Zalo khi Page cần người.** Khách phàn nàn hoặc hỏi điều trợ lý không trả lời được thì Hana gửi khách câu xin chờ, dừng trợ lý ở cuộc chat đó và báo vào nhóm Zalo bạn chọn. Bật ở trang Đăng bài, thẻ Trợ lý Zalo.
- **Trợ lý Zalo quản lý nhóm.** Xem, thêm, kích thành viên, tạo và xoá nhắc hẹn, tag tất cả hoặc từng người.
### Sửa lỗi
- **Máy mới cài không còn hiện mã lạ ở dải báo đỏ.** Khi chưa nối bộ não AI, dải báo ghi đúng câu "Chưa kết nối Model AI - bấm để kết nối".
- **Việc hẹn giờ luôn chạy đúng bộ não đã tạo ra nó.** Trước đây lịch của một bộ não có thể chạy nhầm khi bạn đang mở bộ não khác, làm trợ lý mất công cụ Zalo và không đọc được tài liệu.
- **Hana hiện đúng tên Hana ở mọi chỗ.** Dòng ghi việc trợ lý đang làm trong khung chat, bảng thông tin lúc cài trên Hostinger, lời nhắc quên mật khẩu và các câu báo lỗi không còn tên cũ.
- **Quên mật khẩu trên máy chủ: hướng dẫn ghi đúng tên biến.** Ô Environment dùng `HANA_ADMIN_USER` và `HANA_ADMIN_PASSWORD`. Tên cũ ai đang dùng vẫn chạy.

## [1.0.0] - 2026-12-01
### Thêm mới
- **Trang chủ việc làm sẵn.** Mở Hana là thấy ô gõ việc và các thẻ việc hay dùng: báo cáo đơn, viết bài đăng, xem hiệu quả quảng cáo, theo dõi trang đối thủ, tóm tắt video, trả lời khách.
- **Thanh bên gọn còn năm mục.** Trang chủ, Trò chuyện, Đội AI, Việc, Kết nối. Phần còn lại nằm trong nhóm Nâng cao.
