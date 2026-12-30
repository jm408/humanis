begin;
create table public.humanis_albums (
 id uuid primary key default gen_random_uuid(),
 owner_id uuid not null references auth.users on delete cascade,
 title text not null check(length(title) between 1 and 200),
 digest text unique, expires timestamptz, versions uuid[] not null default '{}',
 unique(id, owner_id)
);
alter table public.humanis_albums enable row level security;
revoke all on public.humanis_albums from public, anon, authenticated;
grant all on public.humanis_albums to service_role;
alter table public.humanis_photos add column album_id uuid,
 add column description text not null default '' check(length(description)<=2000),
 add foreign key(album_id,owner_id) references public.humanis_albums(id,owner_id) on delete set null (album_id);
create index humanis_album_photos on public.humanis_photos(album_id);
-- Moving a photograph out permanently removes its versions from the link.
create function public.humanis_unshare() returns trigger language plpgsql set search_path=public as $$
begin
 update humanis_albums set versions=array(select v from unnest(versions) v
 where not exists(select from humanis_jobs where id=v and photo_id=old.id))
 where id=old.album_id and digest is not null;
 return new;
end $$;
create trigger humanis_move after update of album_id on public.humanis_photos
 for each row when(old.album_id is distinct from new.album_id) execute function public.humanis_unshare();

create function public.humanis_shared(token_hash text)
returns table(id uuid,result_path text) language sql stable set search_path=public as $$
 select j.id,j.result_path from humanis_albums a
 join humanis_photos p on p.album_id=a.id and p.owner_id=a.owner_id
 join humanis_jobs j on j.photo_id=p.id and j.owner_id=a.owner_id
 where a.digest=token_hash and a.expires>now() and p.deleting_at is null
 and j.id=any(a.versions) and j.status='succeeded' and j.result_path is not null
 order by p.created_at,j.id
$$;
revoke all on function public.humanis_shared(text) from public,anon,authenticated;
grant execute on function public.humanis_shared(text) to service_role;

create table public.humanis_usage(
 owner_id uuid references auth.users on delete cascade,
 day date default (now() at time zone 'UTC')::date,
 calls integer not null default 0,
 primary key(owner_id,day)
);
alter table public.humanis_usage enable row level security;
revoke all on public.humanis_usage from public,anon,authenticated;
grant all on public.humanis_usage to service_role;
create function public.humanis_reserve(account uuid) returns boolean language plpgsql set search_path=public as $$
begin
 insert into humanis_usage(owner_id,calls) values(account,1)
 on conflict(owner_id,day) do update set calls=humanis_usage.calls+1 where humanis_usage.calls<50;
 return found;
end $$;
revoke all on function public.humanis_reserve(uuid) from public,anon,authenticated;
grant execute on function public.humanis_reserve(uuid) to service_role;
create function public.humanis_admit() returns trigger language plpgsql set search_path=public as $$
begin
 if not humanis_reserve(new.owner_id) then raise exception 'DAILY_LIMIT'; end if;
 return new;
end $$;
create trigger humanis_admission before insert on public.humanis_jobs for each row execute function public.humanis_admit();

create table public.humanis_erasing(owner_id uuid primary key references auth.users on delete cascade);
alter table public.humanis_erasing enable row level security;
revoke all on public.humanis_erasing from public,anon,authenticated;
grant all on public.humanis_erasing to service_role;
create function public.humanis_erase_start(account uuid) returns boolean language plpgsql set search_path=public as $$
begin
 perform pg_advisory_xact_lock(hashtextextended(account::text,0));
 if exists(select from humanis_jobs where owner_id=account and status in ('queued','processing')) then return false; end if;
 insert into humanis_erasing values(account) on conflict do nothing;
 update humanis_photos set deleting_at=now() where owner_id=account;
 delete from humanis_albums where owner_id=account;
 return true;
end $$;
revoke all on function public.humanis_erase_start(uuid) from public,anon,authenticated;
grant execute on function public.humanis_erase_start(uuid) to service_role;
create function public.humanis_check_erasure() returns trigger language plpgsql set search_path=public as $$
begin
 perform pg_advisory_xact_lock(hashtextextended(new.owner_id::text,0));
 if exists(select from humanis_erasing where owner_id=new.owner_id) then raise exception 'ERASING'; end if;
 return new;
end $$;
create trigger humanis_check_erasure before insert on public.humanis_photos for each row execute function public.humanis_check_erasure();
commit;
