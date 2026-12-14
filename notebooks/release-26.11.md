---
engine: 26.11
replay: section
video: h8EXa4HcSfw
slides: https://presentations.clickhouse.com/2026-release-26.11/
---
# ClickHouse 26.11 release call

> [Video](https://youtu.be/h8EXa4HcSfw) · [Slides](https://presentations.clickhouse.com/2026-release-26.11/)

## Permutations and combinations

[03:32](https://youtu.be/h8EXa4HcSfw?t=212)

- Three new array functions: `arrayPermutations`, `arrayPartialPermutations`, `arrayCombinations`.
- Elements are enumerated by position, so equal elements give repeated results.
- The result size is limited by `function_range_max_elements_in_block`.
- Per the demo notes, `k = 0` gives `[[]]`. Each generated array counts as its size plus one towards the limit (default 500 million).
- Developer: Michael Artemov.

```sql
SELECT arrayPermutations(['a','b','c']);                     -- [['a','b','c'],['a','c','b'],['b','a','c'],['b','c','a'],['c','a','b'],['c','b','a']]
SELECT arrayPartialPermutations([1,2,3], 2);                 -- [[1,2],[1,3],[2,1],[2,3],[3,1],[3,2]]
SELECT arrayPartialPermutations(['gold','silver','bronze'], 2);
SELECT arrayCombinations(['a','b','c','d'], 2);              -- [['a','b'],['a','c'],['a','d'],['b','c'],['b','d'],['c','d']]
SELECT arrayCombinations([1,1,2], 2);                        -- [[1,1],[1,2],[1,2]]  (by positions, not by values)
SELECT arrayCombinations(['🍕', '🍔', '🌮', '🍣'], 2);
SELECT length(arrayPermutations(range(8)));                  -- 40320
SELECT length(arrayCombinations(range(49), 6));              -- 13983816 (the lottery), 0.4 sec.
```

## The travelling salesman, in SQL

[04:36](https://youtu.be/h8EXa4HcSfw?t=276)

- Brute force: take all permutations of the cities, sum the geographic distances along each route, and keep the shortest.
- The route is closed: `arrayRotateLeft` pairs each city with the next one, and the last with the first.
- The `WHERE` fixes the starting city, so each cycle is listed once per direction.
- Slide numbers (presenter's): 9 cities, 362 880 routes, 0.2 sec. The result is `Amsterdam, Berlin, Prague, Vienna, Rome, Madrid, Lisbon, Paris, London`, 5904 km.
- The presenter notes it ignores roads and only uses geographic distance.

```sql
WITH [('Amsterdam', 4.90, 52.37), ('Berlin', 13.40, 52.52), ('Paris', 2.35, 48.86),
      ('Madrid', -3.70, 40.42), ('Rome', 12.50, 41.90), ('Vienna', 16.37, 48.21),
      ('Prague', 14.42, 50.09), ('Lisbon', -9.14, 38.72), ('London', -0.13, 51.51)] AS cities
SELECT arrayMap(c -> c.1, route) AS path,
       round(arraySum(arrayMap((a, b) -> geoDistance(a.2, a.3, b.2, b.3),
           route, arrayRotateLeft(route, 1))) / 1000) AS km
FROM (SELECT arrayJoin(arrayPermutations(cities)) AS route)
WHERE route[1].1 = 'Amsterdam'
ORDER BY km LIMIT 1
FORMAT Vertical;
```

## Functions for JSON in strings

[05:42](https://youtu.be/h8EXa4HcSfw?t=342)

- `JSONRemove` (alias `JSON_REMOVE`) removes members by JSONPath. A missing path removes nothing.
- `JSONExtractLeafValues` returns all scalar values, which suits a text index.
- Third argument of `JSONExtractLeafValues`: how arrays are handled (`'elements'` by default, `'string'`, `'skip'`). A second argument is a skip regex.
- For columns of the JSON data type, the counterpart is `JSONAllValues`.
- Developers: Minh Vu, Rohit.

```sql
DROP TABLE IF EXISTS logs_raw;
CREATE TABLE logs_raw (ts DateTime, body String, INDEX idx JSONExtractLeafValues(body) TYPE text(tokenizer = 'splitByNonAlpha')) ENGINE = MergeTree ORDER BY ts;
INSERT INTO logs_raw SELECT now() - number, format('{{"level":"{}","msg":"request {} done","ctx":{{"host":"db-{}","user":"u{}"}}}}',
    ['info','warn','error'][number % 3 + 1], number, number % 100, number % 1000) FROM numbers(1000000);
```

```sql
SELECT JSONRemove('{"user":"alice","password":"qwerty","tags":["a","b","c"]}', '$.password', '$.tags[0]');   -- {"user":"alice","tags":["b","c"]}
SELECT JSON_REMOVE('{"a":{"b":1,"c":2},"d":[1,2,3]}', '$.a.b', '$.d[1]');                                     -- {"a":{"c":2},"d":[1,3]}
SELECT JSONRemove('{"a":1}', '$.x');                                                                          -- {"a":1}  (a missing path removes nothing)
SELECT JSONExtractLeafValues('{"level":"error","msg":"disk full","ctx":{"host":"db-7","codes":[28,5]}}');     -- ['error','disk full','db-7','28','5']
SELECT JSONExtractLeafPathsAndValues('{"level":"error","msg":"disk full","ctx":{"host":"db-7","codes":[28,5]}}');
SELECT JSONExtractLeafValues('{"level":"error","secret":{"token":"abc"},"ctx":{"host":"db-7"}}', '^secret');  -- ['error','db-7']  (skip_regex)
```

```sql
SELECT count() FROM logs_raw WHERE hasAnyTokens(JSONExtractLeafValues(body), 'u777');     -- 1000
```

```sql
-- reconstructed
EXPLAIN indexes = 1 SELECT count() FROM logs_raw WHERE hasAnyTokens(JSONExtractLeafValues(body), 'u777');
-- demo notes: ReadFromTextIndexCount (Trivial count from text index (idx, token = "u777"))
```

## New geo functions

[06:46](https://youtu.be/h8EXa4HcSfw?t=406)

- Line length on a plane, a sphere and the WGS84 spheroid: `lengthCartesian` (`ST_Length`), `lengthSpherical`, `lengthSpheroid`.
- Ring and point accessors: `exteriorRing`, `interiorRingN`, `pointN` (`ST_ExteriorRing`, `ST_InteriorRingN`, `ST_PointN`).
- `polygonMinimumRotatedRectangleCartesian` returns the smallest rotated rectangle containing a geometry.
- `CAST` from Point, LineString and Polygon to their Multi- types also works now.
- Coordinates are (longitude, latitude). Polygons have no "length": use the `perimeter*` functions.
- The presenter said the motivation was people coming from PostGIS who found some functions missing.
- Developer: Pulkit Chauhan.

```sql
WITH [(4.9041, 52.3676), (2.3522, 48.8566), (-0.1276, 51.5072)]::LineString AS route
SELECT lengthCartesian(route), lengthSpherical(route), round(lengthSpheroid(route) / 1000) AS km;
```

```sql
SELECT lengthSpheroid([(4.9041, 52.3676), (2.3522, 48.8566)]::LineString) / 1000, geoDistance(4.9041, 52.3676, 2.3522, 48.8566) / 1000;
```

```sql
WITH [[(0,0),(10,0),(10,10),(0,10),(0,0)],[(2,2),(4,2),(4,4),(2,4),(2,2)]]::Polygon AS p
SELECT exteriorRing(p), interiorRingN(p, 1), pointN(exteriorRing(p)::LineString, 2);
```

```sql
SELECT polygonMinimumRotatedRectangleCartesian([[(0,0),(2,1),(4,4),(1,3),(0,0)]]::Polygon);
SELECT readWKT('LINESTRING (0 0, 3 4, 3 10)') AS g, toTypeName(g), lengthCartesian(g), ST_Length(g);   -- Geometry 11 11
```

## GEOMETRY and GEOGRAPHY in Parquet

[08:21](https://youtu.be/h8EXa4HcSfw?t=501)

- The new Parquet logical types GEOMETRY and GEOGRAPHY can be read and written.
- They are read as ClickHouse geo types: Point, Polygon, …, Geometry.
- GeospatialStatistics (bounding boxes) prune row groups. The slide says 76 of 77 row groups are skipped.
- GeoParquet 1.1 native (GeoArrow) encodings are also readable.
- Writing is behind `output_format_parquet_geometry_logical_type`, off by default because older readers (pyarrow before 20) cannot open such files.
- Not runnable here: it writes and reads Parquet files on local disk via `file()`.
- Developer: Alexey Milovidov.

```text
INSERT INTO FUNCTION file('places.parquet')
SELECT name, loc FROM places   -- loc Point
SETTINGS output_format_parquet_geometry_logical_type = 1;

SELECT count() FROM file('places.parquet')
WHERE pointInPolygon(loc, [(10., 10.), (11., 10.), (11., 11.), (10., 11.)]);
-- 76 of 77 row groups are skipped by the bounding boxes
```

## Vim mode in the client

[08:51](https://youtu.be/h8EXa4HcSfw?t=531)

- `clickhouse-client --vim` starts in insert mode. Esc switches to normal mode.
- Motions `h j k l w b e 0 $ f t % gg G …`, and operators `d`, `c` with counts and text objects (`d2w`, `ciw`, `dd`).
- Enter inserts a new line. Ctrl+J runs the query. `v` opens the query in `$EDITOR`.
- The presenter said he is not a Vim user. Tyler said he is one, and is happy to use `hjkl` in the client.
- Not runnable here: it is an interactive terminal feature.
- Developer: Isak Ellmer.

```text
$ clickhouse-client --vim
```

## A codec that depends on the data type

[10:56](https://youtu.be/h8EXa4HcSfw?t=656)

- `FirstApplicable` picks the first codec that fits a column's type. Example: PCO for numbers, `ZSTD(3)` for strings.
- It can wrap `Multiple`, for example `FirstApplicable(Multiple(T64, ZSTD(3)), ZSTD(3))`.
- Presenter's numbers on ClickBench hits (77 numeric, 28 String columns): `EventTime` 254 MiB with `ZSTD(3)` against 120 MiB with PCO. All numeric columns go from 3.87 GiB to 3.27 GiB, and strings keep `ZSTD(3)`.
- Per the demo notes, the price is write speed: the 100M-row INSERT took 3 min 38 sec with `ZSTD(3)` and about 10.5 min with PCO on a busy machine.
- PCO is still gated by `enable_pco_codec`.
- Developer: Alexey Milovidov.

```sql
-- reconstructed
SET enable_pco_codec = 1;
DROP TABLE IF EXISTS fa3;
CREATE TABLE fa3 (id UInt64, x Float32, s String) ENGINE = MergeTree ORDER BY id SETTINGS default_compression_codec = 'FirstApplicable(PCO, ZSTD(3))';
INSERT INTO fa3 SELECT number, number / 7, toString(number) FROM numbers(1000000);
```

```sql
-- reconstructed
SELECT name, type, compression_codec, formatReadableSize(data_compressed_bytes) AS compressed
FROM system.columns WHERE database = currentDatabase() AND table = 'fa3';
```

```sql
-- reconstructed
DROP TABLE IF EXISTS fa2;
CREATE TABLE fa2 (id UInt64 CODEC(FirstApplicable(Multiple(Delta, ZSTD(3)), ZSTD(3))), s String CODEC(FirstApplicable(Multiple(T64, ZSTD(3)), LZ4)));
```

## Quotas over any profile event

[13:05](https://youtu.be/h8EXa4HcSfw?t=785)

- Quotas can now limit any of the 1800+ counters of `system.events`, by name.
- They work in SQL and in the `users.yaml` configuration. Usage appears in `profile_events` and `max_profile_events` of `system.quota_usage`.
- The presenter's examples: cap S3 requests (you pay per object-store request), network traffic, or CPU usage.
- Developer: Alexey Milovidov.
- The cell below only creates and shows the quotas. The over-quota error needs a second client connected as the limited user, so that part is shown as text.

```sql
-- reconstructed
DROP QUOTA IF EXISTS network_egress;
DROP QUOTA IF EXISTS scan_budget;
DROP USER IF EXISTS user1;
DROP USER IF EXISTS analyst;
CREATE USER user1 IDENTIFIED WITH no_password;
CREATE USER analyst IDENTIFIED WITH no_password;
CREATE QUOTA network_egress FOR INTERVAL 1 day
    MAX S3GetObject = 100000, NetworkSendBytes = '100G' TO user1;
CREATE QUOTA scan_budget FOR INTERVAL 1 hour
    MAX SelectedMarks = 2000, OSCPUVirtualTimeMicroseconds = '10M' TO analyst;
```

```sql
SHOW CREATE QUOTA scan_budget;   -- CREATE QUOTA scan_budget FOR INTERVAL 1 hour MAX OSCPUVirtualTimeMicroseconds = 10000000, SelectedMarks = 2000 TO analyst
SELECT count() FROM system.events SETTINGS system_events_show_zero_values = 1;   -- 1878 on 26.11.1.2934
```

```text
-- Quota for user `analyst` for 3600s has been exceeded:
-- SelectedMarks = 2445/2000. (QUOTA_EXCEEDED)
```

- The `QUOTA_EXCEEDED` error above comes from the presenter's session. Reproducing it needs several `clickhouse client --user analyst` runs, so it is not runnable in this notebook.

## SHARED typed paths in JSON

[15:11](https://youtu.be/h8EXa4HcSfw?t=911)

- Typed paths are fast, but each one is a separate set of files, so hundreds of them mean too many files per part.
- `SHARED` paths are stored together in a constant number of files. A read of one path still decodes only that path.
- Slide example, 200 typed paths: 431 files per part against 37. Per the demo notes, the gain is the number of files and object-storage requests per part, not scan speed. The shared layout was bigger on disk in that test (34.12 MiB against 53.61 MiB).
- Presenter's advice in Q&A: by default you share nothing. Profile first, and share only paths that are usually queried together, if you see too many S3 requests.
- Developer: Pavel Kruglov.
- The cells below use 5 paths instead of 200.

```sql
-- reconstructed
DROP TABLE IF EXISTS j_typed_s13;
DROP TABLE IF EXISTS j_shared_s13;
CREATE TABLE j_typed_s13  (id UInt64, data JSON(k0 UInt32, k1 UInt32, k2 UInt32, k3 UInt32, k4 UInt32)) ENGINE = MergeTree ORDER BY id SETTINGS min_bytes_for_wide_part = 0, min_rows_for_wide_part = 0;
CREATE TABLE j_shared_s13 (id UInt64, data JSON(SHARED k0 UInt32, SHARED k1 UInt32, SHARED k2 UInt32, SHARED k3 UInt32, SHARED k4 UInt32)) ENGINE = MergeTree ORDER BY id SETTINGS min_bytes_for_wide_part = 0, min_rows_for_wide_part = 0;
INSERT INTO j_typed_s13  SELECT number, toJSONString(mapFromArrays(arrayMap(i -> 'k' || toString(i), range(5)), arrayMap(i -> number * i % 1000, range(5)))) FROM numbers(10000);
INSERT INTO j_shared_s13 SELECT number, toJSONString(mapFromArrays(arrayMap(i -> 'k' || toString(i), range(5)), arrayMap(i -> number * i % 1000, range(5)))) FROM numbers(10000);
OPTIMIZE TABLE j_typed_s13 FINAL;
OPTIMIZE TABLE j_shared_s13 FINAL;
```

```sql
-- reconstructed
SELECT sum(data.k3) FROM j_typed_s13;
SELECT sum(data.k3) FROM j_shared_s13;
```

```sql
-- reconstructed
SELECT table, name, sum(rows) AS rows, sum(data_compressed_bytes) AS compressed
FROM system.parts
WHERE database = currentDatabase() AND table IN ('j_typed_s13', 'j_shared_s13') AND active
GROUP BY table, name;
```

## Prometheus federation

[16:13](https://youtu.be/h8EXa4HcSfw?t=973)

- A Prometheus server can scrape series from a `TimeSeries` table through the standard `/federate` endpoint (experimental).
- The presenter put it in the context of ClickHouse acting as a Prometheus server: remote read, remote write, PromQL. Federation lets you mix ClickHouse with other Prometheus servers.
- Per the demo notes, it returns the newest sample of the last 5 minutes for each matched series. With no `match[]` the response is empty, as in Prometheus.
- Not runnable here: it needs a server HTTP handler config, an HTTP endpoint and a Prometheus server.
- Developer: Valery Petrov.

```text
$ curl 'http://clickhouse:9363/federate?match[]=node_load1'

# TYPE node_load1 untyped
node_load1{instance="db-1:9100",job="node"} 0.316 1795485442726
node_load1{instance="db-2:9100",job="node"} 0.416 1795485442726
node_load1{instance="db-3:9100",job="node"} 0.516 1795485442726
```

```text
$ cat prometheus.yml

scrape_configs:
  - job_name: clickhouse
    honor_labels: true
    metrics_path: /federate
    params: { 'match[]': ['{job="node"}'] }
    static_configs: [{ targets: ['clickhouse:9363'] }]
```

## SHUFFLE 🧪

[17:18](https://youtu.be/h8EXa4HcSfw?t=1038)

- `SHUFFLE` is a clause in place of `ORDER BY` that returns rows in uniformly random order. It needs `allow_experimental_shuffle_query = 1`.
- It is O(n) instead of O(n log n), parallel, and works in distributed queries.
- With `LIMIT` it uses reservoir sampling in every thread, with no sorting at all.
- `ORDER BY rand()` is now executed the same way (`query_plan_use_shuffle_for_order_by_rand`, default 1). Presenter: about 20 times faster.
- Slide numbers (presenter's): `ORDER BY rand()` of 300M numbers took 18.8 sec on 26.10 and 0.94 sec on 26.11.
- Per the demo notes, the rewrite of a full `ORDER BY rand()` applies only with external sorting disabled or with a `LIMIT`.
- Developers: kaguya sama, koz9va.

```sql
-- reconstructed
SET allow_experimental_shuffle_query = 1;
DROP TABLE IF EXISTS events_shuffle;
CREATE TABLE events_shuffle (x UInt64) ENGINE = MergeTree ORDER BY x;
INSERT INTO events_shuffle SELECT number FROM numbers(100000);
```

```sql
-- reconstructed
SELECT * FROM events_shuffle SHUFFLE LIMIT 10;  -- a uniform random sample
```

```sql
-- reconstructed
EXPLAIN PIPELINE SELECT x FROM events_shuffle SHUFFLE LIMIT 5;
```

```sql
-- reconstructed
EXPLAIN SELECT number FROM numbers_mt(300000000) ORDER BY rand() SETTINGS max_bytes_before_external_sort = 0, max_bytes_ratio_before_external_sort = 0;
```

## Declarative function signatures 🧪

[18:54](https://youtu.be/h8EXa4HcSfw?t=1134)

- Each function gets a signature written in a small language of type matchers and type functions. It checks the arguments and infers the return type, instead of hand-written code in every function.
- Slide: 1380 of 1525 functions already have a signature. The signatures show up in `system.functions`.
- The presenter said he proposed this in 2018 (#3775) and did not implement it because it was hard. It was implemented in 2026.
- Per the PR notes, only about 30% of the converted functions are authoritative. For the rest, such as arithmetic, the signature is documentation and the old `getReturnTypeImpl` still runs.
- Developer: Alexey Milovidov.

```sql
SELECT name, signature FROM system.functions WHERE name IN ('substring', 'if', 'arrayMap', 'toStartOfInterval', 'geoDistance', 'plus', 'concat', 'dictGet') FORMAT Vertical;
SELECT countIf(signature != ''), count() FROM system.functions WHERE alias_to = '' AND NOT is_aggregate;   -- 1380  1525
```

## Faster GROUP BY with many distinct keys

[20:27](https://youtu.be/h8EXa4HcSfw?t=1227)

- The adaptive aggregator appeared in 26.8. Frequent keys stay in small per-thread hash tables, and rare keys are routed to partitions.
- In 26.11 it is faster and uses less memory. The presenter called it the "holy grail" of aggregation algorithms.
- Slide numbers (presenter's): the query below took 0.47 sec and 4.9 GB on 26.10, against 0.24 sec and 1.9 GB on 26.11.
- When spilling to disk (limit of 500 MB), the slide shows 3.69 sec on 26.10 and 0.73 sec on 26.11.
- Developer: Nihal Z. Miaji.
- The cells below run on a small reconstructed table, so timings will not match the slide.

```sql
-- reconstructed
DROP TABLE IF EXISTS hits_s18;
CREATE TABLE hits_s18 (WatchID UInt64, ClientIP UInt32, IsRefresh UInt8, ResolutionWidth UInt16) ENGINE = MergeTree ORDER BY WatchID;
INSERT INTO hits_s18 SELECT intHash64(number), number % 5000, number % 2, 800 + number % 1200 FROM numbers(1000000);
```

```sql
-- reconstructed
SELECT WatchID, ClientIP, count(), sum(IsRefresh), avg(ResolutionWidth)
FROM hits_s18 GROUP BY WatchID, ClientIP ORDER BY count() DESC LIMIT 10;
```

```sql
-- reconstructed
SELECT WatchID, ClientIP, count(), sum(IsRefresh), avg(ResolutionWidth)
FROM hits_s18 GROUP BY WatchID, ClientIP ORDER BY count() DESC LIMIT 10
SETTINGS max_bytes_before_external_group_by = '500M', max_bytes_ratio_before_external_group_by = 0;
```

## Faster GROUP BY

[24:08](https://youtu.be/h8EXa4HcSfw?t=1448)

- Numbers plus one String in the key use a new hash table that keeps short strings inside the key.
- `ORDER BY count() LIMIT n` merges only the groups that can reach the top, also for `sum`, `min`, `max` and `uniqExact`.
- `count(DISTINCT)` with `GROUP BY` merges its states in parallel.
- Nullable keys and a single `LowCardinality` key are up to 2.5 times faster (per the PR descriptions in the notes).
- Slide numbers (presenter's): the first query took 0.42 sec and 4.7 GB on 26.10, against 0.19 sec and 1.7 GB on 26.11.
- Developers: Nihal Z. Miaji, Alexey Milovidov, Groene AI.

```sql
-- reconstructed
DROP TABLE IF EXISTS hits_s21;
CREATE TABLE hits_s21 (UserID UInt64, EventTime DateTime, SearchPhrase String, RegionID UInt32) ENGINE = MergeTree ORDER BY UserID;
INSERT INTO hits_s21 SELECT intHash64(number) % 100000, toDateTime('2026-11-01 00:00:00') + number, ['', 'clickhouse', 'release call', 'vim mode'][number % 4 + 1], number % 200 FROM numbers(1000000);
```

```sql
-- reconstructed
SELECT UserID, minute(EventTime) AS m, SearchPhrase, count() FROM hits_s21
GROUP BY UserID, m, SearchPhrase ORDER BY count() DESC LIMIT 10;
```

```sql
-- reconstructed
SELECT RegionID, COUNT(DISTINCT UserID) AS u FROM hits_s21 GROUP BY RegionID ORDER BY u DESC LIMIT 10;
```

## Faster DISTINCT

[24:40](https://youtu.be/h8EXa4HcSfw?t=1480)

- The final `DISTINCT` is now evaluated on several threads (`allow_parallel_distinct`). This can change the row order of `DISTINCT` without `ORDER BY`, which was never defined.
- `count(DISTINCT)` and `uniqExact` use radix partitioning (`optimize_uniq_exact_radix_partitioning`).
- Slide numbers (presenter's): `SELECT DISTINCT UserID, SearchPhrase` took 7.30 sec on 26.10 and 0.51 sec on 26.11. `count(DISTINCT UserID)` took 0.089 sec and 1051 MB, against 0.028 sec and 264 MB.
- Developers: Alexey Milovidov, Raúl Marín.

```sql
-- reconstructed
DROP TABLE IF EXISTS hits_s22;
CREATE TABLE hits_s22 (WatchID UInt64, UserID UInt64, SearchPhrase String, URL String) ENGINE = MergeTree ORDER BY WatchID;
INSERT INTO hits_s22 SELECT number, intHash64(number) % 50000, toString(number % 300), 'https://example.com/' || toString(number % 20000) FROM numbers(1000000);
```

```sql
-- reconstructed
SELECT DISTINCT UserID, SearchPhrase FROM hits_s22 FORMAT Null;
SELECT count() FROM (SELECT DISTINCT URL FROM hits_s22);
```

```sql
-- reconstructed
SELECT count(DISTINCT UserID) FROM hits_s22;
```

## Columns cache for Parquet and data lakes 🧪

[25:11](https://youtu.be/h8EXa4HcSfw?t=1511)

- The columns cache keeps deserialized columns in memory. In 26.10 it worked for MergeTree. Now it also works for Parquet.
- It covers local files, S3 and Azure, and Iceberg, Delta Lake and Paimon tables. Cached columns are shared without copying.
- Enable with `use_columns_cache = 1`.
- Slide numbers (presenter's), ClickBench hot runs of 43 queries on c6a.metal: Parquet 4.46 → 3.07 sec, Parquet on S3 8.86 → 5.27 sec, MergeTree 2.74 → 2.29 sec.
- Not runnable here: it needs Parquet or data-lake files (local disk, S3).
- Developers: Alexey Milovidov, Raúl Marín.

```text
SET use_columns_cache = 1;
```

## Parquet and Iceberg: filter earlier, read less

[26:46](https://youtu.be/h8EXa4HcSfw?t=1606)

- `PREWHERE`: dictionary-encoded columns are filtered once per dictionary value, and columns are filtered in place.
- Top-K now also works for String keys, with one threshold shared by all threads. The slide says 207 of 226 row groups are skipped.
- The query condition cache now covers `s3`, `url`, `file`, Iceberg and Delta Lake.
- Slide numbers (presenter's): the first query went from 0.84 to 0.21 sec, the second from 0.32 to 0.12 sec.
- Not runnable here: it needs a Parquet file (the ClickBench `hits.parquet`).
- Developers: Groene AI, Alexey Milovidov, Murphy, Konstantin Vedernikov.

```text
SELECT count() FROM hits_parquet WHERE URL LIKE '%google%';
SELECT Title FROM hits_parquet ORDER BY Title DESC LIMIT 10;
```

## A native ORC reader and writer

[27:47](https://youtu.be/h8EXa4HcSfw?t=1667)

- The Apache ORC C++ library is replaced with ClickHouse's own implementation, as was done for Parquet and Arrow before.
- Slide numbers (presenter's), 20M rows of ClickBench hits (105 columns, 2 GB): full scan 23.2 → 11.9 sec, four numeric columns 0.68 → 0.33 sec, three String columns 3.81 → 2.87 sec.
- The presenter said automated vulnerability scanning found crashes in the Apache ORC library on corrupted files. Upstream's answer was that corrupted data files are not supported, so ClickHouse reimplemented the reader.
- The new reader is fuzzed and hardened, and backported to 26.3, 26.8, 26.9 and 26.10.
- Not runnable here: it needs ORC files on disk.
- Developers: Alexey Milovidov, Raúl Marín.

```text
SELECT count() FROM file('hits20m.orc') WHERE NOT ignore(*)
```

## A new JOIN order optimizer

[30:21](https://youtu.be/h8EXa4HcSfw?t=1821)

- DPsub, an exhaustive dynamic-programming search over all join trees, is now the default.
- A conflict detector lets it also reorder `LEFT`, `RIGHT`, `FULL`, `SEMI` and `ANTI` joins. These are no longer barriers.
- Up to 10 tables (`query_plan_optimize_join_order_limit`). Larger queries fall back to the greedy algorithm.
- Slide numbers (presenter's), 3M-row tables: before, `(big ⋈ mid) ⋉ tiny` produced 504 million intermediate rows. In 26.11, `mid ⋈ (big ⋉ tiny)` produces 1 million. Greedy took 0.26 sec and DPsub 0.008 sec.
- Per the demo notes, 26.10.11.12 already has these defaults (backport), so "before" means the greedy algorithm chosen by settings.
- Developer: Fisnik Kastrati.
- The cells below use smaller tables.

```sql
-- reconstructed
DROP TABLE IF EXISTS big_s27;
DROP TABLE IF EXISTS mid_s27;
DROP TABLE IF EXISTS tiny_s27;
CREATE TABLE big_s27 (k UInt32, v UInt32) ENGINE = MergeTree ORDER BY tuple();   INSERT INTO big_s27 SELECT number % 17857, number FROM numbers(100000);
CREATE TABLE mid_s27 (k UInt32, v UInt32) ENGINE = MergeTree ORDER BY tuple();   INSERT INTO mid_s27 SELECT number % 17857, number FROM numbers(100000);
CREATE TABLE tiny_s27 (k UInt32) ENGINE = MergeTree ORDER BY tuple();            INSERT INTO tiny_s27 SELECT number * 178 FROM numbers(100);
```

```sql
-- reconstructed
SELECT sum(big_s27.v + mid_s27.v) FROM big_s27
INNER JOIN mid_s27 ON big_s27.k = mid_s27.k
LEFT SEMI JOIN tiny_s27 ON big_s27.k = tiny_s27.k;
```

```sql
-- reconstructed
EXPLAIN SELECT sum(big_s27.v + mid_s27.v) FROM big_s27
INNER JOIN mid_s27 ON big_s27.k = mid_s27.k
LEFT SEMI JOIN tiny_s27 ON big_s27.k = tiny_s27.k;
```

```sql
-- reconstructed
EXPLAIN SELECT sum(big_s27.v + mid_s27.v) FROM big_s27
INNER JOIN mid_s27 ON big_s27.k = mid_s27.k
LEFT SEMI JOIN tiny_s27 ON big_s27.k = tiny_s27.k
SETTINGS query_plan_optimize_join_order_algorithm = 'greedy', query_plan_optimize_join_order_conflict_detector = '';
```

## Faster JOINs

[30:52](https://youtu.be/h8EXa4HcSfw?t=1852)

- Merge join by cost: for tables sorted by the join key, the optimizer picks a merge join when it is cheaper.
- `hash` and `parallel_hash` are now one algorithm. The layout is chosen from the estimated size of the right table.
- Short strings are kept in the row store (1.4–2.4 times faster), String keys are packed into 16 bytes, and there is lazy materialization for `JOIN … LIMIT`.
- Slide numbers (presenter's): hash join 0.44 sec and 2.6 GB, against 0.52 sec and 136 MB with the merge join on 26.11.
- Developers: Fisnik Kastrati, Harikrishnan Prabakaran, Hechem Selmi, Nikolai Kochetov.
- The cells below use smaller tables than the demo (200M and 50M rows).

```sql
-- reconstructed
DROP TABLE IF EXISTS orders_s28;
DROP TABLE IF EXISTS users_s28;
CREATE TABLE orders_s28 (user_id UInt64, order_id UInt64, amount UInt32) ENGINE = MergeTree ORDER BY user_id;
CREATE TABLE users_s28 (user_id UInt64, name String, country LowCardinality(String)) ENGINE = MergeTree ORDER BY user_id;
INSERT INTO orders_s28 SELECT intHash64(number) % 50000, number, number % 1000 FROM numbers(200000);
INSERT INTO users_s28 SELECT number, 'user_' || toString(number), ['US','DE','FR','JP','BR'][number % 5 + 1] FROM numbers(50000);
```

```sql
-- reconstructed
SELECT u.country, sum(o.amount) FROM orders_s28 AS o
JOIN users_s28 AS u ON o.user_id = u.user_id GROUP BY u.country;
```

```sql
-- reconstructed
EXPLAIN SELECT u.country, sum(o.amount) FROM orders_s28 AS o JOIN users_s28 AS u ON o.user_id = u.user_id GROUP BY u.country;
```

```sql
-- reconstructed
EXPLAIN SELECT u.country, sum(o.amount) FROM orders_s28 AS o JOIN users_s28 AS u ON o.user_id = u.user_id GROUP BY u.country
SETTINGS query_plan_join_order_use_interesting_orders = 0;
```

## Faster window functions

[31:25](https://youtu.be/h8EXa4HcSfw?t=1885)

- Rows are processed in batches over sliding blocks: 1.2–1.3x faster.
- When the window follows the table order, it is computed in parallel without sorting.
- `row_number()` streams rows instead of buffering a partition. A window function used several times is computed once.
- Slide numbers (presenter's): the query below took 1.55 sec and 1.8 GB on 26.10, against 0.41 sec and 90 MB on 26.11.
- Developers: Mikhail Artemenko, Nikita Fomichev, Ilya Yatsishin, Yakov Olkhovskiy.
- The cells below use a small reconstructed table.

```sql
-- reconstructed
DROP TABLE IF EXISTS hits_s30;
CREATE TABLE hits_s30 (CounterID UInt32, EventDate Date, UserID UInt64, EventTime DateTime, ResolutionWidth UInt16)
ENGINE = MergeTree ORDER BY (CounterID, EventDate, UserID);
INSERT INTO hits_s30 SELECT number % 100, toDate('2026-01-01') + number % 30, intHash64(number) % 10000, toDateTime('2026-01-01 00:00:00') + number, 800 + number % 1200 FROM numbers(1000000);
```

```sql
-- reconstructed
SELECT max(s) FROM (SELECT sum(ResolutionWidth) OVER (PARTITION BY CounterID ORDER BY EventDate, UserID) AS s FROM hits_s30);
```

```sql
-- reconstructed
EXPLAIN PIPELINE SELECT max(s) FROM (SELECT sum(ResolutionWidth) OVER (PARTITION BY CounterID ORDER BY EventDate, UserID) AS s FROM hits_s30);
```

```sql
-- reconstructed
SELECT sum(rn) FROM (SELECT row_number() OVER (PARTITION BY UserID ORDER BY EventTime) AS rn FROM hits_s30);
```

## Metadata snapshots for plain_rewritable disks

[32:30](https://youtu.be/h8EXa4HcSfw?t=1950)

- `plain_rewritable` is MergeTree on object storage with one writer and any number of read-only servers, with no metadata service.
- Before, a read-only disk had to list the storage and read a small object for every directory. Now the writer publishes a compact snapshot.
- Readers load one object at startup and refresh it by ETag. Enabled by default via `metadata_snapshot_enabled`.
- Slide example (presenter's): attaching a table of 1000 parts took 1012 LIST + 1001 GET requests before, and 1 HEAD + 1 GET on 26.11.
- Not runnable here: it needs an S3-compatible object store.
- Developer: Alexey Milovidov.

```text
CREATE TABLE pr_w (p UInt16, k UInt64, a String, b String, c Float64, d DateTime, e UInt32, f String) ENGINE = MergeTree PARTITION BY p ORDER BY k
SETTINGS disk = disk(name = 'pr_w_disk', type = s3_plain_rewritable, endpoint = 'http://127.0.0.1:19000/warehouse/pr2611/', access_key_id = '...', secret_access_key = '...'),
         min_bytes_for_wide_part = 0, min_rows_for_wide_part = 0;
```

## Demo: all of arXiv, attached in two seconds

[33:33](https://youtu.be/h8EXa4HcSfw?t=2013)

- A public, read-only table on object storage: no credentials, no import. The slide says it attached in 2.2 sec, with 3.2 million papers and 760 GiB of LaTeX sources, and nothing downloaded.
- The disk layout comes from the snapshot: 2 LIST requests instead of 25.
- The search is answered from the text index (`hasToken`). The slide says 254 papers in 0.55 sec.
- The presenter ran it live in `clickhouse-local` and polled the audience for guesses. The result was 254.
- Not runnable here: the table attaches over HTTPS from `data.clickhouse.com`, and the sandbox has no network.

```text
ATTACH TABLE arxiv_text UUID 'c6489c73-a61d-5f66-8160-3236546ff919'
(
    id String,
    version String,
    format LowCardinality(String),
    files Array(String),
    source String CODEC(ZSTD(6)),
    source_bytes UInt64,
    submission_bytes UInt64,
    tarball String,
    retrieved_at DateTime DEFAULT now(),
    INDEX source_text(source) TYPE text(tokenizer = 'splitByNonAlpha', preprocessor = lowerUTF8(source)) GRANULARITY 1
)
ENGINE = ReplacingMergeTree(retrieved_at)
ORDER BY (id, version)
SETTINGS disk = disk(type = 's3_plain_rewritable', endpoint = 'https://data.clickhouse.com/public-datasets/data/arxiv/', no_sign_request = true, readonly = true, use_adaptive_timeouts = false, request_timeout_ms = 10000), refresh_parts_interval = 3600;

SELECT count() FROM arxiv_text;                                              -- 3235026, 0.04 sec
SELECT count() FROM arxiv_text WHERE hasToken(source, 'ClickHouse');         -- 254; 0.55 sec the first time, 0.003 sec repeated
EXPLAIN indexes = 1 SELECT count() FROM arxiv_text WHERE hasToken(source, 'ClickHouse');
```

## And 350 more

[39:30](https://youtu.be/h8EXa4HcSfw?t=2370)

- `ORDER BY String LIMIT n` in MergeTree gets top-K filtering. Slide: ClickBench Q25 went from 0.068 to 0.005 sec (presenter's numbers).
- `sum`, `avg` and `count(col)` without filters are answered from column statistics.
- Sets for `IN (subquery)` spill to disk instead of running out of memory.
- Lazy materialization and the query condition cache now work for Memory tables.
- `ORDER BY … COLLATE` is up to 3 times faster, and text-format output is 5–40% faster.
- ARM: faster `memcpy`, `memchr`, substring search, and `min`/`max` with SVE.
- Keeper batches Raft log entries, up to +40% on writes. The server starts faster with `quick_startup` (5.5 → 2.3 sec on a cold disk).

## Vortex file format

[39:40](https://youtu.be/h8EXa4HcSfw?t=2380)

- Vortex is a new open columnar file format with lightweight cascading encodings. ClickHouse can read and write it.
- Only the queried columns are read, and filters are pushed down.
- It reads in parallel on ClickHouse's own thread pools. `count()` and schema inference come from the file metadata.
- It works anywhere a file format works: `file`, `s3`, `url`, …
- The presenter called it the highlight of the release. His ClickBench comparison of the three systems that read Vortex (ClickHouse, DataFusion, DuckDB) had ClickHouse ahead.
- Per the demo notes, Parquet is still faster and smaller in ClickHouse today.
- Not runnable here: it reads and writes files on disk or S3.
- Developers: Alexey Milovidov, Maksim Dergousov.

```text
SELECT count() FROM file('hits.vortex') WHERE URL LIKE '%google%';

INSERT INTO FUNCTION s3('s3://bucket/hits.vortex')
SELECT * FROM hits;
```

## INSERT ... RETURNING

[42:19](https://youtu.be/h8EXa4HcSfw?t=2539)

- Run a `SELECT` over the data being inserted and get its result back. It includes `DEFAULT` and `MATERIALIZED` values generated on insertion.
- The result is streamed while the data is being inserted.
- The clause goes right after the column list, before `VALUES`, `FORMAT` or `SELECT`.
- Per the demo notes, it is not atomic, deduplication in the table engine is not taken into account, and `async_insert` is ignored.
- In Q&A the presenter said it does not see existing table data, so you cannot check for duplicates with it. You can summarize the inserted data.
- The presenter credited Tyler for the first version, then implemented a second, simpler one.
- Developers: Tyler Hannan, Alexey Milovidov.

```sql
DROP TABLE IF EXISTS orders_r;
CREATE TABLE orders_r (id UUID DEFAULT generateUUIDv7(), created DateTime64(3) DEFAULT now64(), customer String, amount Decimal(10, 2),
    amount_with_tax Decimal(10, 2) MATERIALIZED amount * 1.21) ENGINE = MergeTree ORDER BY id;
```

```sql
INSERT INTO orders_r (customer, amount) RETURNING (SELECT id, created, customer, amount_with_tax) VALUES ('alice', 100), ('bob', 250.50);
```

```sql
INSERT INTO orders_r (customer, amount) RETURNING (SELECT count(), sum(amount), min(created), max(created) FROM orders_r) SELECT 'c' || number, number FROM numbers(1000000);
-- the table name inside refers to the inserted data, not to the whole table
```

```sql
INSERT INTO orders_r (customer, amount) RETURNING (SELECT *) VALUES ('carol', 7);          -- without FROM: the inserted data
```

## Upload a file with HTTP PUT

[43:24](https://youtu.be/h8EXa4HcSfw?t=2604)

- A table is a file: GET downloads it, and now PUT uploads into it. The path is `/database/table.Format`.
- Any input format works: CSV, Parquet, JSONEachRow, and so on. The presenter noted you can write the format name in lowercase.
- The table must exist, and the usual authentication and grants apply.
- Not runnable here: it needs an HTTP client (`curl`) against a server.
- Developers: Minh Vu, Lazizbek Ergashev.

```text
$ curl -T data.csv 'http://localhost:8123/default/uploads.CSV'

$ curl 'http://localhost:8123/default/uploads.JSONEachRow'
{"id":1,"name":"alice","score":9.5}
{"id":2,"name":"bob","score":7.25}
```

## A fully static binary

[44:56](https://youtu.be/h8EXa4HcSfw?t=2696)

- The binary is built with musl libc as a static PIE, so ASLR still applies. `ldd` on 26.11 prints `statically linked`.
- There is no dynamic loader and no shared libraries: nothing to preload, nothing to replace. It does not depend on the system's libc.
- The presenter said attackers can abuse the dynamic loader to load their own code. He also said the binary is now portable across Linux distributions.
- Not runnable here: it is a build property of the binary, not a SQL feature.
- Developer: Konstantin Bogdanov.

```text
$ ldd clickhouse    # 26.11
    statically linked
```

## Filesystem isolation

[46:28](https://youtu.be/h8EXa4HcSfw?t=2788)

- At startup the server confines itself to a private view of the filesystem, like a container but without one.
- It uses a new mount namespace: an empty read-only root, plus only the paths from the configuration. There is no shell and no other programs, and writable directories are `noexec`.
- It works with seccomp (26.10): a remote code execution has nothing to run.
- Per the demo notes, the default is `disabled`, and the packaged `config.xml` sets `best_effort`. `enforce` needs the right privileges.
- Developer: Alexey Milovidov.
- The query below only shows the settings of the sandbox server, which will likely not be in `enforce` mode.

```sql
SELECT name, value FROM system.server_settings WHERE name IN ('filesystem_isolation', 'seccomp');    -- enforce, log
```

```text
$ cat config.d/isolation.yaml

filesystem_isolation: enforce    # disabled | best_effort | enforce

$ sudo ls /proc/$(pidof clickhouse)/root/
dev  etc  home  proc  run  sys  tmp  usr  var
```

## No memory addresses, anywhere

[48:31](https://youtu.be/h8EXa4HcSfw?t=2911)

- ASLR randomizes where code and data sit in memory, and an attacker needs just one leaked pointer to defeat it. 26.11 does not show runtime addresses.
- Stack traces and crash reports show offsets inside the binary.
- The same applies to `trace_log`, `crash_log`, `stack_trace`, `processors_profile_log` and jemalloc heap profiles, and to the logs of Kafka, HDFS, NATS, Keeper and HTTP.
- `addressToSymbol` and `addressToLine` accept only offsets. Profilers, `addr2line` and flame graphs keep working.
- Developer: Raúl Marín.

## More hardening

[49:02](https://youtu.be/h8EXa4HcSfw?t=2942)

- ARM: return addresses are signed (PAC).
- Secrets are excluded from core dumps.
- The allocator aborts on a double free or a wrong size.
- Outbound TLS verifies the host name by default.
- Passwords and TOTP codes are compared in constant time.
- Native readers instead of libraries: ORC, and Parquet without Arrow.
- `HANDLER ADMIN`, `AI FUNCTIONS` and workloads are separate privileges, no longer granted by `CREATE`, `ALTER` or `DROP`.

## Who is connected to my server?

[49:34](https://youtu.be/h8EXa4HcSfw?t=2974)

- `system.connections` lists active and idle client connections.
- It covers native TCP and HTTP, including idle keep-alive connections, and shows the real client address behind a proxy.
- Enable it with `collect_connection_metrics` (off by default, server config). It needs the `SHOW CONNECTIONS` privilege.
- Per the demo notes, without the setting the table is empty, and MySQL, PostgreSQL and gRPC connections are not listed. On a default server this query returns no rows.
- Developer: Kaviraj Kanagaraj.

```sql
SELECT protocol, client_address, user, status, client_name, connected_time
FROM system.connections;
```

## Variant in Iceberg

[49:34](https://youtu.be/h8EXa4HcSfw?t=2974)

- Iceberg v3 has a `variant` type for semi-structured data. 26.10 could read it, and 26.11 can also write it.
- `Variant` and `Dynamic` columns become `variant` in the Iceberg schema. They are stored in the Parquet VARIANT binary encoding and also read from Avro.
- The presenter said ClickHouse reads Iceberg best.
- Not runnable here: it needs an Iceberg table on object storage (`IcebergS3`) or a local data lake directory.
- Developer: Konstantin Vedernikov.

```text
SET allow_insert_into_iceberg = 1;

CREATE TABLE events (id Int64,
    value Variant(Int64, String, Array(Int64)), payload Dynamic)
ENGINE = IcebergS3(...) SETTINGS iceberg_format_version = 3;

INSERT INTO events VALUES
    (1, 42, '{"user": "alice", "geo": {"city": "Amsterdam"}}'::JSON),
    (2, 'hello', [1.5, 2.5]);
```

## Iceberg: fewer requests, more threads

[50:06](https://youtu.be/h8EXa4HcSfw?t=3006)

- The experiment was adsb.exposed, 337 billion rows written to Iceberg by ClickHouse. Queries used to re-download the table metadata every time.
- Slide numbers: HEAD requests per query 1678 → 2, `LIST` requests for the metadata directory 34 → 0, and `LIST` requests across replicas 3370 → 6.
- Manifests are read ahead 64 at a time and parsed 3 times faster. Parallel replicas now work for data lake tables, not only table functions.
- Presenter's numbers, a map tile over 3.3 billion rows: 10 sec on 26.10, 1.0–1.9 sec on 26.11, and 0.7–1.2 sec on MergeTree.
- The presenter said his first attempt took about a minute per query.
- Developers: Groene AI, Alexey Milovidov, Konstantin Vedernikov.

## Iceberg on ClickBench

[53:10](https://youtu.be/h8EXa4HcSfw?t=3190)

- A new kind of ClickBench entry: Iceberg. Every system writes the dataset into an Iceberg table itself through a REST catalog with default settings, then runs the queries over that table.
- There is no tuning, no compaction and no sorting after the load. It shows how good a system is as a writer and as a reader.
- Systems: ClickHouse, DuckDB, StarRocks, Doris, Trino, Presto, Spark, DataFusion, Databend, Opteryx.
- Slide numbers (presenter's), c8g.metal-48xl: ClickHouse loads in 64 sec with a 4.95 sec hot run. DuckDB takes 69 and 10.8 sec, and StarRocks 183 and 9.1 sec.
