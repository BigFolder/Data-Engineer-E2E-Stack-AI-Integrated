-- Every embedding, with older texts and models included. Only renames a column.
-- fct_clothing_review_embeddings picks the ones to use.
with embeddings as (

    select * from {{ source('raw', 'review_embeddings') }}

),

renamed as (

    select
        review_id,
        input_hash,
        model as model_name,
        embedding,
        embedded_at,
    from embeddings

)

select * from renamed
