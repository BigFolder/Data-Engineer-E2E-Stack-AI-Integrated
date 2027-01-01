-- One row per product, with the same measures as the summary by department.
with reviews as (

    select * from {{ ref('fct_clothing_reviews') }}

),

summarized as (

    -- Division is left out because about one product in six is sold in two divisions
    select
        clothing_id,
        -- The most common value, because a product's reviews can disagree: 1119 has two classes
        mode(department_name) as department_name,
        mode(class_name) as class_name,
        count(*) as review_count,
        count_if(has_review_text) as review_with_text_count,
        round(avg(rating), 2) as average_rating,
        count_if(rating <= 2) as low_rating_count,
        count_if(is_recommended) as recommended_count,
        round(100 * count_if(is_recommended) / count(*), 1) as recommended_percentage,
    from reviews
    group by clothing_id

)

select * from summarized
