with source as (
    select * from nba_dashboard_db.raw_injuries
),

renamed as (
    select
        team as team_name,
        player as player_name,
        position as position,
        updated as injury_updated_date,
        status as injury_status,
        cast(scrape_date as date) as scrape_date
    from source
)

select * from renamed
