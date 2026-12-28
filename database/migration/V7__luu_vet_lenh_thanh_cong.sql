-- thong_so_goc = giá trị của lệnh THÀNH CÔNG gần nhất (lệnh thất bại / hết giờ không làm đổi trạng thái đã biết)
DROP TRIGGER IF EXISTS NhatKiThaoTac_BI_luu_vet_du_lieu;

DELIMITER $$
CREATE TRIGGER NhatKiThaoTac_BI_luu_vet_du_lieu
BEFORE INSERT ON NhatKiThaoTac
FOR EACH ROW
BEGIN
    IF NEW.thong_so_goc IS NULL THEN
        SET NEW.thong_so_goc = (
            SELECT nk.thong_so_moi
            FROM NhatKiThaoTac nk
            WHERE nk.ma_thiet_bi = NEW.ma_thiet_bi
              AND nk.ket_qua_thao_tac = 'THANH_CONG'
            ORDER BY nk.thoi_gian_ghi DESC, nk.ma_nhat_ki_thao_tac DESC
            LIMIT 1
        );
    END IF;
END$$
DELIMITER ;