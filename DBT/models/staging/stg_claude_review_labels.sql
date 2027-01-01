-- Every result we got from Claude, with unusable answers and older labels included. Only renames a
-- column. fct_clothing_review_labels picks the labels to use.
with labels as (

    select * from {{ source('raw', 'claude_review_labels') }}

),

renamed as (

    select
        review_id,
        input_hash,
        status,
        sentiment,
        main_topic,
        sizing_issue,
        summary,
        input_tokens,
        output_tokens,
        model as model_name,
        prompt_version,
        batch_id,
        labeled_at,
    from labels

)

select * from renamed
