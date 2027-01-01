-- How often the two AI models agree on the same review. Off by default, because the Cortex model
-- has never run.
{{ config(enabled=var('cortex_enabled', false)) }}

with claude as (

    select * from {{ ref('fct_clothing_review_labels') }}

),

cortex as (

    select * from {{ ref('int_cortex_review_labels') }}
    qualify row_number() over (partition by review_id order by labeled_at desc) = 1

)

select
    claude.model_name as claude_model_name,
    cortex.model_name as cortex_model_name,
    count(*) as compared_review_count,
    count_if(claude.sentiment = cortex.sentiment) as same_sentiment_count,
    count_if(claude.main_topic = cortex.main_topic) as same_main_topic_count,
    count_if(claude.sizing_issue = cortex.sizing_issue) as same_sizing_issue_count,
from claude
inner join cortex
    on claude.review_id = cortex.review_id
group by claude.model_name, cortex.model_name
