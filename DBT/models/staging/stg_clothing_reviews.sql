-- Cleans the reviews as they were loaded: keeps the newest file of each year, fixes the text, and
-- gives the columns clear names. Everything about reviews is built on this model.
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
        _file_year,
    from {{ source('raw', 'clothing_reviews') }}

),

current_files as (

    -- Each file holds all reviews of one year, and RAW keeps the older files. Only the file loaded
    -- last for a year counts, so a new year is added to the others, and a corrected file replaces
    -- only its own year. Reviews that the newer file no longer has disappear, and loading an older
    -- file again brings its values back. A review_id that is repeated, in one file or in two years,
    -- is kept on purpose: the unique test must see it, and stop the tables from being built.
    select *
    from source
    -- Compares files, not load times, because the rows of one file can differ slightly in time.
    -- "is not distinct from" also keeps rows without a file name, so that a test reports them.
    qualify _source_file is not distinct from first_value(_source_file) over (
        -- Rows from before files had a year have none. They form a group of their own, so they
        -- stay in use next to the real years.
        partition by _file_year
        order by _loaded_at desc nulls last, _source_file desc nulls last
    )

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
        _file_year as file_year,
    from current_files

)

select * from cleaned
