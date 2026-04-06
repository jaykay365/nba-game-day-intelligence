with games as (
    select * from {{ ref('stg_games') }}
),

odds as (
    select * from {{ ref('stg_odds') }}
),

injuries as (
    select * from {{ ref('stg_injuries') }}
),

-- Aggregate injuries per team to see how many players are out/questionable
team_injuries as (
    select
        team_name,
        count(case when lower(injury_status) like '%out%' then 1 end) as players_out,
        count(case when lower(injury_status) like '%questionable%' then 1 end) as players_questionable
    from injuries
    group by 1
),

-- Filter odds to get latest for each game
latest_odds as (
    select
        *,
        row_number() over (partition by home_team, away_team order by scrape_timestamp desc) as odds_rank
    from odds
),

current_odds as (
    select * from latest_odds where odds_rank = 1
)

select
    g.game_id,
    g.game_date,
    g.game_status,
    g.home_team,
    g.away_team,
    g.home_team_id,
    g.away_team_id,
    o.bookmaker,
    o.moneyline_home,
    o.moneyline_away,
    o.spread_home,
    o.spread_away,
    o.total_over,
    coalesce(h_inj.players_out, 0) as home_players_out,
    coalesce(h_inj.players_questionable, 0) as home_players_questionable,
    coalesce(a_inj.players_out, 0) as away_players_out,
    coalesce(a_inj.players_questionable, 0) as away_players_questionable
from games g
left join current_odds o on g.home_team = o.home_team and g.away_team = o.away_team
left join team_injuries h_inj on g.home_team = h_inj.team_name
left join team_injuries a_inj on g.away_team = a_inj.team_name
