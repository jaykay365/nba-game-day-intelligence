with source as (
    select * from nba_dashboard_db.raw_games
),

renamed as (
    select
        game_id as game_id,
        cast(game_date_est as date) as game_date,
        game_status_text as game_status,
        home_team_id as home_team_id,
        visitor_team_id as away_team_id,
        home_team as home_team,
        away_team as away_team
    from source
)

select * from renamed
