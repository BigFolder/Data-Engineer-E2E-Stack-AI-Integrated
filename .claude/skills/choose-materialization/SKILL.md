---
name: choose-materialization
description: Decide whether a dbt model should be a view, table, incremental or ephemeral model, based on measurements. Use when adding a model, when a build or query is slow or costly, when source data grows, or when asked how a model should be materialized.
---

# Choose a materialization

Row count alone does not decide this. Compare what it costs to build the model with how often it is read and
how often its data changes. Start simple, measure, and move to something more complex only for a reason you
can state in numbers.

## Decide

Take the first row that fits.

| Situation | Use |
|---|---|
| Each row costs money or cannot be reproduced, such as AI enrichment | **incremental**, at any size |
| A full build is too slow or costly, and only some rows change between runs | **incremental** |
| People, dashboards or the AI features query it directly | **table** |
| Several models or tests read it, and it is slow to compute | **table** |
| It only renames, casts or cleans, or is cheap to compute | **view** |
| It is a small piece of logic used by one model | a CTE in that model |

Avoid `ephemeral`: it cannot be queried, which makes it hard to debug.

The folder defaults in `DBT/dbt_project.yml` already match this table for most models: views for staging and
intermediate, tables for marts. Keep the default unless a measurement says otherwise.

## Measure

Run these with the query tool from `Flows/`.

Size of the tables a model reads:

```sql
select TABLE_SCHEMA, TABLE_NAME, ROW_COUNT, round(BYTES / 1e6, 1) as MB
from INFORMATION_SCHEMA.TABLES
where TABLE_SCHEMA in ('RAW', 'ANALYTICS')
```

Recent build and query times for this login:

```sql
select QUERY_TYPE, TOTAL_ELAPSED_TIME / 1000 as SECONDS, ROWS_PRODUCED, left(QUERY_TEXT, 80) as SQL_TEXT
from table(INFORMATION_SCHEMA.QUERY_HISTORY_BY_USER(RESULT_LIMIT => 100))
order by TOTAL_ELAPSED_TIME desc
```

A view has no build time. To see what it costs, time a query that reads every column. Repeating the same query
can return a cached result in milliseconds, so use the first run.

Starting points, to adjust as the project grows:

- **View to table:** reading it takes more than about 5 seconds, and it is read more than it is rebuilt.
- **Table to incremental:** a full build takes more than about 5 minutes on the extra-small warehouse.

The warehouse bills at least 60 seconds each time it starts, so making a 2-second build faster saves nothing.

## If you choose incremental

Incremental models add ways to be wrong without an error, so settle each of these first:

1. **Key.** Set `unique_key` to the tested primary key.
2. **New rows.** Filter inside `is_incremental()` on a column that only moves forward, such as the load time.
   The clothing reviews have no review date, so carry `loaded_at` from staging.
3. **Strategy.** `append` if rows never change, otherwise `merge`. With `append`, prove that a repeat run
   adds nothing.
4. **Late or changed rows.** Say what happens to them, and to rows deleted from the source.
5. **Changed logic.** Old rows keep the old logic until a full refresh. Ask before running one.

For models where each row costs money:

- Process only rows whose input is new or has changed. Store a hash of the input text to detect that.
- Store the model name and prompt version with each row.
- Set `full_refresh: false`, so `--full-refresh` cannot pay for every row again by accident.
- Estimate the cost for the number of rows, and get approval, before the first run.

Build twice, and check that the second run changes nothing.

## Report

State the choice, the measurement behind it, and what would change it. For example: "Table. Dashboards read
it, and it builds in 0.9 seconds from 23,486 rows. Reconsider incremental if builds pass 5 minutes."
