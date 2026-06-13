BEGIN
TRANSACTION;

DELETE
FROM stg_treatment  USING navitaire.treatment
WHERE stg_treatment.treatmentid=navitaire.treatment.treatmentid;

INSERT
INTO navitaire.treatment
SELECT *
FROM stg_treatment stg;

END
TRANSACTION;

