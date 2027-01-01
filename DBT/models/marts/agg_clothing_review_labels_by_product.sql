-- One row per product: how it does in the AI model's labels, such as how often it runs small.
with labels as (

    select * from {{ ref('fct_clothing_review_labels') }}

),

products as (

    -- For the category, because a product's reviews can disagree
    select * from {{ ref('agg_clothing_reviews_by_product') }}

),

summarized as (

    select
        clothing_id,
        count(*) as labeled_review_count,
        round(avg(rating), 2) as average_rating,
        count_if(sentiment = 'positive') as positive_count,
        count_if(sentiment = 'mixed') as mixed_count,
        count_if(sentiment = 'negative') as negative_count,
        count_if(sizing_issue = 'runs_small') as runs_small_count,
        count_if(sizing_issue = 'runs_large') as runs_large_count,
        count_if(main_topic = 'quality' and sentiment != 'positive') as quality_complaint_count,
    from labels
    group by clothing_id

)

select
    summarized.clothing_id,
    products.department_name,
    products.class_name,
    summarized.labeled_review_count,
    summarized.average_rating,
    summarized.positive_count,
    summarized.mixed_count,
    summarized.negative_count,
    summarized.runs_small_count,
    summarized.runs_large_count,
    summarized.quality_complaint_count,
    round(100 * summarized.runs_small_count / summarized.labeled_review_count, 1)
        as runs_small_percentage,
    round(100 * summarized.runs_large_count / summarized.labeled_review_count, 1)
        as runs_large_percentage,
from summarized
inner join products
    on summarized.clothing_id = products.clothing_id
