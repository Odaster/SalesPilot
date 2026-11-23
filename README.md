# SalesPilot
select r.client, r.date, r.code_gp, r.currency, r.amount_in_units, r.price_per_package,e.currency,e.course_date, e.course_numerator from iceberg.db.realisation as r left join iceberg.db.exchange_rates as e on date(r.date) = date(e.course_date) and r.currency = e.currency limit 20;
<img width="625" height="462" alt="image" src="https://github.com/user-attachments/assets/8a52295d-0b0e-46b4-be1d-6c7d2e937ab0" />
<img width="680" height="527" alt="image" src="https://github.com/user-attachments/assets/64d913e2-528a-49a1-ba6f-ebc6a7fcd155" />

