with labels as (

    select * from {{ ref('stg_claude_review_labels') }}

),

expected as (

    select * from {{ ref('clothing_review_expected_labels') }}

),

compared as (

    -- Unusable answers have no labels, so they count as wrong
    select
        labels.model_name,
        labels.prompt_version,
        labels.labeled_at,
        expected.review_group,
        coalesce(
            labels.main_topic in (
                expected.expected_main_topic,
                coalesce(expected.also_accepted_topic, expected.expected_main_topic)
            ),
            false
        ) as is_topic_right,
        coalesce(labels.sizing_issue = expected.expected_sizing_issue, false) as is_sizing_right,
        coalesce(array_size(split(trim(labels.summary), ' ')) <= 20, false) as is_summary_short,
    from labels
    inner join expected
        on labels.review_id = expected.review_id

)

select
    model_name,
    prompt_version,
    review_group,
    count(*) as review_count,
    count_if(is_topic_right) as right_topic_count,
    count_if(is_sizing_right) as right_sizing_count,
    count_if(is_summary_short) as short_summary_count,
    min(labeled_at) as first_labeled_at,
from compared
group by model_name, prompt_version, review_group
