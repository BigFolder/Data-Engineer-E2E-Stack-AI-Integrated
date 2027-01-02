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

The `dbt-build` flow in `Flows/` does the same through Prefect. The flows that load or create data also build the
models that use it. See [Which flow does what](../Flows/README.md#which-flow-does-what).

The models of Claude's labels need the tables that the `label-reviews` flow creates. Run that flow once first,
without `--submit` if you only want the tables, or add `--exclude source:raw.claude_review_labels+`.
In the same way, the models of the embeddings need the `embed-reviews` flow, or
`--exclude source:raw.review_embeddings+`.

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
| `agg_clothing_reviews_by_age_group` | age group of the reviewer, from 18-24 to 65+ | Dashboards |
| `int_clothing_reviews_for_ai` (view) | review with text | The text that AI models label and embed |
| `stg_review_embeddings` (view) | embedding | Every embedding, including those of older texts |
| `fct_clothing_review_embeddings` | review with text | The chatbot's search by meaning |
| `stg_claude_review_labels` (view) | labeled review and prompt version | Checking failures and token use |
| `fct_clothing_review_labels` | labeled review | Questions about sentiment, topics and sizing |
| `agg_clothing_review_labels_by_rating` | star rating | What drives low and high ratings, and checking the labels |
| `agg_clothing_review_labels_by_product` | product (`clothing_id`) | Products that run small or large |
| `clothing_review_expected_labels` (seed) | review | The right answers for 100 reviews |
| `agg_review_label_accuracy` | version of the instructions and review group | Measuring whether a change to the instructions helped |
| `int_cortex_review_labels` (off, never run) | labeled review | The same labels from Snowflake Cortex |
| `agg_claude_vs_cortex_labels` (off, never run) | pair of AI models | How often the two agree |

If Claude gave no usable labels for a review, the build warns. It fails if that is true of more than 1% of the
labeled reviews, counting only the newest result of each review
([assert_few_unusable_labels.sql](tests/assert_few_unusable_labels.sql)). The tables built from the labels are
then skipped, so they keep their earlier contents.

Every column is described in the YAML files. dbt also saves the descriptions as comments in Snowflake.

To get the reviews that have text:

```sql
select review_id, review_title, review_text
from fct_clothing_reviews
where has_review_text
```

## Snowflake Cortex version

`int_cortex_review_labels` does the same labeling inside Snowflake with `ai_complete`. **It has been written but
never run**, because Snowflake blocks AI functions on trial accounts. On a paid account this turns it on, and
spends money on at most 50 new reviews per run:

```
python -m poetry run python -m flows.tools.run_dbt build --select int_cortex_review_labels+ --vars "cortex_enabled: true"
```

## Cleaning decisions

- **One file per year:** each CSV file holds all reviews of one year, and the newest file of each year is used.
  A new year is added to the others. A corrected file replaces only its own year: reviews that it no longer has
  disappear, and loading an older file again brings its values back.
- **Files without a year:** rows that were loaded before files had a year count as a year of their own, so they
  stay in use next to the others.
- **The year is not a date:** the dataset has no dates, and the year only says which delivery a review came from.
  `file_year` is therefore only in `stg_clothing_reviews`. In the final tables, people and the chatbot could
  mistake it for the date of a review.
- **Repeated IDs:** IDs continue from one year to the next. If a file has the same `review_id` twice, or two years
  share one, neither row is dropped. The `unique` test on `stg_clothing_reviews` fails, and the tables are not
  built, so they keep their earlier contents. A broken file no longer matters once a good one has been loaded
  after it for the same year.
- **Misspelled division:** "Initmates" becomes "Intimates" (1,502 reviews).
- **Missing categories:** "Unknown" replaces the missing division, department and class of 14 reviews.
- **HTML codes in text:** codes such as `&amp;#39;` become the character they stand for (60 reviews).
  Windows line breaks become plain ones.
- **Repeated reviews:** 21 reviews match an earlier one in everything but `review_id`. They are kept and
  flagged with `is_possible_duplicate`, because 20 of them have no text and could be different customers.
- **Left as they are:** missing titles (3,810) and texts (845) stay null. The source cut long reviews off at
  about 500 characters, and about 30 reviews have garbled accented letters.
