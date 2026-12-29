-- =====================================================================
-- V9. Đánh dấu rule, lịch trình mẫu (nhiệm vụ 11, 16)
--
-- Không có cột nhà kho, phạm vi của rule/lịch suy ra từ thiết bị đang gắn (ThietLapRule, ThietLapLich).
-- la_mau tách hai loại:
--   - la_mau = TRUE: mẫu chuẩn của hệ thống (dữ liệu danh mục từ migration). Mọi tổ chức thấy và gắn được,
--     không ai sửa, xóa được qua API; gỡ hết thiết bị thì mẫu vẫn còn.
--   - la_mau = FALSE: do người dùng tạo qua API. Chỉ người có thiết bị đang gắn trong phạm vi mới thấy;
--     gỡ thiết bị cuối cùng thì backend tự xóa (nếu chưa có lịch sử) hoặc ẩn đi (nếu đã có lịch sử).
-- =====================================================================

ALTER TABLE RuleEngine
    ADD COLUMN la_mau BOOLEAN NOT NULL DEFAULT FALSE AFTER thong_tin_mo_ta;
ALTER TABLE LichTrinhTuDong
    ADD COLUMN la_mau BOOLEAN NOT NULL DEFAULT FALSE AFTER thong_tin_mo_ta;

-- Rule danh mục (V3, V4) và rule mất kết nối (V5); lịch danh mục (V3)
UPDATE RuleEngine SET la_mau = TRUE WHERE ma_rule BETWEEN 1 AND 7 OR nguon_du_lieu = 'MAT_KET_NOI';
UPDATE LichTrinhTuDong SET la_mau = TRUE WHERE ma_lich_trinh IN (1, 2);