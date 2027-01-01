-- One row per review, ready to use. The summary tables are built from it.
with reviews as (

    select * from {{ ref('stg_clothing_reviews') }}

),

flagged as (

    -- loaded_at is left out because it could be mistaken for the date of the review
    select
        review_id,
        clothing_id,
        division_name,
        department_name,
        class_name,
        reviewer_age,
        rating,
        is_recommended,
        positive_feedback_count,
        review_title,
        review_text,
        has_review_text,
        -- Flagged, not dropped: most have no text, so two customers could have left the same values
        row_number() over (
            partition by
                clothing_id,
                division_name,
                department_name,
                class_name,
                reviewer_age,
                rating,
                is_recommended,
                positive_feedback_count,
                review_title,
                review_text
            order by review_id
        ) > 1 as is_possible_duplicate,
    from reviews

)

select * from flagged
