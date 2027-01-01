-- Cleans the reviews as they were loaded: keeps the newest copy of each, fixes the text, and gives
-- the columns clear names. Everything about reviews is built on this model.
with source as (

    select
        review_id,
        clothing_id,
        age,
        title,
        review_text,
        rating,
        recommended_ind,
        positive_feedback_count,
        division_name,
        department_name,
        class_name,
        _source_file,
        _loaded_at,
    from {{ source('raw', 'clothing_reviews') }}

),

latest_load as (

    -- The loader adds a changed file next to the old one, so a review can be in RAW more than once
    select *
    from source
    qualify row_number() over (
        partition by review_id
        order by _loaded_at desc, _source_file desc
    ) = 1

),

cleaned as (

    select
        review_id,
        clothing_id,
        age as reviewer_age,
        {{ clean_text('title') }} as review_title,
        {{ clean_text('review_text') }} as review_text,
        review_text is not null as has_review_text,
        rating,
        recommended_ind = 1 as is_recommended,
        positive_feedback_count,
        -- The source misspells this division as "Initmates"
        case
            when division_name = 'Initmates' then 'Intimates'
            else coalesce(division_name, 'Unknown')
        end as division_name,
        -- A label instead of null, so these reviews stay visible in dashboards and filters
        coalesce(department_name, 'Unknown') as department_name,
        coalesce(class_name, 'Unknown') as class_name,
        _source_file as source_file,
        _loaded_at as loaded_at,
    from latest_load

)

select * from cleaned
