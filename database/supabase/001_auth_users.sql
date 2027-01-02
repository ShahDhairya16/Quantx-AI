-- Supabase PostgreSQL migration. Run once in the Supabase SQL Editor.
-- Demo-only seed: the requested password is stored as an unsalted MD5 hash.
create table if not exists public.auth_users (
    email text primary key check (email = lower(email)),
    password_hash text not null,
    is_active boolean not null default true,
    created_at timestamptz not null default now()
);

alter table public.auth_users enable row level security;
revoke all on table public.auth_users from anon, authenticated;
grant select on table public.auth_users to service_role;

insert into public.auth_users (email, password_hash, is_active)
values ('demo@quantx.local', '12bce374e7be15142e8172f668da00d8', true)
on conflict (email) do update set password_hash = excluded.password_hash, is_active = true;
