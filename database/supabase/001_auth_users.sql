-- Supabase PostgreSQL migration. Run once in the Supabase SQL Editor.
-- Only a salted password hash is stored here; the demo plaintext is distributed separately.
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
values ('demo@quantx.local', 'pbkdf2_sha256$600000$6d82a21718a89de8e8e8905325671bb6$d93684ff6c599f8c503a94bd4733b769019aaea9844a1409a43bf895b0c3b1d7', true)
on conflict (email) do nothing;
