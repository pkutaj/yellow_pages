# Sampling data in ClickHouse

> Source: [Sampling data in ClickHouse (YouTube)](https://youtu.be/5vxsD7YYFvc)
>
> The video uses the UK price paid dataset (about 30M rows). This notebook replaces it with 500k generated rows so every cell runs in one embedded ClickHouse. Row counts and percentages will therefore differ from the numbers the speaker quotes.

## Intro and the dataset

[00:00](https://youtu.be/5vxsD7YYFvc?t=0)

- Native random sampling runs a query on a random fraction of the data.
- The speaker uses the UK price paid dataset from earlier videos.
- Here the dataset is synthetic: skewed counties, random postcodes, prices and dates.

```sql
CREATE TABLE uk_price_paid
(
    `price` UInt32,
    `date` Date,
    `postcode1` LowCardinality(String),
    `postcode2` LowCardinality(String),
    `type` Enum8('other' = 0, 'terraced' = 1, 'semi-detached' = 2, 'detached' = 3, 'flat' = 4),
    `is_new` UInt8,
    `duration` Enum8('unknown' = 0, 'freehold' = 1, 'leasehold' = 2),
    `addr1` String,
    `addr2` String,
    `street` LowCardinality(String),
    `locality` LowCardinality(String),
    `town` LowCardinality(String),
    `district` LowCardinality(String),
    `county` LowCardinality(String)
)
ENGINE = MergeTree
ORDER BY (postcode1, postcode2, addr1, addr2);
```

```sql
-- inline replacement for the external dataset
INSERT INTO uk_price_paid SELECT
    toUInt32((50000 + (sipHash64(n, 8) % 400000)) * if(county = 'GREATER LONDON', 2, 1)) AS price,
    toDate('2018-01-01') + toIntervalDay(sipHash64(n, 9) % 1500) AS date,
    concat(char(65 + (sipHash64(n, 1) % 26)), char(65 + (sipHash64(n, 2) % 26)), toString(1 + (sipHash64(n, 3) % 30))) AS postcode1,
    concat(toString(sipHash64(n, 4) % 10), char(65 + (sipHash64(n, 5) % 26)), char(65 + (sipHash64(n, 6) % 26))) AS postcode2,
    ['terraced', 'semi-detached', 'detached', 'flat', 'other'][1 + (sipHash64(n, 10) % 5)] AS type,
    toUInt8((sipHash64(n, 13) % 10) = 0) AS is_new,
    ['freehold', 'leasehold'][1 + (sipHash64(n, 14) % 2)] AS duration,
    toString(1 + (sipHash64(n, 11) % 200)) AS addr1,
    '' AS addr2,
    concat('STREET ', toString(sipHash64(n, 12) % 500)) AS street,
    '' AS locality,
    multiIf(county = 'GREATER LONDON', 'LONDON', county = 'GREATER MANCHESTER', 'MANCHESTER', county = 'WEST MIDLANDS', 'BIRMINGHAM', county = 'WEST YORKSHIRE', 'LEEDS', county = 'KENT', 'MAIDSTONE', 'CHELMSFORD') AS town,
    town AS district,
    county
FROM
(
    SELECT
        number AS n,
        multiIf((sipHash64(number, 7) % 100) < 35, 'GREATER LONDON', (sipHash64(number, 7) % 100) < 55, 'GREATER MANCHESTER', (sipHash64(number, 7) % 100) < 70, 'WEST MIDLANDS', (sipHash64(number, 7) % 100) < 82, 'WEST YORKSHIRE', (sipHash64(number, 7) % 100) < 92, 'KENT', 'ESSEX') AS county
    FROM numbers(500000)
);
```

```sql
DESCRIBE TABLE uk_price_paid;
```

## Counting rows and looking at one record

[00:16](https://youtu.be/5vxsD7YYFvc?t=16)

- The speaker counts the rows. The real dataset has just over 30 million.
- A single record shows the price, date, both postcode parts, property type and address columns.

```sql
SELECT count()
FROM uk_price_paid;
```

```sql
SELECT *
FROM uk_price_paid
LIMIT 1;
```

## What a sample key is

[00:31](https://youtu.be/5vxsD7YYFvc?t=31)

- Aggregating over all the data isn't fast enough, so the speaker wants to run aggregates on a sample.
- For that, a sample key must be specified when the table is created.
- A sample key is an expression that decides which rows are included in a sample.
- The key should be an unsigned integer, such as a hash.
- It should have high cardinality and distribute evenly across its range.

## SipHash64 on the postcodes

[00:46](https://youtu.be/5vxsD7YYFvc?t=46)

- `sipHash64` is a cryptographic hash function that returns a 64-bit value.
- The speaker hashes `postcode1` and `postcode2` together.
- The result shows the postcodes, their hash and how many times each postcode appears.

```sql
-- reconstructed
SELECT
    postcode1,
    postcode2,
    sipHash64(postcode1, postcode2) AS hash,
    count() AS c
FROM uk_price_paid
GROUP BY
    postcode1,
    postcode2
ORDER BY c DESC
LIMIT 10;
```

## How evenly does the hash spread?

[01:02](https://youtu.be/5vxsD7YYFvc?t=62)

- The hashes are rounded down into 10 buckets, and each bucket should hold about 10% of the values.
- In the video the buckets are a bit under or over 10% but very close.
- The speaker then repeats the query with `county`.

```sql
-- reconstructed
SELECT
    floor((sipHash64(postcode1, postcode2) / 18446744073709552000.) * 10) AS bucket,
    count() AS rows,
    round((100 * count()) / sum(count()) OVER (), 1) AS pct
FROM uk_price_paid
GROUP BY bucket
ORDER BY bucket ASC;
```

```sql
-- reconstructed
SELECT
    floor((sipHash64(county) / 18446744073709552000.) * 10) AS bucket,
    count() AS rows,
    round((100 * count()) / sum(count()) OVER (), 1) AS pct
FROM uk_price_paid
GROUP BY bucket
ORDER BY bucket ASC;
```

- With `county` the spread is much worse. The speaker saw buckets from 4.6% to 18%.
- `county` is therefore a poor sampling key, while the postcode hash is a good one.
- The synthetic data has only six counties, so the exact percentages differ from the video.

## Creating the sample table

[01:50](https://youtu.be/5vxsD7YYFvc?t=110)

- The new table `uk_price_paid_sample` is the same as the original, plus a `SAMPLE BY` clause.
- The sample key is `sipHash64(postcode1, postcode2)`.
- The sample key must be part of the primary key, which here is the `ORDER BY` key.
- The speaker adds it just after `postcode1` and `postcode2`.

```sql
-- reconstructed
CREATE TABLE uk_price_paid_sample
(
    `price` UInt32,
    `date` Date,
    `postcode1` LowCardinality(String),
    `postcode2` LowCardinality(String),
    `type` Enum8('other' = 0, 'terraced' = 1, 'semi-detached' = 2, 'detached' = 3, 'flat' = 4),
    `is_new` UInt8,
    `duration` Enum8('unknown' = 0, 'freehold' = 1, 'leasehold' = 2),
    `addr1` String,
    `addr2` String,
    `street` LowCardinality(String),
    `locality` LowCardinality(String),
    `town` LowCardinality(String),
    `district` LowCardinality(String),
    `county` LowCardinality(String)
)
ENGINE = MergeTree
ORDER BY (postcode1, postcode2, sipHash64(postcode1, postcode2), addr1, addr2)
SAMPLE BY sipHash64(postcode1, postcode2);
```

## Inserting into the sample table

[02:05](https://youtu.be/5vxsD7YYFvc?t=125)

- The speaker inserts the data into the sample table.
- The exact statement isn't shown in the transcript, so it is reconstructed here as a copy of the original table.

```sql
-- reconstructed
INSERT INTO uk_price_paid_sample SELECT *
FROM uk_price_paid;
```

## Sampling by ratio vs. by row count

[02:21](https://youtu.be/5vxsD7YYFvc?t=141)

- Three queries are compared: no sampling, a 10% sample (`0.1`) and a fixed number of rows.
- `SAMPLE 0.1` takes the first 10% of the hash range. That is `sipHash64(postcode1, postcode2) < 2^64 * 0.1`.
- `SAMPLE <N>` with a fixed row count (100,000 in the video) means at least N rows.
- The threshold is `N / estimated_table_rows * 2^64`, and the rows kept are those with `sipHash64(postcode1, postcode2)` below it.
- The hash is in the primary index, so ClickHouse can skip granules whose hash is above the threshold. This applies to both the ratio and the fixed value.
- This table has 500k rows instead of 30M, so the fixed sample is scaled to 10,000 rows.

```sql
-- reconstructed
SELECT
    'no sampling' AS mode,
    count() AS rows
FROM uk_price_paid_sample
UNION ALL
SELECT
    'SAMPLE 0.1',
    count()
FROM uk_price_paid_sample
SAMPLE 1 / 10
UNION ALL
SELECT
    'SAMPLE 10000',
    count()
FROM uk_price_paid_sample
SAMPLE 10000;
```

The same two filters written out by hand, as the speaker describes them:

```sql
-- reconstructed: hand-written equivalents of SAMPLE 0.1 and SAMPLE 10000
SELECT
    'hash < 2^64 * 0.1' AS mode,
    count() AS rows
FROM uk_price_paid_sample
WHERE sipHash64(postcode1, postcode2) < (18446744073709552000. * 0.1)
UNION ALL
SELECT
    'hash < 10000 / total * 2^64',
    count()
FROM uk_price_paid_sample
WHERE sipHash64(postcode1, postcode2) < ((10000 / (
    SELECT count()
    FROM uk_price_paid_sample
)) * 18446744073709552000.);
```

- In the video the unsampled query returns 30M rows and the 10% sample slightly over 3.1M.
- The 100,000-row sample returned about 103,000 rows.

## The `_sample_factor` virtual column

[03:09](https://youtu.be/5vxsD7YYFvc?t=189)

- `_sample_factor` is a virtual column. It says how many rows of the full dataset each sampled row represents.
- With no sampling the factor is 1.
- With `SAMPLE 0.1` it is 10.
- With the fixed-size sample it was about 304.5 in the video.

```sql
-- reconstructed
SELECT
    'no sampling' AS mode,
    count() AS rows,
    any(_sample_factor) AS factor
FROM uk_price_paid_sample
UNION ALL
SELECT
    'SAMPLE 0.1',
    count(),
    any(_sample_factor)
FROM uk_price_paid_sample
SAMPLE 1 / 10
UNION ALL
SELECT
    'SAMPLE 10000',
    count(),
    any(_sample_factor)
FROM uk_price_paid_sample
SAMPLE 10000;
```

## Estimating row counts with `sum(_sample_factor)`

[03:25](https://youtu.be/5vxsD7YYFvc?t=205)

- Summing `_sample_factor` estimates the full row count from the sample.
- In the video the 10% sample gave about 31 million and the fixed-size sample about 31.47 million, against roughly 30.45 million actual.
- The speaker notes that sampling always introduces a little error.

```sql
-- reconstructed
SELECT
    'no sampling' AS mode,
    count() AS rows,
    sum(_sample_factor) AS estimated_rows
FROM uk_price_paid_sample
UNION ALL
SELECT
    'SAMPLE 0.1',
    count(),
    sum(_sample_factor)
FROM uk_price_paid_sample
SAMPLE 1 / 10
UNION ALL
SELECT
    'SAMPLE 10000',
    count(),
    sum(_sample_factor)
FROM uk_price_paid_sample
SAMPLE 10000;
```

## An aggregate query on all the data

[03:56](https://youtu.be/5vxsD7YYFvc?t=236)

- The query computes, per county, town and property type for a given year, the total sales, average price and median price.
- It keeps one row per county and town. Otherwise Greater London would fill the result.
- In the video it took about 800 ms.
- Millisecond timings won't be comparable on the small inline data, so they are not reproduced here.

```sql
-- reconstructed
SELECT
    county,
    town,
    type,
    toYear(date) AS year,
    count() AS sales,
    round(avg(price)) AS avg_price,
    median(price) AS median_price
FROM uk_price_paid_sample
WHERE toYear(date) = 2020
GROUP BY
    county,
    town,
    type,
    year
ORDER BY sales DESC
LIMIT 1 BY
    county,
    town
LIMIT 10;
```

## The same query on a 10% sample

[04:11](https://youtu.be/5vxsD7YYFvc?t=251)

- The speaker adds `SAMPLE 0.1` to the same query.
- In the video it was faster: about 500 ms against 800 ms.
- Reconstruction note: the speaker doesn't say how `sales` was scaled. Here it is estimated with `sum(_sample_factor)`.

```sql
-- reconstructed
SELECT
    county,
    town,
    type,
    toYear(date) AS year,
    sum(_sample_factor) AS sales,
    round(avg(price)) AS avg_price,
    median(price) AS median_price
FROM uk_price_paid_sample
SAMPLE 1 / 10
WHERE toYear(date) = 2020
GROUP BY
    county,
    town,
    type,
    year
ORDER BY sales DESC
LIMIT 1 BY
    county,
    town
LIMIT 10;
```

## Comparing the results side by side

[04:27](https://youtu.be/5vxsD7YYFvc?t=267)

- The speaker puts both result tables side by side.
- The `sales` estimate was roughly 7–8% off.
- The average price was closer.
- The median for Greater London was almost exact.
- For the other rows the error was between about 5% and 10% per value.
- The speaker closes by pointing to a playlist of more ClickHouse feature videos.

```sql
-- reconstructed: side-by-side comparison with percentage error
WITH
    full AS
    (
        SELECT
            county, town, type,
            count() AS sales,
            round(avg(price)) AS avg_price,
            median(price) AS median_price
        FROM uk_price_paid_sample
        WHERE toYear(date) = 2020
        GROUP BY county, town, type
        ORDER BY sales DESC
        LIMIT 1 BY county, town
        LIMIT 10
    ),
    sampled AS
    (
        SELECT
            county, town, type,
            sum(_sample_factor) AS sales,
            round(avg(price)) AS avg_price,
            median(price) AS median_price
        FROM uk_price_paid_sample SAMPLE 0.1
        WHERE toYear(date) = 2020
        GROUP BY county, town, type
    )
SELECT
    f.county,
    f.town,
    f.type,
    f.sales AS sales_full,
    s.sales AS sales_sampled,
    round(100 * (s.sales - f.sales) / f.sales, 1) AS sales_err_pct,
    f.avg_price AS avg_full,
    s.avg_price AS avg_sampled,
    round(100 * (s.avg_price - f.avg_price) / f.avg_price, 1) AS avg_err_pct,
    f.median_price AS median_full,
    s.median_price AS median_sampled,
    round(100 * (s.median_price - f.median_price) / f.median_price, 1) AS median_err_pct
FROM full AS f
LEFT JOIN sampled AS s ON f.county = s.county AND f.town = s.town AND f.type = s.type
ORDER BY f.sales DESC;
