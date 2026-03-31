with source as (
    select * from nba_dashboard_db.raw_odds
),

renamed as (
    select
        game_id_txt as game_id,
        cast(from_iso8601_timestamp(commence_time) as timestamp) as commence_time,
        home_team as home_team,
        away_team as away_team,
        bookmaker as bookmaker,
        try_cast(ml_home as double) as moneyline_home,
        try_cast(ml_away as double) as moneyline_away,
        try_cast(spread_home as double) as spread_home,
        try_cast(spread_away as double) as spread_away,
        try_cast(total_over as double) as total_over,
        try_cast(total_under as double) as total_under,
        cast(from_iso8601_timestamp(scrape_timestamp) as timestamp) as scrape_timestamp
    from source
)

select * from renamed
