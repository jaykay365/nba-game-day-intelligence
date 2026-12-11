-- Staging model for raw game schedule data.
-- Uses try_cast to gracefully drop malformed rows from older scraper outputs
-- (rows with non-numeric IDs are filtered out as null).

with source as (
    select * from nba_dashboard_db.raw_games
),

renamed as (
    select
        game_id                              as game_id,
        try_cast(game_date_est as date)      as game_date,
        game_status_text                     as game_status,
        try_cast(home_team_id as bigint)     as home_team_id,
        try_cast(visitor_team_id as bigint)  as away_team_id,
        upper(trim(home_team))               as home_team_abbr,
        upper(trim(away_team))               as away_team_abbr,
        -- playoff metadata (null for files scraped before these columns existed)
        try_cast(season_type as integer)     as season_type,
        game_note                            as game_note,
        series_summary                       as series_summary,
        try_cast(home_score as integer)      as home_score,
        try_cast(away_score as integer)      as away_score
    from source
    where game_id is not null
      and game_id != ''
)

select *
from renamed
where home_team_id is not null
  and away_team_id is not null
  and game_date is not null
