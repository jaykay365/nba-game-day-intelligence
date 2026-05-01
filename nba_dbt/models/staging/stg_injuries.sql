-- Staging model for raw injury data from ESPN.
-- Source CSV columns: team_abbr, player, position, status, injury, updated, scrape_date
-- The team_abbr column already contains 3-letter codes, so no name → abbr mapping needed.

with source as (
    select * from nba_dashboard_db.raw_injuries
),

renamed as (
    select
        upper(trim(team_abbr))         as team_abbr,
        player                          as player_name,
        position                        as position,
        status                          as injury_status,
        injury                          as injury_description,
        updated                         as injury_updated_date,
        try_cast(scrape_date as date)   as scrape_date
    from source
    where team_abbr is not null
      and team_abbr != ''
)

select * from renamed
