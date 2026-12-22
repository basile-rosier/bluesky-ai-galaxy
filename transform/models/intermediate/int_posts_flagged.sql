-- Spam is flagged here, never removed: each mart decides what to do with it.
with posts as (
    select * from {{ ref('stg_bluesky__posts') }}
),

without_links as (
    select
        *,
        -- Bluesky often shows links without "https://", as in "site.com/page...".
        regexp_replace(
            lower(post_text),
            'https?://\S+|\bwww\.\S+|\b([a-z0-9-]+\.)+[a-z]{2,}/\S*',
            ' ',
            'g'
        ) as text_without_links
    from posts
),

normalized as (
    select
        * exclude (text_without_links),
        -- A whole number becomes a single 0, so that "9 jobs" equals "10 jobs".
        trim(
            regexp_replace(
                regexp_replace(text_without_links, '[0-9]+', '0', 'g'),
                '\s+', ' ', 'g'
            )
        ) as normalized_text
    from without_links
),

flagged as (
    select
        *,

        -- Per author: two people can both write "AI slop" on their own.
        row_number() over (
            partition by author_id, normalized_text
            order by posted_at, post_id
        ) > 1 as is_repeat,

        normalized_text = '' as is_empty,

        -- Per UTC day. Some may be real, talkative people: do not exclude them.
        count(*) over (
            partition by author_id, cast(posted_at as date)
        ) >= 20 as is_heavy_author

    from normalized
)

select * from flagged
