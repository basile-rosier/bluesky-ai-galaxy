-- Several posts about AI arrive every minute: more than 10 minutes without any
-- means that the collection missed a period. Returns the gaps.
with posts as (
    select
        posted_at,
        lag(posted_at) over (order by posted_at) as previous_posted_at
    from {{ ref('stg_bluesky__posts') }}
)

select
    previous_posted_at             as gap_start,
    posted_at                      as gap_end,
    posted_at - previous_posted_at as gap_duration
from posts
where posted_at - previous_posted_at > interval 10 minutes
