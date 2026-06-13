BEGIN
TRANSACTION;

DELETE
FROM stg_treatmentdistintctranked  USING navitaire.treatmentdistintctranked
WHERE stg_treatmentdistintctranked.mintreatmentid=navitaire.treatmentdistintctranked.mintreatmentid;

INSERT
INTO navitaire.treatmentdistintctranked
SELECT *
FROM stg_treatmentdistintctranked stg;

END
TRANSACTION;

