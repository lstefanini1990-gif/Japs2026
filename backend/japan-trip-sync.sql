-- Japan 2026 shared trip backend. Run as project database owner.
-- No personal data, users or credentials included. Provision exactly two members separately.
begin;
create table if not exists public.japan_trip_members (
 trip_id uuid not null, user_id uuid not null references auth.users(id) on delete cascade,
 primary key(trip_id,user_id)
);
create table if not exists public.japan_trip_state (
 trip_id uuid primary key, revision bigint not null check(revision>0),
 payload jsonb not null, updated_at timestamptz not null default now(), updated_by uuid
);
create table if not exists public.japan_trip_versions (
 trip_id uuid not null, revision bigint not null, payload jsonb not null,
 updated_at timestamptz not null, updated_by uuid, primary key(trip_id,revision)
);
alter table public.japan_trip_members enable row level security;
alter table public.japan_trip_state enable row level security;
alter table public.japan_trip_versions enable row level security;
revoke all on public.japan_trip_members,public.japan_trip_state,public.japan_trip_versions from public,anon,authenticated;
grant select on public.japan_trip_members,public.japan_trip_state,public.japan_trip_versions to authenticated;
drop policy if exists own_membership on public.japan_trip_members;
create policy own_membership on public.japan_trip_members for select to authenticated using(user_id=(select auth.uid()));
drop policy if exists trip_read on public.japan_trip_state;
create policy trip_read on public.japan_trip_state for select to authenticated using(exists(select 1 from public.japan_trip_members m where m.trip_id=japan_trip_state.trip_id and m.user_id=(select auth.uid())));
drop policy if exists trip_version_read on public.japan_trip_versions;
create policy trip_version_read on public.japan_trip_versions for select to authenticated using(exists(select 1 from public.japan_trip_members m where m.trip_id=japan_trip_versions.trip_id and m.user_id=(select auth.uid())));
create schema if not exists japan_sync_private;
revoke all on schema japan_sync_private from public,anon,authenticated;
grant usage on schema japan_sync_private to authenticated;
create or replace function japan_sync_private.japan_trip_commit(p_trip uuid,p_expected bigint,p_payload jsonb)
returns bigint language plpgsql security definer set search_path='' as $$
declare v_user uuid:=auth.uid(); v_revision bigint; v_new bigint;
begin
 if v_user is null or not exists(select 1 from public.japan_trip_members m where m.trip_id=p_trip and m.user_id=v_user) then
   raise exception 'Trip access denied' using errcode='42501';
 end if;
 if p_expected is null or p_expected<0 or p_payload is null or jsonb_typeof(p_payload)<>'object'
   or octet_length(p_payload::text)>8388608 then
   raise exception 'Invalid snapshot or snapshot exceeds 8 MiB' using errcode='22023';
 end if;
 if not (p_payload ?& array['days','bookings','shopping','expenses','sections','extras','snapshotRevision'])
   or jsonb_typeof(p_payload->'days') is distinct from 'array'
   or jsonb_typeof(p_payload->'bookings') is distinct from 'array'
   or jsonb_typeof(p_payload->'shopping') is distinct from 'array'
   or jsonb_typeof(p_payload->'expenses') is distinct from 'array'
   or jsonb_typeof(p_payload->'sections') is distinct from 'array'
   or jsonb_typeof(p_payload->'extras') is distinct from 'array'
   or jsonb_typeof(p_payload->'snapshotRevision') is distinct from 'number' then
   raise exception 'Invalid trip structure' using errcode='22023';
 end if;
 if jsonb_array_length(p_payload->'days')=0 then
   raise exception 'Empty trip' using errcode='22023';
 end if;
 select revision into v_revision from public.japan_trip_state where trip_id=p_trip for update;
 if not found then
   if p_expected<>0 then raise exception 'Revision conflict' using errcode='40001'; end if;
   insert into public.japan_trip_state(trip_id,revision,payload,updated_by)
   values(p_trip,1,p_payload,v_user) on conflict(trip_id) do nothing returning revision into v_new;
   if v_new is null then raise exception 'Revision conflict' using errcode='40001'; end if;
 else
   if v_revision<>p_expected then raise exception 'Revision conflict' using errcode='40001'; end if;
   v_new:=v_revision+1;
   update public.japan_trip_state set revision=v_new,payload=p_payload,updated_at=now(),updated_by=v_user where trip_id=p_trip;
 end if;
 insert into public.japan_trip_versions(trip_id,revision,payload,updated_at,updated_by) values(p_trip,v_new,p_payload,now(),v_user);
 delete from public.japan_trip_versions where trip_id=p_trip and revision<=v_new-20;
 return v_new;
end;
$$;
revoke all on function japan_sync_private.japan_trip_commit(uuid,bigint,jsonb) from public,anon,authenticated;
grant execute on function japan_sync_private.japan_trip_commit(uuid,bigint,jsonb) to authenticated;
create or replace function public.japan_trip_commit(p_trip uuid,p_expected bigint,p_payload jsonb) returns bigint language sql security invoker set search_path='' as $ select japan_sync_private.japan_trip_commit(p_trip,p_expected,p_payload) $;
revoke all on function public.japan_trip_commit(uuid,bigint,jsonb) from public,anon,authenticated;
grant execute on function public.japan_trip_commit(uuid,bigint,jsonb) to authenticated;
commit;
-- Create two confirmed email/password users through Supabase Auth first.
-- As administrator insert two rows with the same newly generated trip UUID and their actual auth.users IDs.
-- Do not expose service-role keys, passwords, user IDs or real trip payloads in the public repository.
