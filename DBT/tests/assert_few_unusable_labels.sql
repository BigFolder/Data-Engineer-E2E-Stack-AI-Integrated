-- At most 1% of the labeled reviews may have unusable labels from Claude. A few are expected, and
-- only give a warning on the status column. More than that means something is wrong, such as the
-- instructions or the token limit. Returns one row with the numbers if there are too many.
with labels as (

    select * from {{ ref('stg_claude_review_labels') }}

),

latest as (

    -- Only the newest result of each review counts, so a failure stops counting once newer labels
    -- are usable. Unlike in fct_clothing_review_labels, the newest result counts even if it is
    -- unusable or for an older text, because this checks Claude's answers, not the labels in use.
    select
        review_id,
        status,
    from labels
    qualify row_number() over (
        partition by review_id
        order by labeled_at desc, batch_id desc
    ) = 1

),

summarized as (

    select
        count(*) as labeled_review_count,
        -- "is distinct from" also counts a missing status as unusable
        count_if(status is distinct from 'ok') as unusable_review_count,
    from latest

)

select
    labeled_review_count,
    unusable_review_count,
    -- div0 returns 0 instead of an error if there are no labels yet
    round(100 * div0(unusable_review_count, labeled_review_count), 2) as unusable_percent,
from summarized
-- Compares the counts, because the rounded percentage could hide a small excess
where unusable_review_count > 0.01 * labeled_review_count
