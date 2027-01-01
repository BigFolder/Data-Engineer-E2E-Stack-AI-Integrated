-- The exact text an AI model gets for each review: the title, if there is one, and the review.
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
    -- A fingerprint of the text. If the text changes, so does this, and the review is labeled again
    md5(input_text) as input_hash,
from prepared
