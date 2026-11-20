-- Итог реализации в BYN.
-- Строка: price_per_package * amount_in_units * course_per_unit.
-- BYN: курс 1, exchange_rates не ищем.
-- Остальные валюты: date(realisation.date) = date(exchange_rates.course_date)
-- и realisation.currency = exchange_rates.currency.
-- Нет курса на этот день — строка не входит в сумму.

select
    r.country_of_execition as "страна",
    r.code_gp as "код гп",
    r.nomenclature as "наименование препарата",
    sum(r.amount_in_units) as "количество",
    round(sum(r.price_per_package * r.amount_in_units * case
        when r.currency = 'BYN' then 1
        else e.course_per_unit
    end), 2) as "общая цена byn"
from iceberg.db.realisation as r
left join (
    select
        currency,
        date(course_date) as course_date,
        max(course_per_unit) as course_per_unit
    from iceberg.db.exchange_rates
    group by currency, date(course_date)
) as e
    on r.currency <> 'BYN'
    and date(r.date) = e.course_date
    and r.currency = e.currency
where r.currency = 'BYN'
    or e.course_per_unit is not null
group by r.country_of_execition, r.code_gp, r.nomenclature
order by r.country_of_execition, r.code_gp, r.nomenclature
