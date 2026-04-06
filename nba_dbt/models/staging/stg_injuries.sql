with source as (
    select * from nba_dashboard_db.raw_injuries
),

renamed as (
    select
        case 
            when team = 'Atlanta' then 'Atlanta Hawks'
            when team = 'Boston' then 'Boston Celtics'
            when team = 'Brooklyn' then 'Brooklyn Nets'
            when team = 'Charlotte' then 'Charlotte Hornets'
            when team = 'Chicago' then 'Chicago Bulls'
            when team = 'Cleveland' then 'Cleveland Cavaliers'
            when team = 'Dallas' then 'Dallas Mavericks'
            when team = 'Denver' then 'Denver Nuggets'
            when team = 'Detroit' then 'Detroit Pistons'
            when team = 'Golden State' then 'Golden State Warriors'
            when team = 'Houston' then 'Houston Rockets'
            when team = 'Indiana' then 'Indiana Pacers'
            when team = 'LAC' or team = 'Clippers' then 'LA Clippers'
            when team = 'LAL' or team = 'Lakers' then 'Los Angeles Lakers'
            when team = 'Memphis' then 'Memphis Grizzlies'
            when team = 'Miami' then 'Miami Heat'
            when team = 'Milwaukee' then 'Milwaukee Bucks'
            when team = 'Minnesota' then 'Minnesota Timberwolves'
            when team = 'New Orleans' then 'New Orleans Pelicans'
            when team = 'New York' then 'New York Knicks'
            when team = 'Oklahoma City' then 'Oklahoma City Thunder'
            when team = 'Orlando' then 'Orlando Magic'
            when team = 'Philadelphia' then 'Philadelphia 76ers'
            when team = 'Phoenix' then 'Phoenix Suns'
            when team = 'Portland' then 'Portland Trail Blazers'
            when team = 'Sacramento' then 'Sacramento Kings'
            when team = 'San Antonio' then 'San Antonio Spurs'
            when team = 'Toronto' then 'Toronto Raptors'
            when team = 'Utah' then 'Utah Jazz'
            when team = 'Washington' then 'Washington Wizards'
            else team 
        end as team_name,
        player as player_name,
        position as position,
        updated as injury_updated_date,
        status as injury_status,
        cast(scrape_date as date) as scrape_date
    from source
)

select * from renamed
