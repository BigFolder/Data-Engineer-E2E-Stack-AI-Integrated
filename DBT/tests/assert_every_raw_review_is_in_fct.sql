-- Every REVIEW_ID in the newest file of each year must reach the reviews table. Returns the ones
-- that do not. Older files are left out, because a newer file of the same year can drop reviews on
-- purpose. It finds the files in its own way, without the staging model, so that a mistake there
-- shows.
with files as (

    select
        _file_year,
        _source_file,
        max(_loaded_at) as last_loaded_at,
    from {{ source('raw', 'clothing_reviews') }}
    group by _file_year, _source_file

),

current_files as (

    select
        _file_year,
        _source_file,
    from files
    qualify row_number() over (
        partition by _file_year
        order by last_loaded_at desc nulls last, _source_file desc nulls last
    ) = 1

)

select distinct source.review_id
from {{ source('raw', 'clothing_reviews') }} as source
inner join current_files
    on
        source._source_file = current_files._source_file
        -- Also matches rows without a year, which "=" would leave out
        and source._file_year is not distinct from current_files._file_year
left join {{ ref('fct_clothing_reviews') }} as reviews
    on source.review_id = reviews.review_id
where reviews.review_id is null
