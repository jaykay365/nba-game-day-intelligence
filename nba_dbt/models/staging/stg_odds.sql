with source as (
    select * from nba_dashboard_db.raw_odds
),

renamed as (
    select
        game_id_txt as game_id,
        cast(from_iso8601_timestamp(commence_time) as timestamp) as commence_time,
        -- Normalize Odds API team names to abbreviations
        case
            when home_team = 'Atlanta Hawks' then 'ATL'
            when home_team = 'Boston Celtics' then 'BOS'
            when home_team = 'Brooklyn Nets' then 'BKN'
            when home_team = 'Charlotte Hornets' then 'CHA'
            when home_team = 'Chicago Bulls' then 'CHI'
            when home_team = 'Cleveland Cavaliers' then 'CLE'
            when home_team = 'Dallas Mavericks' then 'DAL'
            when home_team = 'Denver Nuggets' then 'DEN'
            when home_team = 'Detroit Pistons' then 'DET'
            when home_team = 'Golden State Warriors' then 'GSW'
            when home_team = 'Houston Rockets' then 'HOU'
            when home_team = 'Indiana Pacers' then 'IND'
            when home_team in ('LA Clippers', 'Los Angeles Clippers') then 'LAC'
            when home_team = 'Los Angeles Lakers' then 'LAL'
            when home_team = 'Memphis Grizzlies' then 'MEM'
            when home_team = 'Miami Heat' then 'MIA'
            when home_team = 'Milwaukee Bucks' then 'MIL'
            when home_team = 'Minnesota Timberwolves' then 'MIN'
            when home_team = 'New Orleans Pelicans' then 'NOP'
            when home_team = 'New York Knicks' then 'NYK'
            when home_team = 'Oklahoma City Thunder' then 'OKC'
            when home_team = 'Orlando Magic' then 'ORL'
            when home_team = 'Philadelphia 76ers' then 'PHI'
            when home_team = 'Phoenix Suns' then 'PHX'
            when home_team = 'Portland Trail Blazers' then 'POR'
            when home_team = 'Sacramento Kings' then 'SAC'
            when home_team = 'San Antonio Spurs' then 'SAS'
            when home_team = 'Toronto Raptors' then 'TOR'
            when home_team = 'Utah Jazz' then 'UTA'
            when home_team = 'Washington Wizards' then 'WAS'
            else upper(trim(home_team))
        end as home_team_abbr,
        case
            when away_team = 'Atlanta Hawks' then 'ATL'
            when away_team = 'Boston Celtics' then 'BOS'
            when away_team = 'Brooklyn Nets' then 'BKN'
            when away_team = 'Charlotte Hornets' then 'CHA'
            when away_team = 'Chicago Bulls' then 'CHI'
            when away_team = 'Cleveland Cavaliers' then 'CLE'
            when away_team = 'Dallas Mavericks' then 'DAL'
            when away_team = 'Denver Nuggets' then 'DEN'
            when away_team = 'Detroit Pistons' then 'DET'
            when away_team = 'Golden State Warriors' then 'GSW'
            when away_team = 'Houston Rockets' then 'HOU'
            when away_team = 'Indiana Pacers' then 'IND'
            when away_team in ('LA Clippers', 'Los Angeles Clippers') then 'LAC'
            when away_team = 'Los Angeles Lakers' then 'LAL'
            when away_team = 'Memphis Grizzlies' then 'MEM'
            when away_team = 'Miami Heat' then 'MIA'
            when away_team = 'Milwaukee Bucks' then 'MIL'
            when away_team = 'Minnesota Timberwolves' then 'MIN'
            when away_team = 'New Orleans Pelicans' then 'NOP'
            when away_team = 'New York Knicks' then 'NYK'
            when away_team = 'Oklahoma City Thunder' then 'OKC'
            when away_team = 'Orlando Magic' then 'ORL'
            when away_team = 'Philadelphia 76ers' then 'PHI'
            when away_team = 'Phoenix Suns' then 'PHX'
            when away_team = 'Portland Trail Blazers' then 'POR'
            when away_team = 'Sacramento Kings' then 'SAC'
            when away_team = 'San Antonio Spurs' then 'SAS'
            when away_team = 'Toronto Raptors' then 'TOR'
            when away_team = 'Utah Jazz' then 'UTA'
            when away_team = 'Washington Wizards' then 'WAS'
            else upper(trim(away_team))
        end as away_team_abbr,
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