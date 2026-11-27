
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
[+] Building 131.9s (23/27)
 => [internal] load local bake definitions                                                                         0.0s
 => => reading from stdin 1.03kB                                                                                   0.0s
 => [salespilot-api internal] load build definition from Dockerfile                                                0.1s
 => => transferring dockerfile: 244B                                                                               0.0s
 => [salespilot-web internal] load build definition from Dockerfile                                                0.1s
 => => transferring dockerfile: 289B                                                                               0.0s
 => [salespilot-api internal] load metadata for docker.io/library/python:3.11-slim                                 3.1s
 => [salespilot-web internal] load metadata for docker.io/library/nginx:1.27-alpine                                3.1s
 => [salespilot-web internal] load metadata for docker.io/library/node:22-alpine                                   3.1s
 => [auth] library/python:pull token for registry-1.docker.io                                                      0.0s
 => [auth] library/nginx:pull token for registry-1.docker.io                                                       0.0s
 => [auth] library/node:pull token for registry-1.docker.io                                                        0.0s
 => [salespilot-api internal] load .dockerignore                                                                   0.1s
 => => transferring context: 75B                                                                                   0.0s
 => [salespilot-web internal] load .dockerignore                                                                   0.1s
 => => transferring context: 60B                                                                                   0.0s
 => [salespilot-api 1/5] FROM docker.io/library/python:3.11-slim@sha256:61e01f72680f86a5279ad510818ab7b2ee9f0498  31.9s
 => => resolve docker.io/library/python:3.11-slim@sha256:61e01f72680f86a5279ad510818ab7b2ee9f049822589d4e34e33e04  0.1s
 => => sha256:7cb68d39cd284bb0f746ee037b6c487e5cb431f600487f124bca7f6b433851ea 248B / 248B                         0.2s
 => => sha256:03bf319e97a9288588235831373f7e1eb9277b2b24375f84d97bd3c6192ba808 14.47MB / 14.47MB                  15.8s
 => => sha256:ac4f3e55c8492b4403bd1889a560387dc9a1fadff3bfc48a7b085e0738a5fcb4 1.29MB / 1.29MB                     1.8s
 => => sha256:40748add9f4f6f944f334cbfc286590d6e93f60fb06f6ee7ffa1b894080ad861 29.84MB / 29.84MB                  30.3s
 => => extracting sha256:40748add9f4f6f944f334cbfc286590d6e93f60fb06f6ee7ffa1b894080ad861                          0.6s
 => => extracting sha256:ac4f3e55c8492b4403bd1889a560387dc9a1fadff3bfc48a7b085e0738a5fcb4                          0.1s
 => => extracting sha256:03bf319e97a9288588235831373f7e1eb9277b2b24375f84d97bd3c6192ba808                          0.4s
 => => extracting sha256:7cb68d39cd284bb0f746ee037b6c487e5cb431f600487f124bca7f6b433851ea                          0.0s
 => [salespilot-api internal] load build context                                                                   0.1s
 => => transferring context: 43.86kB                                                                               0.0s
 => [salespilot-web build 1/6] FROM docker.io/library/node:22-alpine@sha256:1314fb30ec37592d5845e5a160d522c0e680  55.8s
 => => resolve docker.io/library/node:22-alpine@sha256:1314fb30ec37592d5845e5a160d522c0e680972aa534549940b8d73bde  0.1s
 => => sha256:177fffbd7f516ce769745a38154a76ab1cc31d9f87f1c4ea5e448f6548fea4c4 443B / 443B                         0.3s
 => => sha256:e868d1035e5072f0e369d44b840e8532b9500f7cc74aa8c908ccd2e1b9898eb3 1.26MB / 1.26MB                     1.5s
 => => sha256:87aaee1f6667374a3b8e33a252954e01b1fac9749bb0c570022533b9120d13a1 56.25MB / 56.25MB                  52.4s
 => => extracting sha256:87aaee1f6667374a3b8e33a252954e01b1fac9749bb0c570022533b9120d13a1                          1.0s
 => => extracting sha256:e868d1035e5072f0e369d44b840e8532b9500f7cc74aa8c908ccd2e1b9898eb3                          0.0s
 => => extracting sha256:177fffbd7f516ce769745a38154a76ab1cc31d9f87f1c4ea5e448f6548fea4c4                          0.0s
 => [salespilot-web internal] load build context                                                                   0.2s
 => => transferring context: 114.19kB                                                                              0.0s
 => [salespilot-web stage-1 1/3] FROM docker.io/library/nginx:1.27-alpine@sha256:65645c7bb6a0661892a8b03b89d0743  23.1s
 => => resolve docker.io/library/nginx:1.27-alpine@sha256:65645c7bb6a0661892a8b03b89d0743208a18dd2f3f17a54ef4b76f  0.1s
 => => sha256:39c2ddfd6010082a4a646e7ca44e95aca9bf3eaebc00f17f7ccc2954004f2a7d 15.52MB / 15.52MB                  16.5s
 => => sha256:34a64644b756511a2e217f0508e11d1a572085d66cd6dc9a555a082ad49a3102 1.40kB / 1.40kB                     0.3s
 => => sha256:197eb75867ef4fcecd4724f17b0972ab0489436860a594a9445f8eaff8155053 1.21kB / 1.21kB                     0.1s
 => => sha256:81bd8ed7ec6789b0cb7f1b47ee731c522f6dba83201ec73cd6bca1350f582948 402B / 402B                         0.1s
 => => sha256:d7e5070240863957ebb0b5a44a5729963c3462666baa2947d00628cb5f2d5773 955B / 955B                         0.1s
 => => sha256:b464cfdf2a6319875aeb27359ec549790ce14d8214fcb16ef915e4530e5ed235 629B / 629B                         0.1s
 => => sha256:61ca4f733c802afd9e05a32f0de0361b6d713b8b53292dc15fb093229f648674 1.79MB / 1.79MB                     2.3s
 => => sha256:f18232174bc91741fdf3da96d85011092101a032a93a388b79e99e69c2d5c870 3.64MB / 3.64MB                     3.4s
 => => extracting sha256:f18232174bc91741fdf3da96d85011092101a032a93a388b79e99e69c2d5c870                          0.1s
 => => extracting sha256:61ca4f733c802afd9e05a32f0de0361b6d713b8b53292dc15fb093229f648674                          0.1s
 => => extracting sha256:b464cfdf2a6319875aeb27359ec549790ce14d8214fcb16ef915e4530e5ed235                          0.0s
 => => extracting sha256:d7e5070240863957ebb0b5a44a5729963c3462666baa2947d00628cb5f2d5773                          0.0s
 => => extracting sha256:81bd8ed7ec6789b0cb7f1b47ee731c522f6dba83201ec73cd6bca1350f582948                          0.0s
 => => extracting sha256:197eb75867ef4fcecd4724f17b0972ab0489436860a594a9445f8eaff8155053                          0.0s
 => => extracting sha256:34a64644b756511a2e217f0508e11d1a572085d66cd6dc9a555a082ad49a3102                          0.0s
 => => extracting sha256:39c2ddfd6010082a4a646e7ca44e95aca9bf3eaebc00f17f7ccc2954004f2a7d                          0.3s
 => [salespilot-web stage-1 2/3] COPY nginx.conf /etc/nginx/conf.d/default.conf                                    0.1s
 => [salespilot-api 2/5] WORKDIR /app                                                                              0.1s
 => [salespilot-api 3/5] COPY requirements.txt .                                                                   0.0s
 => CANCELED [salespilot-api 4/5] RUN pip install --no-cache-dir -r requirements.txt                              95.5s
 => [salespilot-web build 2/6] WORKDIR /src                                                                        0.1s
 => [salespilot-web build 3/6] COPY package.json package-lock.json ./                                              0.1s
 => ERROR [salespilot-web build 4/6] RUN npm ci                                                                   71.4s
------
 > [salespilot-web build 4/6] RUN npm ci:
71.29 npm error Exit handler never called!
71.29 npm error This is an error with npm itself. Please report this error at:
71.29 npm error   <https://github.com/npm/cli/issues>
71.29 npm error A complete log of this run can be found in: /root/.npm/_logs/2026-11-27T11_42_09_820Z-debug-0.log
------
Dockerfile:4

--------------------

   2 |     WORKDIR /src

   3 |     COPY package.json package-lock.json ./

   4 | >>> RUN npm ci

   5 |     COPY . .

   6 |     RUN npm run build

--------------------

target salespilot-web: failed to solve: process "/bin/sh -c npm ci" did not complete successfully: exit code: 1



View build details: docker-desktop://dashboard/build/default/default/wyaqyqvfg8ica5pdxo0xcraci


What's next:
    Debug this Compose error with Gordon → docker ai "help me fix this compose error"
PS D:\DWH\SalesPilot>


