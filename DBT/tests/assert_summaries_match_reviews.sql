-- Each summary must add up to the reviews table. Returns a row for each summary that does not.
with reviews as (

    select
        count(*) as review_count,
        count_if(has_review_text) as review_with_text_count,
        count_if(rating <= 2) as low_rating_count,
        count_if(is_recommended) as recommended_count,
    from {{ ref('fct_clothing_reviews') }}

),

summaries as (

    {% for model in [
        'agg_clothing_reviews_by_department',
        'agg_clothing_reviews_by_product',
        'agg_clothing_reviews_by_age_group',
    ] %}
    select
        '{{ model }}' as model_name,
        sum(review_count) as review_count,
        sum(review_with_text_count) as review_with_text_count,
        sum(low_rating_count) as low_rating_count,
        sum(recommended_count) as recommended_count,
    from {{ ref(model) }}
    {% if not loop.last %} union all {% endif %}
    {% endfor %}

)

select summaries.*
from summaries
cross join reviews
where
    summaries.review_count is distinct from reviews.review_count
    or summaries.review_with_text_count is distinct from reviews.review_with_text_count
    or summaries.low_rating_count is distinct from reviews.low_rating_count
    or summaries.recommended_count is distinct from reviews.recommended_count
