with reviews as (

    select * from {{ ref('fct_clothing_reviews') }}

),

prepared as (

    select
        review_id,
        coalesce('Title: ' || review_title || '\n\n', '') || review_text as input_text,
    from reviews
    where has_review_text

)

select
    review_id,
    input_text,
    md5(input_text) as input_hash,
from prepared
