-- Development migration candidate only. Do not execute against production.
begin;
create table public.travel_geo_countries (
  code text primary key check (code ~ '^[A-Z]{2}$'),
  iso3 text not null unique check (iso3 ~ '^[A-Z]{3}$'),
  name text not null check (length(btrim(name)) > 0)
);
create table public.travel_geo_regions (
  id text primary key,
  country_code text not null references public.travel_geo_countries(code),
  geonameid bigint not null unique,
  admin1 text not null unique,
  name text not null,
  unique(country_code,id)
);
create table public.travel_geo_cities (
  id text primary key,
  country_code text not null references public.travel_geo_countries(code),
  region_id text,
  geonameid bigint not null unique,
  name text not null,
  latitude double precision not null check (latitude between -90 and 90),
  longitude double precision not null check (longitude between -180 and 180),
  foreign key(country_code,region_id) references public.travel_geo_regions(country_code,id),
  unique(country_code,id)
);
create table public.travel_geo_boundary_sources (
  country_code text primary key references public.travel_geo_countries(code),
  boundary_id text not null,
  source_url text not null,
  source_name text not null,
  license text not null,
  license_url text,
  geometry_sha256 text not null check (geometry_sha256 ~ '^[0-9a-f]{64}$'),
  checked_at timestamptz not null default now()
);
create table public.travel_geo_custom_cities (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  country_code text not null references public.travel_geo_countries(code),
  region_id text,
  name text not null check(length(btrim(name)) between 1 and 150),
  latitude double precision check(latitude between -90 and 90),
  longitude double precision check(longitude between -180 and 180),
  revision bigint not null default 1,
  updated_at timestamptz not null default now(),
  foreign key(country_code,region_id) references public.travel_geo_regions(country_code,id),
  check((latitude is null) = (longitude is null)),
  unique(user_id,country_code,id)
);
create table public.travel_geo_visits (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  country_code text not null references public.travel_geo_countries(code),
  region_id text,
  city_id text,
  custom_city_id uuid,
  status text not null check(status in ('planned','visited')),
  visit_date date,
  notes text not null default '',
  revision bigint not null default 1,
  updated_at timestamptz not null default now(),
  foreign key(country_code,region_id) references public.travel_geo_regions(country_code,id),
  foreign key(country_code,city_id) references public.travel_geo_cities(country_code,id),
  foreign key(user_id,country_code,custom_city_id) references public.travel_geo_custom_cities(user_id,country_code,id),
  check(num_nonnulls(region_id,city_id,custom_city_id) <= 1)
);
create index travel_geo_regions_country on public.travel_geo_regions(country_code);
create index travel_geo_cities_region on public.travel_geo_cities(country_code,region_id);
create index travel_geo_custom_owner on public.travel_geo_custom_cities(user_id);
create index travel_geo_visits_owner on public.travel_geo_visits(user_id);
-- Read-only public reference data, private user data.
do $$
declare t text;
begin
  foreach t in array array['travel_geo_countries','travel_geo_regions','travel_geo_cities','travel_geo_boundary_sources'] loop
    execute format('alter table public.%I enable row level security',t);
    execute format('revoke all on public.%I from public, anon, authenticated',t);
    execute format('grant select on public.%I to authenticated',t);
    execute format('create policy atlas_read on public.%I for select to authenticated using (true)',t);
  end loop;
  foreach t in array array['travel_geo_custom_cities','travel_geo_visits'] loop
    execute format('alter table public.%I enable row level security',t);
    execute format('revoke all on public.%I from public, anon, authenticated',t);
    execute format('grant select,insert,update,delete on public.%I to authenticated',t);
    execute format('create policy atlas_owner on public.%I for all to authenticated using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()))',t);
  end loop;
end $$;
-- Compare-and-swap updates must filter on revision. The trigger increments it server-side.
create function public.travel_geo_bump_revision() returns trigger
language plpgsql security invoker set search_path = '' as $$
begin
  new.revision := old.revision + 1;
  new.updated_at := now();
  return new;
end $$;
revoke all on function public.travel_geo_bump_revision() from public, anon, authenticated;
create trigger travel_geo_custom_revision before update on public.travel_geo_custom_cities
for each row execute function public.travel_geo_bump_revision();
create trigger travel_geo_visit_revision before update on public.travel_geo_visits
for each row execute function public.travel_geo_bump_revision();
commit;
