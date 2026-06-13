SELECT
    TreatmentIDLook,
    TreatmentProductSequence,
    TreatmentRanked,
    TreatmentIDBook,
    QuantityBooked,
    FinalStage,
    ProductID,
    ProductName,
    AmountReport,
    CurrencyCodeReport,
    Amount,
    OriginalPrice,
    CurrencyCode,
    QuantityAvailable,
    CalculatedFrom,
    GroupCode,
    TreatmentOrdinal,
    TreatmentIDLookByProduct,
    OfferCode,
    OptimizedPoints
FROM  AnalyticsDW.TreatmentProductRanked
WHERE {0};