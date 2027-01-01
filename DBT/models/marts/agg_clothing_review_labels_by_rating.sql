with labels as (

    select * from {{ ref('fct_clothing_review_labels') }}

)

select
    rating,
    count(*) as labeled_review_count,
    count_if(sentiment = 'positive') as positive_count,
    count_if(sentiment = 'mixed') as mixed_count,
    count_if(sentiment = 'negative') as negative_count,
from labels
group by rating
