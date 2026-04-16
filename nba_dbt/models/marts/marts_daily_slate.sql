with games as (
    select * from {{ ref('stg_games') }}
),

odds as (
    select * from {{ ref('stg_odds') }}
),

injuries as (
    select * from {{ ref('stg_injuries') }}
),

form as (
    select * from {{ ref('stg_form') }}
),

-- Aggregate injuries per team: count by status category
team_injuries as (
    select
        team_abbr,
        scrape_date,
        count(case when lower(injury_status) like '%out%' then 1 end) as players_out,
        count(case when lower(injury_status) like '%questionable%' or lower(injury_status) like '%doubtful%' then 1 end) as players_questionable,
        count(case when lower(injury_status) like '%day-to-day%' or lower(injury_status) like '%probable%' then 1 end) as players_dtd
    from injuries
    group by 1, 2
),

-- Deduplicate odds: keep latest scrape per matchup
latest_odds as (
    select
        *,
        row_number() over (
            partition by home_team_abbr, away_team_abbr
            order by scrape_timestamp desc
        ) as odds_rank
    from odds
),

current_odds as (
    select * from latest_odds where odds_rank = 1
)

select
    g.game_id,
    g.game_date,
    g.game_status,
    g.home_team_abbr,
    g.away_team_abbr,
    g.home_team_id,
    g.away_team_id,

    -- Odds
    o.bookmaker,
    o.commence_time,
    o.moneyline_home,
    o.moneyline_away,
    o.spread_home,
    o.spread_away,
    o.total_over,

    -- Home team form
    hf.last5_w as home_last5_w,
    hf.last5_l as home_last5_l,
    hf.last5_pts_for as home_last5_pts_for,
    hf.last5_pts_against as home_last5_pts_against,
    hf.last5_net_rtg as home_last5_net_rtg,

    -- Away team form
    af.last5_w as away_last5_w,
    af.last5_l as away_last5_l,
    af.last5_pts_for as away_last5_pts_for,
    af.last5_pts_against as away_last5_pts_against,
    af.last5_net_rtg as away_last5_net_rtg,

    -- Injuries
    coalesce(h_inj.players_out, 0) as home_players_out,
    coalesce(h_inj.players_questionable, 0) as home_players_questionable,
    coalesce(h_inj.players_dtd, 0) as home_players_dtd,
    coalesce(a_inj.players_out, 0) as away_players_out,
    coalesce(a_inj.players_questionable, 0) as away_players_questionable,
    coalesce(a_inj.players_dtd, 0) as away_players_dtd

from games g
left join current_odds o
    on g.home_team_abbr = o.home_team_abbr
    and g.away_team_abbr = o.away_team_abbr
left join form hf
    on g.home_team_id = hf.team_id
left join form af
    on g.away_team_id = af.team_id
left join team_injuries h_inj
    on g.home_team_abbr = h_inj.team_abbr
left join team_injuries a_inj
    on g.away_team_abbr = a_inj.team_abbr