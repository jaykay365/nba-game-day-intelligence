with source as (
    select * from nba_dashboard_db.raw_games
),

renamed as (
    select
        game_id as game_id,
        cast(game_date_est as date) as game_date,
        game_status_text as game_status,
        cast(home_team_id as bigint) as home_team_id,
        cast(visitor_team_id as bigint) as away_team_id,
        upper(trim(home_team)) as home_team_abbr,
        upper(trim(away_team)) as away_team_abbr
    from source
)

select * from renamed