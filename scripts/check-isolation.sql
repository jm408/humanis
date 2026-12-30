-- Only for the dedicated staging project after both test accounts exist.
-- A successful check rolls back its insert. Any other exception aborts the statement.
do $probe$
declare
  accounts uuid[];
  sample uuid := gen_random_uuid();
begin
  select array_agg(id order by id) into accounts from (select id from auth.users limit 2) a;
  if coalesce(cardinality(accounts),0) <> 2 then
    raise exception 'TWO_TEST_ACCOUNTS_REQUIRED';
  end if;
  begin
    insert into public.humanis_photos(id,owner_id,title,original_path,mime_type)
      values(sample,accounts[1],'Isolation probe',accounts[1]::text||'/'||sample::text||'/probe.png','image/png');
    set local role authenticated;
    perform set_config('request.jwt.claim.sub',accounts[1]::text,true);
    if not exists(select from public.humanis_photos where id=sample) then
      raise exception 'OWNER_READ_FAILED';
    end if;
    perform set_config('request.jwt.claim.sub',accounts[2]::text,true);
    if exists(select from public.humanis_photos where id=sample) then
      raise exception 'CROSS_ACCOUNT_READ';
    end if;
    if has_table_privilege('authenticated','public.humanis_photos','UPDATE')
       or has_table_privilege('authenticated','public.humanis_albums','SELECT')
       or has_function_privilege('authenticated','public.humanis_shared(text)','EXECUTE') then
      raise exception 'EXCESSIVE_PRIVILEGES';
    end if;
    raise exception using errcode='HZ901',message='ROLLBACK_PROBE';
  exception when sqlstate 'HZ901' then null;
  end;
  if exists(select from public.humanis_photos where id=sample) then
    raise exception 'PROBE_NOT_REMOVED';
  end if;
end $probe$;
