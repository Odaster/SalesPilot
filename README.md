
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
WARN[0000] D:\DWH\SalesPilot\docker-compose.yml: the attribute `version` is obsolete, it will be ignored, please remove it to avoid potential confusion
[+] Building 125.1s (27/28)
 => [internal] load local bake definitions                                                                         0.0s
 => => reading from stdin 1.03kB                                                                                   0.0s
 => [salespilot-api internal] load build definition from Dockerfile                                                0.0s
 => => transferring dockerfile: 324B                                                                               0.0s
 => [salespilot-web internal] load build definition from Dockerfile                                                0.0s
 => => transferring dockerfile: 1.20kB                                                                             0.0s
 => [salespilot-web internal] load metadata for docker.io/library/node:22-bookworm-slim                            2.2s
 => [salespilot-web internal] load metadata for docker.io/library/nginx:1.27-alpine                                1.7s
 => [salespilot-api internal] load metadata for docker.io/library/python:3.11-slim                                 1.4s
 => [auth] library/node:pull token for registry-1.docker.io                                                        0.0s
 => [auth] library/nginx:pull token for registry-1.docker.io                                                       0.0s
 => [auth] library/python:pull token for registry-1.docker.io                                                      0.0s
 => [salespilot-api internal] load .dockerignore                                                                   0.0s
 => => transferring context: 75B                                                                                   0.0s
 => [salespilot-api 1/5] FROM docker.io/library/python:3.11-slim@sha256:61e01f72680f86a5279ad510818ab7b2ee9f04982  0.0s
 => => resolve docker.io/library/python:3.11-slim@sha256:61e01f72680f86a5279ad510818ab7b2ee9f049822589d4e34e33e04  0.0s
 => [salespilot-api internal] load build context                                                                   0.0s
 => => transferring context: 776B                                                                                  0.0s
 => CACHED [salespilot-api 2/5] WORKDIR /app                                                                       0.0s
 => [salespilot-api 3/5] COPY requirements.txt .                                                                   0.0s
 => [salespilot-api 4/5] RUN pip install --no-cache-dir --retries 5 -r requirements.txt                          112.8s
 => [salespilot-web internal] load .dockerignore                                                                   0.0s
 => => transferring context: 60B                                                                                   0.0s
 => [salespilot-web build 1/6] FROM docker.io/library/node:22-bookworm-slim@sha256:be979e5523c76fa4d5ca4ebd30990  50.4s
 => => resolve docker.io/library/node:22-bookworm-slim@sha256:be979e5523c76fa4d5ca4ebd3099078f220aa47ec39c48ad5b5  0.0s
 => => sha256:6ab344e3c84533fcae757b7e9524cd91782fb54b556b1c646fbed525c778fb21 445B / 445B                         0.2s
 => => sha256:f1ba352bd2d94c2e4431afde1b4b13e4769ae9d655d8008a076f5098a62a08e1 1.71MB / 1.71MB                     2.5s
 => => sha256:39c6e77e2b8aaac8c41e361d47146661fa582ed40100519f225c9ad04fe27c79 49.90MB / 49.90MB                  49.0s
 => => sha256:a91b0b7a87666b52e2c664aeb242d0c929b898fe8c4bc5ee8493095c175dd00a 3.31kB / 3.31kB                     0.4s
 => => sha256:b1dd3d113aab1041fd80cc61d9db7ffbc058f756bf46fc149a0d9aa8b85935f4 28.25MB / 28.25MB                  31.7s
 => => extracting sha256:b1dd3d113aab1041fd80cc61d9db7ffbc058f756bf46fc149a0d9aa8b85935f4                          0.7s
 => => extracting sha256:a91b0b7a87666b52e2c664aeb242d0c929b898fe8c4bc5ee8493095c175dd00a                          0.0s
 => => extracting sha256:39c6e77e2b8aaac8c41e361d47146661fa582ed40100519f225c9ad04fe27c79                          1.0s
 => => extracting sha256:f1ba352bd2d94c2e4431afde1b4b13e4769ae9d655d8008a076f5098a62a08e1                          0.1s
 => => extracting sha256:6ab344e3c84533fcae757b7e9524cd91782fb54b556b1c646fbed525c778fb21                          0.0s
 => [salespilot-web internal] load build context                                                                   0.0s
 => => transferring context: 1.72kB                                                                                0.0s
 => [salespilot-web stage-1 1/3] FROM docker.io/library/nginx:1.27-alpine@sha256:65645c7bb6a0661892a8b03b89d07432  0.0s
 => => resolve docker.io/library/nginx:1.27-alpine@sha256:65645c7bb6a0661892a8b03b89d0743208a18dd2f3f17a54ef4b76f  0.0s
 => CACHED [salespilot-web stage-1 2/3] COPY nginx.conf /etc/nginx/conf.d/default.conf                             0.0s
 => [salespilot-web build 2/6] WORKDIR /src                                                                        0.2s
 => [salespilot-web build 3/6] COPY package.json package-lock.json ./                                              0.0s
 => [salespilot-web build 4/6] RUN set -eu;     ok=0;     i=1;     while [ "$i" -le 3 ]; do       if npm ci --no  71.0s
 => [salespilot-api 5/5] COPY . .                                                                                  0.1s
 => CANCELED [salespilot-api] exporting to image                                                                   9.7s
 => => exporting layers                                                                                            9.7s
 => [salespilot-web build 5/6] COPY . .                                                                            0.0s
 => ERROR [salespilot-web build 6/6] RUN npm run build                                                             0.3s
------
 > [salespilot-web build 6/6] RUN npm run build:
0.288
0.288 > build
0.288 > tsc --noEmit && vite build
0.288
0.292 sh: 1: tsc: not found
------
Dockerfile:27

--------------------

  25 |         test "$ok" = 1

  26 |     COPY . .

  27 | >>> RUN npm run build

  28 |

  29 |     FROM nginx:1.27-alpine

--------------------

target salespilot-web: failed to solve: process "/bin/sh -c npm run build" did not complete successfully: exit code: 127



View build details: docker-desktop://dashboard/build/default/default/2szawkmtjh0bvqmj4yazla8o4


What's next:
    Debug this Compose error with Gordon → docker ai "help me fix this compose error"

