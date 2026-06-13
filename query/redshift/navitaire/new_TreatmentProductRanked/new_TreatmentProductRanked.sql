BEGIN
TRANSACTION;

LOCK TABLE navitaire.new_treatmentproductranked;

DELETE
FROM stg_new_treatmentproductranked  USING navitaire.new_treatmentproductranked
WHERE stg_new_treatmentproductranked.TreatmentIDLook=navitaire.new_treatmentproductranked.TreatmentIDLook;

INSERT
INTO navitaire.new_treatmentproductranked
SELECT *
FROM stg_new_treatmentproductranked stg;

END
TRANSACTION;