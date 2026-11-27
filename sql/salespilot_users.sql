-- Активные доменные пользователи SalesPilot и их роль.
-- Пароль здесь не хранится: его проверяет домен компании.
-- Контейнер: salespilot-postgres, база: salespilot.

create table app_user (
    id bigint generated always as identity primary key,
    login text not null,
    role text not null,
    active boolean not null default true,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint app_user_login_unique unique (login),
    constraint app_user_login_domain check (login = lower(login) and login like '%_@%._%'),
    constraint app_user_role_known check (role in ('sales', 'admin', 'superadmin'))
);

create index app_user_active_idx on app_user (active);

comment on table app_user is
    'Доменная учётная запись и роль в SalesPilot. Пароль хранит домен.';
comment on column app_user.login is
    'Учётная запись вида user@company.local';
comment on column app_user.role is
    'sales — отдел продаж, admin — администратор, superadmin — суперадмин';
comment on column app_user.active is
    'false — вход в SalesPilot закрыт, запись домена сохраняется';
