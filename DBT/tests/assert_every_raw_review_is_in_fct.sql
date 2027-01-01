-- Every REVIEW_ID in RAW must reach the reviews table. Returns the ones that do not.
select distinct source.review_id
from {{ source('raw', 'clothing_reviews') }} as source
left join {{ ref('fct_clothing_reviews') }} as reviews
    on source.review_id = reviews.review_id
where reviews.review_id is null
