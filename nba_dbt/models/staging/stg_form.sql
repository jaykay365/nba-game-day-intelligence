with source as (
    select * from nba_dashboard_db.raw_form
),

renamed as (
    select
        try_cast(team_id            as bigint)  as team_id,
        try_cast(last_5_w           as integer) as last5_w,
        try_cast(last_5_l           as integer) as last5_l,
        try_cast(last_5_pts_for     as double)  as last5_pts_for,
        try_cast(last_5_pts_against as double)  as last5_pts_against,
        try_cast(last_5_net_rtg     as double)  as last5_net_rtg,
        try_cast(date               as date)    as form_date,
        try_cast(rest_days          as integer) as rest_days
    from source
)

select *
from renamed
where team_id is not null
