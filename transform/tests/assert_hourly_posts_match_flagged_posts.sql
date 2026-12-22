-- No post may be lost or counted twice between int_posts_flagged and the mart.
with mart as (
    select coalesce(sum(posts), 0) as nb_posts from {{ ref('mart_activity_hourly') }}
),

flagged as (
    select count(*) as nb_posts from {{ ref('int_posts_flagged') }}
)

select
    mart.nb_posts    as mart_posts,
    flagged.nb_posts as flagged_posts
from mart
cross join flagged
where mart.nb_posts != flagged.nb_posts
