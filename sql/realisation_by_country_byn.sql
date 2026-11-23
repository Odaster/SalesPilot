-- Итог реализации в BYN.
-- Строка: price_per_package * amount_in_units * course_per_unit.
-- BYN: курс 1, exchange_rates не ищем.
-- Остальные валюты: date(realisation.date) = date(exchange_rates.course_date)
-- и realisation.currency = exchange_rates.currency.
-- Нет курса на этот день — строка не входит в сумму.
-- Цена, количество и курс считаются как decimal: NaN из double не отравляет сумму,
-- а итог печатается обычным числом, без научной записи 1.23E7.

with rates as (
    select
        currency,
        date(course_date) as course_date,
        max(try_cast(course_per_unit as decimal(18, 8))) as course_per_unit
    from iceberg.db.exchange_rates
    group by currency, date(course_date)
),
lines as (
    select
        r.country_of_execition,
        r.code_gp,
        r.nomenclature,
        try_cast(r.amount_in_units as decimal(18, 3)) as amount_in_units,
        try_cast(r.price_per_package as decimal(18, 4)) as price_per_package,
        case
            when r.currency = 'BYN' then cast(1 as decimal(18, 8))
            else e.course_per_unit
        end as course_per_unit
    from iceberg.db.realisation as r
    left join rates as e
        on r.currency <> 'BYN'
        and date(r.date) = e.course_date
        and r.currency = e.currency
)
select
    country_of_execition as "страна",
    code_gp as "код гп",
    nomenclature as "наименование препарата",
    sum(amount_in_units) as "количество",
    round(sum(price_per_package * amount_in_units * course_per_unit), 2) as "общая цена byn"
from lines
where amount_in_units is not null
    and price_per_package is not null
    and course_per_unit is not null
group by country_of_execition, code_gp, nomenclature
order by country_of_execition, code_gp, nomenclature
