# SalesPilot
select r.client, r.date, r.code_gp, r.currency, r.amount_in_units, r.price_per_package,e.currency,e.course_date, e.course_numerator from iceberg.db.realisation as r left join iceberg.db.exchange_rates as e on date(r.date) = date(e.course_date) and r.currency = e.currency limit 20;
<img width="625" height="462" alt="image" src="https://github.com/user-attachments/assets/8a52295d-0b0e-46b4-be1d-6c7d2e937ab0" />
<img width="680" height="527" alt="image" src="https://github.com/user-attachments/assets/64d913e2-528a-49a1-ba6f-ebc6a7fcd155" />

Query 20261123_125935_00010_p48ch failed: line 24:1: mismatched input 'by_product'. Expecting: '(', 'SELECT', 'TABLE', 'VALUES'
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
)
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

<img width="1293" height="85" alt="image" src="https://github.com/user-attachments/assets/13a66212-68d8-4719-aa10-e733b2be022a" />
<img width="1109" height="504" alt="image" src="https://github.com/user-attachments/assets/2df6fbb8-aa10-4c9a-b903-204a80c79d3d" />

<img width="591" height="40" alt="image" src="https://github.com/user-attachments/assets/4950848b-049b-4bfa-9fd2-a4ca83afcf94" />
Trino localhost:8085, каталог iceberg.db, пользователь salespilot
realisation: 84349 строк, 8 колонок -> forecast\out\realisation.csv
  client, date, code_gp, nomenclature, country_of_execition, currency, amount_in_units, price_per_package
  пример: nomenclature=Пароксетин
requests: 76375 строк, 8 колонок -> forecast\out\requests.csv
  counteragent, date, code_gp, nomenclature, country_of_execution, currency, declared_or_requested, calculated_package_price
  пример: nomenclature=Гамифрон
production: 23098 строк, 7 колонок -> forecast\out\production.csv
  date, code_gp, nomenclature, country_of_execution, currency, price, amount
  пример: nomenclature=Ибупрофен
Traceback (most recent call last):
  File "D:\DWH\Sales_pilot\forecast\extract_dwh.py", line 189, in <module>
    main()
  File "D:\DWH\Sales_pilot\forecast\extract_dwh.py", line 180, in main
    _save(frame, target)
  File "D:\DWH\Sales_pilot\forecast\extract_dwh.py", line 143, in _save
    frame.to_csv(path, index=False, encoding="utf-8-sig")
  File "C:\Users\Egorov-V\AppData\Local\Programs\Python\Python311\Lib\site-packages\pandas\core\generic.py", line 4026, in to_csv
    return DataFrameRenderer(formatter).to_csv(
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "C:\Users\Egorov-V\AppData\Local\Programs\Python\Python311\Lib\site-packages\pandas\io\formats\format.py", line 1027, in to_csv
    csv_formatter.save()
  File "C:\Users\Egorov-V\AppData\Local\Programs\Python\Python311\Lib\site-packages\pandas\io\formats\csvs.py", line 251, in save
    with get_handle(
         ^^^^^^^^^^^
  File "C:\Users\Egorov-V\AppData\Local\Programs\Python\Python311\Lib\site-packages\pandas\io\common.py", line 945, in get_handle
    handle = open(
             ^^^^^
PermissionError: [Errno 13] Permission denied: 'forecast\\out\\exchange_rates.csv'

