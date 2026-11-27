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

create table forecast_run (
    id bigint generated always as identity primary key,
    series text not null,
    source text not null,
    model text not null,
    mape_sum double precision,
    mape_qty double precision,
    mae_sum double precision,
    mae_qty double precision,
    rmse_sum double precision,
    rmse_qty double precision,
    r2_sum double precision,
    r2_qty double precision,
    trained_at timestamptz not null default now()
);

-- Стартовые учётные записи локальной коробки. Пароля у них нет.
insert into app_user (login, role) values
    ('planner@company.local', 'sales'),
    ('warehouse@company.local', 'sales'),
    ('analyst@company.local', 'admin'),
    ('owner@company.local', 'superadmin');
