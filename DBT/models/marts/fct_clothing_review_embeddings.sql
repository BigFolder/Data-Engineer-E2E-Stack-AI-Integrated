-- One row per review with the embedding to search: the newest one of the current text.
with embeddings as (

    select * from {{ ref('stg_review_embeddings') }}

),

inputs as (

    select * from {{ ref('int_clothing_reviews_for_ai') }}

)

select
    embeddings.review_id,
    embeddings.model_name,
    embeddings.embedding,
from embeddings
inner join inputs
    on
        embeddings.review_id = inputs.review_id
        and embeddings.input_hash = inputs.input_hash
qualify row_number() over (
    partition by embeddings.review_id
    order by embeddings.embedded_at desc
) = 1
