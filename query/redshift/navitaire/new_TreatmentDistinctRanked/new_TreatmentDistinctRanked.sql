BEGIN
TRANSACTION;

LOCK TABLE navitaire.new_treatmentdistinctranked;

DELETE
FROM stg_new_treatmentdistinctranked  USING navitaire.new_treatmentdistinctranked
WHERE stg_new_treatmentdistinctranked.mintreatmentid=navitaire.new_treatmentdistinctranked.mintreatmentid;

INSERT
INTO navitaire.new_treatmentdistinctranked
SELECT *
FROM stg_new_treatmentdistinctranked stg;

END
TRANSACTION;

