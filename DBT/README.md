# DBT

dbt models that turn the tables in `RAW` into documented, tested models in `ANALYTICS`.

## Run it

Needs the deployed Snowflake infrastructure, the loaded clothing reviews, and the `DBT_SNOWFLAKE_` settings
in `Flows/.env`. Run these from `Flows/`:

```
python -m poetry run python -m flows.tools.run_dbt debug
python -m poetry run python -m flows.tools.run_dbt build
```

`build` creates the models and runs their tests. To build one model and everything that depends on it, add
`--select stg_clothing_reviews+`.

The `clothing-reviews` flow in `Flows/` also builds these models after loading new data.

To check the SQL style, run this from `DBT/`. Use `fix` instead of `lint` to correct most problems:

```
python -m poetry -P ../Flows run sqlfluff lint models tests
```

## Models

| Model | One row per | Use it for |
|---|---|---|
| `stg_clothing_reviews` (view) | review | Cleaned source data, for other models to build on |
| `fct_clothing_reviews` | review | Questions about reviews, and the AI features |
| `agg_clothing_reviews_by_department` | department | Dashboards |
| `agg_clothing_reviews_by_product` | product (`clothing_id`) | Dashboards. Most products have only a few reviews |

Every column is described in the YAML files. dbt also saves the descriptions as comments in Snowflake.

To get the reviews that have text:

```sql
select review_id, review_title, review_text
from fct_clothing_reviews
where has_review_text
```

## Cleaning decisions

- **Reviews loaded more than once:** only the latest load of each `review_id` is kept.
- **Misspelled division:** "Initmates" becomes "Intimates" (1,502 reviews).
- **Missing categories:** "Unknown" replaces the missing division, department and class of 14 reviews.
- **HTML codes in text:** codes such as `&amp;#39;` become the character they stand for (60 reviews).
  Windows line breaks become plain ones.
- **Repeated reviews:** 21 reviews match an earlier one in everything but `review_id`. They are kept and
  flagged with `is_possible_duplicate`, because 20 of them have no text and could be different customers.
- **Left as they are:** missing titles (3,810) and texts (845) stay null. The source cut long reviews off at
  about 500 characters, and about 30 reviews have garbled accented letters.
