CREATE
TEMP TABLE stg_new_treatmentproductranked
(
    TreatmentIDLook bigint NOT NULL,
	TreatmentProductSequence smallint  NULL,
	TreatmentRanked int NULL,
	TreatmentIDBook bigint  NULL,
	QuantityBooked float  NULL,
	FinalStage smallint  NULL,
	ProductID int  NULL,
	ProductName varchar(128) NULL,
	AmountReport DOUBLE PRECISION NULL,
	CurrencyCodeReport varchar(3) NULL,
	Amount DOUBLE PRECISION  NULL,
	OriginalPrice DOUBLE PRECISION  NULL,
	CurrencyCode varchar(3)  NULL,
	QuantityAvailable int  NULL,
	CalculatedFrom smallint  NULL,
	GroupCode varchar(128)  NULL,
	TreatmentOrdinal smallint  NULL,
	TreatmentIDLookByProduct bigint NULL,
	OfferCode varchar(128) NULL,
	OptimizedPoints int NULL
);