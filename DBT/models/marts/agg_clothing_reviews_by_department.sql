-- One row per department. count_if counts the rows where the condition is true.
with reviews as (

    select * from {{ ref('fct_clothing_reviews') }}

),

summarized as (

    select
        department_name,
        count(distinct clothing_id) as product_count,
        count(*) as review_count,
        count_if(has_review_text) as review_with_text_count,
        round(avg(rating), 2) as average_rating,
        count_if(rating <= 2) as low_rating_count,
        count_if(is_recommended) as recommended_count,
        round(100 * count_if(is_recommended) / count(*), 1) as recommended_percentage,
    from reviews
    group by department_name

)

select * from summarized
