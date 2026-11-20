# SalesPilot
select r.client, r.date, r.code_gp, r.currency, r.amount_in_units, r.price_per_package,e.currency,e.course_date, e.course_numerator from iceberg.db.realisation as r left join iceberg.db.exchange_rates a
s e on date(r.date) = date(e.course_date) and r.currency = e.currency limit 20;
