-- Scores the AI model's labels against the expected answers in seeds/, for each version of the
-- instructions. This shows whether a change to the instructions helped.
with labels as (

    select * from {{ ref('stg_claude_review_labels') }}

),

newest as (

    -- A review can be labeled twice with the same instructions, such as after its text changed.
    -- Only the newest answer counts, even if it is unusable, so that no review is scored twice.
    select
        review_id,
        model_name,
        prompt_version,
        main_topic,
        sizing_issue,
        summary,
        -- Taken before the older answers are dropped, so labeling a review again does not make
        -- the instructions look newer than they are
        min(labeled_at) over (
            partition by review_id, model_name, prompt_version
        ) as first_labeled_at,
    from labels
    qualify row_number() over (
        partition by review_id, model_name, prompt_version
        order by labeled_at desc, batch_id desc
    ) = 1

),

expected as (

    select * from {{ ref('clothing_review_expected_labels') }}

),

compared as (

    -- Unusable answers have no labels, so they count as wrong
    select
        newest.model_name,
        newest.prompt_version,
        newest.first_labeled_at,
        expected.review_group,
        coalesce(
            -- Some reviews have two topics that are both right
            newest.main_topic in (
                expected.expected_main_topic,
                coalesce(expected.also_accepted_topic, expected.expected_main_topic)
            ),
            false
        ) as is_topic_right,
        coalesce(newest.sizing_issue = expected.expected_sizing_issue, false) as is_sizing_right,
        -- Counts the words by splitting the summary at the spaces
        coalesce(array_size(split(trim(newest.summary), ' ')) <= 20, false) as is_summary_short,
    from newest
    inner join expected
        on newest.review_id = expected.review_id

)

select
    model_name,
    prompt_version,
    review_group,
    count(*) as review_count,
    count_if(is_topic_right) as right_topic_count,
    count_if(is_sizing_right) as right_sizing_count,
    count_if(is_summary_short) as short_summary_count,
    min(first_labeled_at) as first_labeled_at,
from compared
group by model_name, prompt_version, review_group
