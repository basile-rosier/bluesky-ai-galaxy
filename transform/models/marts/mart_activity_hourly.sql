-- No text and no author id here: this table can be published.
select
    date_trunc('hour', posted_at)       as activity_hour,
    count(*)                            as posts,
    count(distinct author_id)           as authors,
    count(*) filter (where is_repeat)   as repeated_posts
from {{ ref('int_posts_flagged') }}
group by activity_hour
order by activity_hour
