-- Итог реализации в BYN, одна строка на номенклатуру.
-- Итоговое количество и итоговая сумма одинаковы в каждой строке: это общий итог за все даты.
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
),
by_product as (
    select
        nomenclature,
        sum(amount_in_units) as amount_in_units,
        sum(price_per_package * amount_in_units * course_per_unit) as total_byn
    from lines
    where amount_in_units is not null
        and price_per_package is not null
        and course_per_unit is not null
    group by nomenclature
)
select
    nomenclature as "наименование препарата",
    amount_in_units as "количество",
    round(total_byn, 2) as "общая цена byn",
    sum(amount_in_units) over () as "итоговое количество",
    round(sum(total_byn) over (), 2) as "итоговая сумма"
from by_product
order by nomenclature
