with source as (
    select * from nba_dashboard_db.raw_injuries
),

renamed as (
    select
        -- Normalize CBS Sports team names to abbreviations for consistent joins
        case
            when team = 'Atlanta' then 'ATL'
            when team = 'Boston' then 'BOS'
            when team = 'Brooklyn' then 'BKN'
            when team = 'Charlotte' then 'CHA'
            when team = 'Chicago' then 'CHI'
            when team = 'Cleveland' then 'CLE'
            when team = 'Dallas' then 'DAL'
            when team = 'Denver' then 'DEN'
            when team = 'Detroit' then 'DET'
            when team = 'Golden State' then 'GSW'
            when team = 'Houston' then 'HOU'
            when team = 'Indiana' then 'IND'
            when team = 'LAC' or team = 'Clippers' or team = 'LA Clippers' then 'LAC'
            when team = 'LAL' or team = 'Lakers' or team = 'Los Angeles' then 'LAL'
            when team = 'Memphis' then 'MEM'
            when team = 'Miami' then 'MIA'
            when team = 'Milwaukee' then 'MIL'
            when team = 'Minnesota' then 'MIN'
            when team = 'New Orleans' then 'NOP'
            when team = 'New York' then 'NYK'
            when team = 'Oklahoma City' then 'OKC'
            when team = 'Orlando' then 'ORL'
            when team = 'Philadelphia' then 'PHI'
            when team = 'Phoenix' then 'PHX'
            when team = 'Portland' then 'POR'
            when team = 'Sacramento' then 'SAC'
            when team = 'San Antonio' then 'SAS'
            when team = 'Toronto' then 'TOR'
            when team = 'Utah' then 'UTA'
            when team = 'Washington' then 'WAS'
            else upper(trim(team))
        end as team_abbr,
        player as player_name,
        position as position,
        updated as injury_updated_date,
        status as injury_status,
        cast(scrape_date as date) as scrape_date
    from source
)

select * from renamed