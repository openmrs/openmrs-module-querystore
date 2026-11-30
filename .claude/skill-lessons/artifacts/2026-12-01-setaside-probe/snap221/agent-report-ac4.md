I ran all four items the hook flagged. The answer holds with one addition: on MySQL, an upper-case form of a stored UUID is not treated as unknown, so it returns rows instead of an empty result.

**1. Very many UUIDs on MySQL: no error.** I started my own MySQL 8.0.34 (port 18306, data in `../mysql/data`) and ran the `uuid = '…' or …` filter against a `char(38)` table. 1000, 20000 and 100000 OR'd UUIDs all returned 0 rows without error, in both `utf8mb3_general_ci` (OpenMRS's utf8 default) and `utf8mb4_0900_ai_ci`. Controls: the exact UUID returned 1 row, a random UUID 0, and 19999 random UUIDs plus the known one returned 1 (`log/mysql-probe.txt`). So the StackOverflowError is H2-only, which means it shows up in tests, not on a production database.

**2. A GET with many UUIDs fails in Tomcat before reaching the module.** I ran an embedded Tomcat 9.0.115 on port 18380 with its default `maxHttpHeaderSize=8192` and called the day-view URL with repeated `providerUuids`:
- 150 values (URL length 7747): 200, and all 150 values reached the servlet.
- 160 values (URL length 8257) and more: **400 "Request header is too large"**.

The evidence is in `log/tomcat-urllimit.txt`. Master gives the same 400, since Tomcat rejects the request before any module code runs. In practice, a calendar request with about 155 or more selected UUIDs across the three filters gets an error, on head and on master alike. So the GET endpoints can never deliver the 20000 values that triggered the H2 overflow.

**3. Upper-case and trailing-space UUIDs on MySQL: they match, so the result is not empty.**

| Value sent (stored UUID is lowercase) | `utf8mb3_general_ci` | `utf8mb4_0900_ai_ci` |
|---|---|---|
| upper-case UUID | 1 row | 1 row |
| UUID + trailing space | 1 row | 0 |
| leading space, empty, blank, 100000 characters, UUID+`x` | 0 | 0 |

So on MySQL, `providerUuids`, `locationUuids` and the search's `serviceUuids` return rows for an upper-case UUID (and, under utf8mb3, for one with a trailing space). The summary's `serviceUuids` check is done in Java with `serviceUuids.contains(service.getUuid())`, which is case-sensitive. For `serviceUuids=<UPPERCASE>`, the summary would therefore return `[]` while `GET /appointments` returns that service's appointments, so the month and day views would disagree. On master the GET endpoints ignore the parameters, and search already behaved this way. On H2 (the test database) all of these return empty, as in my first report.

This MySQL evidence comes from running the SQL condition the DAO builds on my own mysqld, not from the module running on MySQL. The module's tests only run on H2, and Connector/J by default sends the query with the values inlined, the same way I sent it.

**Left in place:**
- `../mysql/` (data directory; I shut mysqld down cleanly with `mysqladmin`).
- `../probe/mysql_probe.py` and `.sql`, and `../probe/tomcat/` (source, classes and Tomcat base directory).
- `log/mysql-probe.txt`, `log/tomcat-urllimit.txt` and `log/tomcat-stderr.log`.
- The earlier worktrees and logs.
