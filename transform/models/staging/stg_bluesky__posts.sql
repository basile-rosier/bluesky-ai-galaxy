with source as (
    select * from {{ source('bluesky', 'posts') }}
),

renamed as (
    select
        did || '/' || rkey        as post_id,
        did                       as author_id,
        text                      as post_text,
        make_timestamp(time_us)   as posted_at  -- microseconds, UTC

    from source
),

-- Each run of collect.py restarts a few seconds before the end of the previous
-- one, so the same post can be in two files.
deduplicated as (
    select *
    from renamed
    qualify row_number() over (partition by post_id order by posted_at) = 1
)

select * from deduplicated
