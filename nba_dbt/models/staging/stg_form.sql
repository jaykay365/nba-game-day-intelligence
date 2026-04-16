with source as (
    select * from nba_dashboard_db.raw_form
),

renamed as (
    select
        cast(team_id as bigint) as team_id,
        cast(last_5_w as integer) as last5_w,
        cast(last_5_l as integer) as last5_l,
        try_cast(last_5_pts_for as double) as last5_pts_for,
        try_cast(last_5_pts_against as double) as last5_pts_against,
        try_cast(last_5_net_rtg as double) as last5_net_rtg,
        cast(date as date) as form_date
    from source
)

select * from renamed