-- One row per star rating: what the AI model made of the reviews with 1 star, 2 stars, and so on.
-- Claude did not see the stars, so this also shows whether its labels make sense.
with labels as (

    select * from {{ ref('fct_clothing_review_labels') }}

)

select
    rating,
    count(*) as labeled_review_count,
    count_if(sentiment = 'positive') as positive_count,
    count_if(sentiment = 'mixed') as mixed_count,
    count_if(sentiment = 'negative') as negative_count,
    count_if(main_topic = 'fit') as fit_topic_count,
    count_if(main_topic = 'quality') as quality_topic_count,
    count_if(main_topic = 'style') as style_topic_count,
    count_if(main_topic = 'comfort') as comfort_topic_count,
    count_if(main_topic = 'price') as price_topic_count,
    count_if(main_topic = 'other') as other_topic_count,
from labels
group by rating
