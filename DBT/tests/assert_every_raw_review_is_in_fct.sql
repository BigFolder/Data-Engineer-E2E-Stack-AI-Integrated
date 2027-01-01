-- Every REVIEW_ID in the file that was loaded last must reach the reviews table. Returns the ones
-- that do not. Older files are left out, because a newer file can drop reviews on purpose.
-- It finds the file in its own way, without the staging model, so that a mistake there shows.
with current_file as (

    select _source_file
    from {{ source('raw', 'clothing_reviews') }}
    group by _source_file
    order by max(_loaded_at) desc nulls last, _source_file desc nulls last
    limit 1

)

select distinct source.review_id
from {{ source('raw', 'clothing_reviews') }} as source
inner join current_file
    on source._source_file = current_file._source_file
left join {{ ref('fct_clothing_reviews') }} as reviews
    on source.review_id = reviews.review_id
where reviews.review_id is null
