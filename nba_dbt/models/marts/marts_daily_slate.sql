-- One row per game with the latest odds, form, and injury snapshot
-- per team. Historical scrapes stay in the staging layer; the mart is
-- the "today's view" that the dashboard reads.

with games as (
    select * from {{ ref('stg_games') }}
),

-- odds: most recent scrape per matchup
latest_odds as (
    select *,
           row_number() over (
               partition by home_team_abbr, away_team_abbr
               order by scrape_timestamp desc
           ) as rn
    from {{ ref('stg_odds') }}
),
current_odds as (
    select * from latest_odds where rn = 1
),

-- form: most recent record per team_id
latest_form as (
    select *,
           row_number() over (
               partition by team_id
               order by form_date desc
           ) as rn
    from {{ ref('stg_form') }}
),
current_form as (
    select * from latest_form where rn = 1
),

-- injuries: most recent scrape per team, then aggregate counts
latest_injury_date as (
    select team_abbr, max(scrape_date) as latest_scrape
    from {{ ref('stg_injuries') }}
    group by team_abbr
),
current_injuries as (
    select i.*
    from {{ ref('stg_injuries') }} i
    join latest_injury_date l
        on i.team_abbr = l.team_abbr
       and i.scrape_date = l.latest_scrape
),
team_injury_counts as (
    select
        team_abbr,
        count(case when lower(injury_status) like '%out%' then 1 end)
            as players_out,
        count(case when lower(injury_status) like '%questionable%'
                or  lower(injury_status) like '%doubtful%' then 1 end)
            as players_questionable,
        count(case when lower(injury_status) like '%day-to-day%'
                or  lower(injury_status) like '%probable%' then 1 end)
            as players_dtd
    from current_injuries
    group by team_abbr
)

-- one row per game
select
    g.game_id,
    g.game_date,
    g.game_status,
    g.home_team_abbr,
    g.away_team_abbr,
    g.home_team_id,
    g.away_team_id,
    g.season_type,
    g.game_note,
    g.series_summary,
    g.home_score,
    g.away_score,

    -- odds (latest)
    o.bookmaker,
    o.commence_time,
    o.moneyline_home,
    o.moneyline_away,
    o.spread_home,
    o.spread_away,
    o.total_over,

    -- home form (latest)
    hf.last5_w           as home_last5_w,
    hf.last5_l           as home_last5_l,
    hf.last5_pts_for     as home_last5_pts_for,
    hf.last5_pts_against as home_last5_pts_against,
    hf.last5_net_rtg     as home_last5_net_rtg,
    hf.rest_days         as home_rest_days,

    -- away form (latest)
    af.last5_w           as away_last5_w,
    af.last5_l           as away_last5_l,
    af.last5_pts_for     as away_last5_pts_for,
    af.last5_pts_against as away_last5_pts_against,
    af.last5_net_rtg     as away_last5_net_rtg,
    af.rest_days         as away_rest_days,

    -- injury counts (latest snapshot per team)
    coalesce(h_inj.players_out,          0) as home_players_out,
    coalesce(h_inj.players_questionable, 0) as home_players_questionable,
    coalesce(h_inj.players_dtd,          0) as home_players_dtd,
    coalesce(a_inj.players_out,          0) as away_players_out,
    coalesce(a_inj.players_questionable, 0) as away_players_questionable,
    coalesce(a_inj.players_dtd,          0) as away_players_dtd

from games g
left join current_odds         o     on g.home_team_abbr = o.home_team_abbr
                                    and g.away_team_abbr = o.away_team_abbr
left join current_form         hf    on g.home_team_id   = hf.team_id
left join current_form         af    on g.away_team_id   = af.team_id
left join team_injury_counts   h_inj on g.home_team_abbr = h_inj.team_abbr
left join team_injury_counts   a_inj on g.away_team_abbr = a_inj.team_abbr
