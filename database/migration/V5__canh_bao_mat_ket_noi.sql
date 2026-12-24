-- Ngưỡng mất tín hiệu lưu trong RuleEngine (gioi_han_tren = số giây)
INSERT INTO RuleEngine (ten_rule, thong_tin_mo_ta, gioi_han_tren, gioi_han_duoi, ma_xu_ly)
VALUES (
    'Cảnh báo mất kết nối',
    'Chuyển thiết bị sang MAT_KET_NOI khi quá thời gian không gửi dữ liệu (giây)',
    300,
    NULL,
    'CANH_BAO_MAT_KET_NOI'
);

-- Cho phép hệ thống tự đóng cảnh báo mất kết nối (ma_canh_bao = 3) mà không cần ma_nguoi_dung
ALTER TABLE NhatKiCanhBao
    DROP CHECK NhatKiCanhBao_chk_DaXuLy_NguoiXuLy,
    ADD CONSTRAINT NhatKiCanhBao_chk_DaXuLy_NguoiXuLy
        CHECK (
            trang_thai_xu_ly <> 'DA_XU_LY'
            OR (thoi_gian_xu_ly IS NOT NULL AND (ma_nguoi_dung IS NOT NULL OR ma_canh_bao = 3))
        );