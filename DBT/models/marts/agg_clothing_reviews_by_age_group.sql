-- One row per age group of the reviewers, with the same measures as the summary by department.
with reviews as (

    select * from {{ ref('fct_clothing_reviews') }}

),

grouped as (

    select
        *,
        -- There is no "else" on purpose. The source has no reviewers under 18, so one would get
        -- no age group and fail the not_null test, instead of being counted under a wrong name.
        case
            when reviewer_age between 18 and 24 then '18-24'
            when reviewer_age between 25 and 34 then '25-34'
            when reviewer_age between 35 and 44 then '35-44'
            when reviewer_age between 45 and 54 then '45-54'
            when reviewer_age between 55 and 64 then '55-64'
            when reviewer_age >= 65 then '65+'
        end as age_group,
    from reviews

),

summarized as (

    select
        age_group,
        count(distinct clothing_id) as product_count,
        count(*) as review_count,
        count_if(has_review_text) as review_with_text_count,
        round(avg(rating), 2) as average_rating,
        count_if(rating <= 2) as low_rating_count,
        count_if(is_recommended) as recommended_count,
        round(100 * count_if(is_recommended) / count(*), 1) as recommended_percentage,
    from grouped
    group by age_group

)

select * from summarized
