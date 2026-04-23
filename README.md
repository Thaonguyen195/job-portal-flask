# CareerHub v5 - Cổng thông tin việc làm Flask + MySQL

Đây là bản nâng cấp tập trung vào đúng quyền theo vai trò và câu chữ gần với website tuyển dụng thực tế hơn.

## 1. Vai trò và chức năng

### Khách vãng lai
- Xem trang chủ
- Xem danh sách việc làm
- Tìm kiếm và lọc việc làm
- Xem chi tiết tin tuyển dụng
- Đăng ký / đăng nhập

### Ứng viên
- Cập nhật thông tin cá nhân và hồ sơ ứng viên
- Quản lý kỹ năng cá nhân
- Tạo, cập nhật, xóa CV
- Tải CV PDF/DOC/DOCX
- Nhận kết quả trích xuất thông tin từ CV
- Lưu việc làm quan tâm
- Nộp hồ sơ ứng tuyển
- Theo dõi trạng thái và lịch sử ứng tuyển
- Nhận việc làm phù hợp
- Xem thông báo hệ thống

### Nhà tuyển dụng
- Cập nhật hồ sơ doanh nghiệp
- Đăng, sửa, đóng, mở lại, xóa tin tuyển dụng
- Quản lý danh sách tin tuyển dụng
- Xem danh sách ứng viên nộp hồ sơ
- Xem chi tiết hồ sơ ứng viên và CV
- Lọc ứng viên theo kỹ năng, địa điểm
- Đề xuất ứng viên theo vị trí tuyển dụng
- Cập nhật trạng thái hồ sơ ứng tuyển

### Quản trị viên
- Quản lý tài khoản người dùng
- Quản lý ứng viên và doanh nghiệp
- Khóa / mở khóa / xóa tài khoản
- Cập nhật tài khoản và phân quyền
- Quản lý tin tuyển dụng
- Duyệt / ẩn / xóa tin tuyển dụng
- Quản lý danh mục công việc
- Quản lý kỹ năng
- Theo dõi hồ sơ ứng tuyển
- Quản lý CV và thông tin đọc từ CV
- Nhật ký hoạt động
- Nội dung trang chủ trang chủ

## 2. Cách chạy nhanh

```powershell
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
python seed.py
python run.py
```

Mở trình duyệt tại `http://127.0.0.1:5000`.

## 3. Tài khoản mẫu
- admin@example.com / 123456
- candidate@example.com / 123456
- employer@example.com / 123456

## 4. Ghi chú
- Hệ thống ưu tiên tách chức năng đúng theo từng vai trò.
- Câu chữ giao diện đã được chỉnh theo kiểu website tuyển dụng, hạn chế các cụm từ máy móc.
- Có thể chạy nhanh với SQLite trong `instance/job_portal.db`, hoặc cấu hình MySQL qua `.env`.


## Điểm nổi bật

- Ứng viên tải CV lên và xem ngay **Thông tin đọc từ CV**.
- Hỗ trợ đọc file **PDF, DOC, DOCX** nếu đã cài đủ thư viện trong `requirements.txt`.
- Có nút **Cập nhật hồ sơ từ CV** để đổ dữ liệu vào hồ sơ ứng viên.
