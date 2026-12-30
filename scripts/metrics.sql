-- Run as operator on an isolated experiment instance. No identifiers in output.
with cohort as (
 select id from auth.users where last_sign_in_at is not null
), outcomes as (
 select owner_id, count(*) filter(where status='succeeded') as restored,
 count(*) filter(where status='failed') as failures,
 count(distinct photo_id) filter(where status='succeeded') as photos
 from public.humanis_jobs group by owner_id
)
select count(*) as signed_in,
 count(*) filter(where restored>0) as activated,
 round(100.0*count(*) filter(where restored>0)/nullif(count(*),0),2) as activation_pct,
 count(*) filter(where photos>1) as repeat_users,
 coalesce(sum(failures),0) as failed_jobs,
 (select count(*) from public.humanis_albums) as albums,
 (select count(*) from public.humanis_albums where expires>now()) as live_links
from cohort left join outcomes on owner_id=id;
