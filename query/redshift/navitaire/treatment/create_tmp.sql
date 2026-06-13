CREATE
TEMP TABLE stg_treatment
(
    treatmentid                 bigint not null distkey
        primary key,
    clientcode                  varchar(7),
    samplingrandomnumber        double precision encode runlength,
    loggedutc                   timestamp,
    sourcecode                  varchar(7),
    tripfirsttraveldate         timestamp,
    paxtype                     varchar(7),
    channelid                   varchar(12),
    rolename                    varchar(64),
    triporiginlocationcode      varchar(7) encode bytedict,
    tripdestinationlocationcode varchar(7) encode bytedict,
    externalbookingid           varchar(36),
    numberofpassengers          integer encode delta,
    totalitineraryprice         double precision encode bytedict,
    fareclass                   varchar(8) encode bytedict,
    triptype                    integer,
    stage                       integer,
    valuetype                   varchar(16),
    requestedcurrency           varchar(16),
    sessionstartdatetime        timestamp
);