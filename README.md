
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

PS D:\DWH\SalesPilot> docker compose up -d --build salespilot-db salespilot-api salespilot-web
[+] Building 17.7s (23/23) FINISHED
 => [internal] load local bake definitions                                                                         0.0s
 => => reading from stdin 1.03kB                                                                                   0.0s
 => [salespilot-api internal] load build definition from Dockerfile                                                0.0s
 => => transferring dockerfile: 324B                                                                               0.0s
 => [salespilot-web internal] load build definition from Dockerfile                                                0.0s
 => => transferring dockerfile: 381B                                                                               0.0s
 => [salespilot-api internal] load metadata for docker.io/library/python:3.11-slim                                 1.1s
 => [salespilot-web internal] load metadata for docker.io/library/nginx:1.27-alpine                                1.1s
 => [auth] library/nginx:pull token for registry-1.docker.io                                                       0.0s
 => [auth] library/python:pull token for registry-1.docker.io                                                      0.0s
 => [salespilot-web internal] load .dockerignore                                                                   0.0s
 => => transferring context: 54B                                                                                   0.0s
 => [salespilot-api internal] load .dockerignore                                                                   0.0s
 => => transferring context: 75B                                                                                   0.0s
 => [salespilot-web 1/3] FROM docker.io/library/nginx:1.27-alpine@sha256:65645c7bb6a0661892a8b03b89d0743208a18dd2  0.1s
 => => resolve docker.io/library/nginx:1.27-alpine@sha256:65645c7bb6a0661892a8b03b89d0743208a18dd2f3f17a54ef4b76f  0.1s
 => [salespilot-web internal] load build context                                                                   0.1s
 => => transferring context: 1.21MB                                                                                0.1s
 => [salespilot-api 1/5] FROM docker.io/library/python:3.11-slim@sha256:61e01f72680f86a5279ad510818ab7b2ee9f04982  0.1s
 => => resolve docker.io/library/python:3.11-slim@sha256:61e01f72680f86a5279ad510818ab7b2ee9f049822589d4e34e33e04  0.1s
 => [salespilot-api internal] load build context                                                                   0.0s
 => => transferring context: 316B                                                                                  0.0s
 => CACHED [salespilot-api 2/5] WORKDIR /app                                                                       0.0s
 => CACHED [salespilot-api 3/5] COPY requirements.txt .                                                            0.0s
 => CACHED [salespilot-api 4/5] RUN pip install --no-cache-dir --retries 5 -r requirements.txt                     0.0s
 => CACHED [salespilot-api 5/5] COPY . .                                                                           0.0s
 => [salespilot-api] exporting to image                                                                           15.5s
 => => exporting layers                                                                                           11.4s
 => => exporting manifest sha256:e9b826c15fee577fdc30c1e87fdac852346948a311f9ce6eb31d0c32074e47ec                  0.0s
 => => exporting config sha256:ce9198522a1e68c55b9e01538381e289b41813d57791c6c25f70b9d1a3734c74                    0.0s
 => => exporting attestation manifest sha256:a959e4b1f4ed12afb5873e36e34f11d7bdc980157f932ece0e44502d6b4560f4      0.0s
 => => exporting manifest list sha256:104f4f5c26ad22cc7a05a7592ab5113a8eb4872fffbf3ce8a892ce4d3f21465b             0.0s
 => => naming to docker.io/library/salespilot-salespilot-api:latest                                                0.0s
 => => unpacking to docker.io/library/salespilot-salespilot-api:latest                                             3.9s
 => CACHED [salespilot-web 2/3] COPY nginx.conf /etc/nginx/conf.d/default.conf                                     0.0s
 => [salespilot-web 3/3] COPY dist /usr/share/nginx/html                                                           0.1s
 => [salespilot-web] exporting to image                                                                            1.1s
 => => exporting layers                                                                                            0.2s
 => => exporting manifest sha256:4ec1d7ed0c13e2ed410e975cef0eb4b9febbd9dc558d192016d1e477a810316c                  0.0s
 => => exporting config sha256:3b184ef02437657a02db258f5169364db15d0bc5f3aad0d5758fa712dc2a8e3c                    0.0s
 => => exporting attestation manifest sha256:28ad0817c49b53abe10ea15175edabe506de68236156e3d0de503cfe0fee6d42      0.0s
 => => exporting manifest list sha256:153b59c5826fc812815694f9d1d9a5e13dab8b2f2cbac79e6e748d00154bd409             0.0s
 => => naming to docker.io/library/salespilot-salespilot-web:latest                                                0.0s
 => => unpacking to docker.io/library/salespilot-salespilot-web:latest                                             0.7s
 => [salespilot-web] resolving provenance for metadata file                                                        0.0s
 => [salespilot-api] resolving provenance for metadata file                                                        0.0s
[+] up 7/7
 ✔ Image salespilot-salespilot-api       Built                                                                     17.9s
 ✔ Image salespilot-salespilot-web       Built                                                                     17.9s
 ✔ Network salespilot_lakehouse          Created                                                                    0.0s
 ✔ Volume salespilot_salespilot_postgres Created                                                                    0.0s
 ✔ Container salespilot-postgres         Healthy                                                                    6.1s
 ✔ Container salespilot-api              Started                                                                    6.2s
 ✔ Container salespilot-web              Started                                                                    6.5s
PS D:\DWH\SalesPilot>
<img width="1919" height="807" alt="image" src="https://github.com/user-attachments/assets/77218cbe-d970-4aa2-9edd-9470ef069030" />

