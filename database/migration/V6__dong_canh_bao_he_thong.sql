-- =====================================================================
-- V6: Cho phép hệ thống tự đóng cảnh báo không gắn rule
--
-- Cảnh báo không có rule (ma_rule IS NULL: mất tín hiệu, không phản hồi) do
-- backend tự phát hiện, nên cũng được backend tự đóng khi sự cố hết
-- (ví dụ thiết bị gửi dữ liệu trở lại, nhiệm vụ 17.1) mà không cần người xử lý.
-- Cảnh báo theo rule vẫn bắt buộc có người xử lý như V2.
--
-- Thay ràng buộc NhatKiCanhBao_chk_DaXuLy_NguoiXuLy của V2 (không sửa file V2).
-- =====================================================================

ALTER TABLE NhatKiCanhBao
    DROP CHECK NhatKiCanhBao_chk_DaXuLy_NguoiXuLy;

-- Đã xử lý thì phải có thời gian xử lý; phải có người xử lý, trừ cảnh báo không gắn rule
ALTER TABLE NhatKiCanhBao
    ADD CONSTRAINT NhatKiCanhBao_chk_DaXuLy_NguoiXuLy
        CHECK (
            trang_thai_xu_ly <> 'DA_XU_LY'
            OR (
                thoi_gian_xu_ly IS NOT NULL
                AND (ma_nguoi_dung IS NOT NULL OR ma_rule IS NULL)
            )
        );
