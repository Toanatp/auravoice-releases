# AuraVoice Studio Releases

Kho lưu trữ này chứa các artefact phát hành công khai (appcast, bộ cài đặt, chữ ký) cho ứng dụng AuraVoice Studio. Mã nguồn và quá trình build nằm trong repo private.

## Bắt đầu nhanh

### Bước 1: Tạo cặp key Ed25519 (chỉ làm 1 lần)
```powershell
cd auravoice-releases
pip install pynacl
python generate_keys.py
```

Script sẽ tạo ra:
- `update_private_key.pem` - Private key để ký (GIỮ BÍ MẬT!)
- `update_public_key.pem` - Public key để verify (nhúng vào app)

### Bước 2: Cấu hình app chính
Copy public key vào `config/update_config.json`:
```json
{
  "enabled": true,
  "appcast_url": "https://raw.githubusercontent.com/YourUsername/auravoice-releases/main/appcast.xml",
  "eddsa_public_key": "YOUR_PUBLIC_KEY_BASE64_HERE"
}
```

### Bước 3: Sử dụng Release Manager
```powershell
python release_manager.py
```

## Cấu trúc thư mục

```
auravoice-releases/
├── appcast.xml                    # Feed Sparkle cho auto-update
├── release_manager.py             # GUI tool quản lý release
├── generate_keys.py               # Script tạo cặp key Ed25519
├── update_private_key.pem         # Private key để ký update (KHÔNG commit!)
├── update_public_key.pem          # Public key để verify update
├── auravoice_file_update/         # Thư mục chứa files update
│   ├── manifest.json              # Manifest mô tả các files cần update
│   ├── files/                     # Thư mục chứa các files mới
│   └── auravoice_update.avu       # Package update đã đóng gói
└── releases/                      # Lưu trữ các phiên bản cũ (tùy chọn)
    └── 2.0.0/
        ├── auravoice_update.avu
        └── auravoice_update.avu.sha256
```

## Quy trình phát hành

### Bước 1: Chuẩn bị files update
1. Copy các files cần update vào `auravoice_file_update/files/`
2. Cấu trúc thư mục trong `files/` phải giống với cấu trúc trong app gốc

### Bước 2: Sử dụng Release Manager
```powershell
cd auravoice-releases
python release_manager.py
```

### Bước 3: Trong Release Manager GUI
1. **Nhập Version** - Điền version mới (ví dụ: 2.0.1)
2. **Chỉnh sửa Manifest** - Thêm/sửa các files cần update
3. **Bước 1: Tạo file .avu** - Đóng gói files thành package
4. **Bước 2: Tính SHA256** - Tính hash của package
5. **Bước 3: Ký file** - Ký package với private key
6. **Bước 4: Cập nhật appcast.xml** - Cập nhật thông tin release
7. **Bước 5: Commit & Push** - Push lên GitHub

### Bước 4: Upload lên GitHub Releases
1. Vào GitHub Releases và tạo release mới với tag = version
2. Upload file `.avu` vào release
3. Publish release

## Cấu hình trong App chính

Trong `config/update_config.json` của app AuraVoice Studio:
```json
{
  "enabled": true,
  "appcast_url": "https://raw.githubusercontent.com/YourUsername/auravoice-releases/main/appcast.xml",
  "eddsa_public_key": "YOUR_PUBLIC_KEY_BASE64"
}
```

## Lưu ý bảo mật

- **KHÔNG** commit `update_private_key.pem` lên public repository
- File này đã được thêm vào `.gitignore`
- Chỉ public key được nhúng vào app để verify updates
- Backup private key ở nơi an toàn

## Dependencies

```bash
pip install pynacl
```
