-- =====================================================================
-- V10: GHI NHẬT KÍ CÁC MỐC LỊCH TỰ ĐỘNG KHÔNG CẦN GỬI LỆNH (nhiệm vụ 16)
--
-- Lịch trình tự động chỉ gửi lệnh khi giá trị điều khiển hiện tại khác giá trị cần đặt.
-- Trước V10, các mốc không gửi lệnh không để lại dấu vết nào. Từ V10, mỗi mốc như vậy được
-- ghi một dòng NhatKiThaoTac với ket_qua_thao_tac = 'BO_QUA' và lý do trong ghi_chu, để:
--   - truy vết đầy đủ mỗi lần lịch chạy (mốc bắt đầu và mốc kết thúc);
--   - backend biết mốc nào đã xong chỉ bằng nhật kí, kể cả sau khi khởi động lại.
--
-- Dòng BO_QUA: thong_so_goc = giá trị hiện tại (NULL thì trigger V7 điền như lệnh thường),
-- thong_so_moi = giá trị lịch muốn đặt. Trigger V7 chỉ đọc lệnh THANH_CONG nên dòng BO_QUA
-- không làm đổi "giá trị đã biết" của thiết bị.
-- =====================================================================

ALTER TABLE NhatKiThaoTac
    MODIFY ket_qua_thao_tac ENUM('THANH_CONG','THAT_BAI','HET_THOI_GIAN','BO_QUA'),
    ADD COLUMN ghi_chu VARCHAR(255) NULL AFTER ket_qua_thao_tac;

-- BO_QUA phải có lý do, và chỉ lịch trình tự động ghi BO_QUA
ALTER TABLE NhatKiThaoTac
    ADD CONSTRAINT NhatKiThaoTac_chk_BoQua_GhiChu
        CHECK (ket_qua_thao_tac <> 'BO_QUA' OR ghi_chu IS NOT NULL),
    ADD CONSTRAINT NhatKiThaoTac_chk_BoQua_LichTrinh
        CHECK (ket_qua_thao_tac <> 'BO_QUA' OR ma_lich_trinh IS NOT NULL);