-- =====================================================================
-- V8. Rule và lịch trình tự động (chuẩn bị cho nhiệm vụ 11, 16)
--
-- 1. RuleEngine: mỗi ngưỡng một mã xử lý (ma_xu_ly_tren, ma_xu_ly_duoi),
--    nguồn dữ liệu của ngưỡng (SO_DO, PIN, MAT_KET_NOI) và loại cảm biến áp dụng.
-- 2. LichTrinhTuDong: giờ trong ngày theo giờ Việt Nam (TIME), ngày trong tuần,
--    mã xử lý lúc bắt đầu và lúc kết thúc.
-- 3. NhatKiCanhBao: mỗi (thiết bị, rule, loại cảnh báo) một cảnh báo đang mở,
--    lưu ngưỡng lúc phát cảnh báo.
-- 4. Trigger: chỉ gắn rule, lịch cho đúng loại thiết bị.
--
-- Mã xử lý vẫn là chuỗi, được kiểm tra theo bảng đăng ký trong backend (không CHECK trong CSDL),
-- nên thêm kiểu xử lý mới không cần migration.
-- =====================================================================

-- ---------------------------------------------------------------------
-- 1. RuleEngine
-- ---------------------------------------------------------------------
ALTER TABLE RuleEngine
    ADD COLUMN nguon_du_lieu ENUM('SO_DO', 'PIN', 'MAT_KET_NOI') NOT NULL DEFAULT 'SO_DO' AFTER thong_tin_mo_ta,
    ADD COLUMN ma_phan_loai_thiet_bi INT NULL AFTER nguon_du_lieu,     -- loại cảm biến của ngưỡng (nguồn SO_DO)
    ADD COLUMN ma_xu_ly_tren VARCHAR(50) NULL AFTER gioi_han_tren,
    ADD COLUMN ma_xu_ly_duoi VARCHAR(50) NULL AFTER gioi_han_duoi;

-- Chuyển mã xử lý cũ sang hai cột mới
UPDATE RuleEngine
SET nguon_du_lieu = CASE ma_xu_ly
        WHEN 'CANH_BAO_PIN_YEU' THEN 'PIN'
        WHEN 'CANH_BAO_MAT_KET_NOI' THEN 'MAT_KET_NOI'
        ELSE 'SO_DO'
    END,
    ma_xu_ly_tren = CASE
        WHEN gioi_han_tren IS NULL THEN NULL
        WHEN ma_xu_ly = 'BAT_KHI_VUOT_NGUONG_TREN' THEN 'BAT_THIET_BI'
        ELSE 'CANH_BAO'
    END,
    ma_xu_ly_duoi = CASE
        WHEN gioi_han_duoi IS NULL THEN NULL
        ELSE 'CANH_BAO'
    END;

-- Loại cảm biến của các rule danh mục (V3, V4)
UPDATE RuleEngine SET ma_phan_loai_thiet_bi = 1 WHERE ma_rule IN (1, 2, 4, 5) AND nguon_du_lieu = 'SO_DO';
UPDATE RuleEngine SET ma_phan_loai_thiet_bi = 2 WHERE ma_rule = 3 AND nguon_du_lieu = 'SO_DO';
UPDATE RuleEngine SET ma_phan_loai_thiet_bi = 5 WHERE ma_rule = 7 AND nguon_du_lieu = 'SO_DO';
-- Rule khác (nếu có): lấy loại của cảm biến đang được gắn
UPDATE RuleEngine r
SET r.ma_phan_loai_thiet_bi = (
    SELECT MIN(tb.ma_phan_loai)
    FROM ThietLapRule tl
    JOIN ThietBiIot tb ON tb.ma_thiet_bi = tl.ma_thiet_bi
    JOIN PhanLoaiThietBi pl ON pl.ma_phan_loai_thiet_bi = tb.ma_phan_loai
    WHERE tl.ma_rule = r.ma_rule AND pl.don_vi_do IS NOT NULL
)
WHERE r.nguon_du_lieu = 'SO_DO' AND r.ma_phan_loai_thiet_bi IS NULL;

ALTER TABLE RuleEngine
    DROP COLUMN ma_xu_ly,
    ADD CONSTRAINT RuleEngine_PhanLoaiThietBi
        FOREIGN KEY (ma_phan_loai_thiet_bi) REFERENCES PhanLoaiThietBi (ma_phan_loai_thiet_bi),
    -- Có ngưỡng thì phải có mã xử lý và ngược lại
    ADD CONSTRAINT RuleEngine_chk_NguongTren_MaXuLy
        CHECK ((gioi_han_tren IS NULL) = (ma_xu_ly_tren IS NULL)),
    ADD CONSTRAINT RuleEngine_chk_NguongDuoi_MaXuLy
        CHECK ((gioi_han_duoi IS NULL) = (ma_xu_ly_duoi IS NULL)),
    -- Ngưỡng theo số đo phải ghi loại cảm biến; pin và mất kết nối thì không
    ADD CONSTRAINT RuleEngine_chk_NguonDuLieu_PhanLoai
        CHECK ((nguon_du_lieu = 'SO_DO') = (ma_phan_loai_thiet_bi IS NOT NULL));

