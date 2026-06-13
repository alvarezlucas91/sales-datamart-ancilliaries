COPY
{0}
FROM '{1}{4}/'
credentials 'aws_iam_role=arn:aws:iam::123456789012:role/company-redshift-role'
delimiter '|'
NULL as ''
IGNOREBLANKLINES
IGNOREHEADER 1
CSV QUOTE  '"'
dateformat 'YYYY-MM-DD HH:MI:SS.MS'
ENCODING UTF8
GZIP;