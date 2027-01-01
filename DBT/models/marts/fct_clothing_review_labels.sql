-- One row per review with the labels to use: the newest usable ones for the current text.
with labels as (

    select * from {{ ref('stg_claude_review_labels') }}
    -- Claude refused the others or did not finish
    where status = 'ok'

),

inputs as (

    select * from {{ ref('int_clothing_reviews_for_ai') }}

),

reviews as (

    select * from {{ ref('fct_clothing_reviews') }}

),

latest as (

    -- Labels of an older version of the text are left out
    select labels.*
    from labels
    inner join inputs
        on
            labels.review_id = inputs.review_id
            and labels.input_hash = inputs.input_hash
    -- qualify filters on the row number: 1 is the newest label of each review
    qualify row_number() over (
        partition by labels.review_id
        order by labels.labeled_at desc, labels.batch_id desc
    ) = 1

)

select
    latest.review_id,
    reviews.clothing_id,
    reviews.department_name,
    reviews.class_name,
    reviews.rating,
    latest.sentiment,
    latest.main_topic,
    latest.sizing_issue,
    latest.summary,
    latest.model_name,
    latest.prompt_version,
    latest.labeled_at,
from latest
inner join reviews
    on latest.review_id = reviews.review_id