-- ---------------------------------------------------------------------
-- 2. LichTrinhTuDong: giờ Việt Nam trong ngày, ngày trong tuần, mã xử lý hai mốc
--    Kết thúc nhỏ hơn bắt đầu: lịch qua đêm. Ngày trong tuần tính theo giờ bắt đầu.
-- ---------------------------------------------------------------------
ALTER TABLE LichTrinhTuDong
    DROP CHECK LichTrinhTuDong_chk_ThoiGianKetThuc_ThoiGianBatDau,
    ADD COLUMN thoi_gian_trong_tuan SET('T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN')
        NOT NULL DEFAULT 'T2,T3,T4,T5,T6,T7,CN' AFTER thoi_gian_ket_thuc,
    ADD COLUMN ma_xu_ly_bat_dau VARCHAR(50) NULL AFTER thoi_gian_trong_tuan,
    ADD COLUMN ma_xu_ly_ket_thuc VARCHAR(50) NULL AFTER ma_xu_ly_bat_dau;

UPDATE LichTrinhTuDong
SET ma_xu_ly_bat_dau = CASE WHEN ma_xu_ly LIKE 'TAT%' THEN 'TAT_THIET_BI' ELSE 'BAT_THIET_BI' END,
    ma_xu_ly_ket_thuc = CASE WHEN ma_xu_ly LIKE 'TAT%' THEN 'KHOI_PHUC' ELSE 'TAT_THIET_BI' END;

-- DATETIME → TIME giữ phần giờ ('2026-01-02 06:00:00' → '06:00:00')
ALTER TABLE LichTrinhTuDong
    MODIFY COLUMN thoi_gian_bat_dau TIME NOT NULL,
    MODIFY COLUMN thoi_gian_ket_thuc TIME NOT NULL,
    MODIFY COLUMN ma_xu_ly_bat_dau VARCHAR(50) NOT NULL,
    MODIFY COLUMN ma_xu_ly_ket_thuc VARCHAR(50) NOT NULL,
    DROP COLUMN ma_xu_ly,
    ADD CONSTRAINT LichTrinhTuDong_chk_ThoiGianKetThuc_ThoiGianBatDau
        CHECK (thoi_gian_ket_thuc <> thoi_gian_bat_dau),
    ADD CONSTRAINT LichTrinhTuDong_chk_NgayTrongTuan
        CHECK (thoi_gian_trong_tuan <> '');

-- ---------------------------------------------------------------------
-- 3. NhatKiCanhBao
--    Thêm UNIQUE mới trước rồi mới bỏ UNIQUE cũ: khóa ngoại NhatKiCanhBao_ThietBiIot
--    cần một chỉ mục bắt đầu bằng ma_thiet_bi.
-- ---------------------------------------------------------------------
ALTER TABLE NhatKiCanhBao
    ADD COLUMN nguong_canh_bao DOUBLE NULL AFTER gia_tri_canh_bao,     -- ngưỡng lúc phát (cảnh báo theo rule)
    ADD CONSTRAINT NhatKiCanhBao_uq_CanhBaoMo_Loai UNIQUE (ma_thiet_bi, ma_rule, ma_canh_bao, canh_bao_mo);
ALTER TABLE NhatKiCanhBao DROP INDEX NhatKiCanhBao_uq_CanhBaoMo;

-- Cảnh báo cũ theo rule: ghi ngưỡng hiện tại của rule làm ngưỡng lúc phát
UPDATE NhatKiCanhBao nk
JOIN RuleEngine r ON r.ma_rule = nk.ma_rule
SET nk.nguong_canh_bao = CASE nk.ma_canh_bao
        WHEN 1 THEN r.gioi_han_tren
        WHEN 2 THEN r.gioi_han_duoi
        WHEN 5 THEN r.gioi_han_duoi
    END
WHERE nk.nguong_canh_bao IS NULL;

-- ---------------------------------------------------------------------
-- 4. Trigger: gắn đúng loại thiết bị
--    - Rule mất kết nối là cấu hình hệ thống, không gắn cho thiết bị.
--    - Rule theo số đo chỉ gắn cho cảm biến cùng loại (thiết bị điều khiển: backend kiểm tra theo mã xử lý).
--    - Lịch tự động chỉ gắn cho thiết bị điều khiển (loại không có đơn vị đo).
-- ---------------------------------------------------------------------
DROP TRIGGER IF EXISTS ThietLapRule_BI_kiem_tra_loai_thiet_bi;
DROP TRIGGER IF EXISTS ThietLapRule_BU_kiem_tra_loai_thiet_bi;
DROP TRIGGER IF EXISTS ThietLapLich_BI_kiem_tra_loai_thiet_bi;
DROP TRIGGER IF EXISTS ThietLapLich_BU_kiem_tra_loai_thiet_bi;
DROP TRIGGER IF EXISTS RuleEngine_BU_kiem_tra_loai_thiet_bi;

DELIMITER $$

CREATE TRIGGER ThietLapRule_BI_kiem_tra_loai_thiet_bi
BEFORE INSERT ON ThietLapRule
FOR EACH ROW
BEGIN
    DECLARE v_nguon VARCHAR(20);
    DECLARE v_loai_rule INT;
    DECLARE v_loai_tb INT;
    DECLARE v_don_vi VARCHAR(20);
    SELECT nguon_du_lieu, ma_phan_loai_thiet_bi INTO v_nguon, v_loai_rule
    FROM RuleEngine WHERE ma_rule = NEW.ma_rule;
    SELECT tb.ma_phan_loai, pl.don_vi_do INTO v_loai_tb, v_don_vi
    FROM ThietBiIot tb JOIN PhanLoaiThietBi pl ON pl.ma_phan_loai_thiet_bi = tb.ma_phan_loai
    WHERE tb.ma_thiet_bi = NEW.ma_thiet_bi;
    IF v_nguon = 'MAT_KET_NOI' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Rule mất kết nối là cấu hình hệ thống, không gắn cho thiết bị';
    END IF;
    IF v_nguon = 'SO_DO' AND v_don_vi IS NOT NULL AND NOT (v_loai_tb <=> v_loai_rule) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Rule không áp dụng cho loại cảm biến này';
    END IF;
END$$

CREATE TRIGGER ThietLapRule_BU_kiem_tra_loai_thiet_bi
BEFORE UPDATE ON ThietLapRule
FOR EACH ROW
BEGIN
    DECLARE v_nguon VARCHAR(20);
    DECLARE v_loai_rule INT;
    DECLARE v_loai_tb INT;
    DECLARE v_don_vi VARCHAR(20);
    SELECT nguon_du_lieu, ma_phan_loai_thiet_bi INTO v_nguon, v_loai_rule
    FROM RuleEngine WHERE ma_rule = NEW.ma_rule;
    SELECT tb.ma_phan_loai, pl.don_vi_do INTO v_loai_tb, v_don_vi
    FROM ThietBiIot tb JOIN PhanLoaiThietBi pl ON pl.ma_phan_loai_thiet_bi = tb.ma_phan_loai
    WHERE tb.ma_thiet_bi = NEW.ma_thiet_bi;
    IF v_nguon = 'MAT_KET_NOI' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Rule mất kết nối là cấu hình hệ thống, không gắn cho thiết bị';
    END IF;
    IF v_nguon = 'SO_DO' AND v_don_vi IS NOT NULL AND NOT (v_loai_tb <=> v_loai_rule) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Rule không áp dụng cho loại cảm biến này';
    END IF;
END$$

CREATE TRIGGER ThietLapLich_BI_kiem_tra_loai_thiet_bi
BEFORE INSERT ON ThietLapLich
FOR EACH ROW
BEGIN
    IF EXISTS (
        SELECT 1 FROM ThietBiIot tb JOIN PhanLoaiThietBi pl ON pl.ma_phan_loai_thiet_bi = tb.ma_phan_loai
        WHERE tb.ma_thiet_bi = NEW.ma_thiet_bi AND pl.don_vi_do IS NOT NULL
    ) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Lịch tự động chỉ gắn cho thiết bị điều khiển';
    END IF;
END$$

CREATE TRIGGER ThietLapLich_BU_kiem_tra_loai_thiet_bi
BEFORE UPDATE ON ThietLapLich
FOR EACH ROW
BEGIN
    IF EXISTS (
        SELECT 1 FROM ThietBiIot tb JOIN PhanLoaiThietBi pl ON pl.ma_phan_loai_thiet_bi = tb.ma_phan_loai
        WHERE tb.ma_thiet_bi = NEW.ma_thiet_bi AND pl.don_vi_do IS NOT NULL
    ) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Lịch tự động chỉ gắn cho thiết bị điều khiển';
    END IF;
END$$

-- Đổi nguồn dữ liệu hoặc loại cảm biến của rule đang gắn không được làm sai các dòng gắn hiện có
CREATE TRIGGER RuleEngine_BU_kiem_tra_loai_thiet_bi
BEFORE UPDATE ON RuleEngine
FOR EACH ROW
BEGIN
    IF NEW.nguon_du_lieu = 'MAT_KET_NOI' AND OLD.nguon_du_lieu <> 'MAT_KET_NOI'
       AND EXISTS (SELECT 1 FROM ThietLapRule WHERE ma_rule = NEW.ma_rule) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Rule đang gắn cho thiết bị, không đổi thành rule mất kết nối được';
    END IF;
    IF NEW.nguon_du_lieu = 'SO_DO' AND EXISTS (
        SELECT 1 FROM ThietLapRule tl
        JOIN ThietBiIot tb ON tb.ma_thiet_bi = tl.ma_thiet_bi
        JOIN PhanLoaiThietBi pl ON pl.ma_phan_loai_thiet_bi = tb.ma_phan_loai
        WHERE tl.ma_rule = NEW.ma_rule AND pl.don_vi_do IS NOT NULL
          AND NOT (tb.ma_phan_loai <=> NEW.ma_phan_loai_thiet_bi)
    ) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Rule đang gắn cho cảm biến loại khác, không đổi loại được';
    END IF;
END$$

DELIMITER ;