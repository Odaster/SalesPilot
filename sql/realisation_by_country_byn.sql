-- Итог реализации в BYN: страна, код ГП, наименование, сумма.
--
-- Формула строки: цена упаковки * количество в единицах * курс валюты документа.
-- Курс: iceberg.db.exchange_rates.course_per_unit (сколько BYN за 1 единицу валюты).
-- Соединение курса: календарный день реализации = дата курса
-- и валюта документа = валюта курса. base_currency всегда BYN и в ключ не входит.
-- Для валюты BYN/BYR при отсутствии строки курса подставляется 1.
-- Строка в другой валюте без курса на тот же день в итог не входит.
-- Отрицательное количество уменьшает сумму.
-- Каталог Trino: iceberg, схема db. Если каталог называется иначе, замените префикс.

WITH rates AS (
    SELECT
        CAST(course_date AS date) AS rate_date,
        upper(trim(currency)) AS currency,
        max(course_per_unit) AS course_per_unit
    FROM (
        SELECT
            course_date,
            currency,
            COALESCE(
                TRY_CAST(course_per_unit AS decimal(12, 8)),
                TRY_CAST(
                    replace(
                        replace(
                            replace(trim(CAST(course_per_unit AS varchar)), chr(160), ''),
                            ' ',
                            ''
                        ),
                        ',',
                        '.'
                    ) AS decimal(12, 8)
                )
            ) AS course_per_unit
        FROM iceberg.db.exchange_rates
    ) AS parsed_rates
    WHERE course_per_unit IS NOT NULL
    GROUP BY 1, 2
),
lines AS (
    SELECT
        NULLIF(trim(country_of_execition), '') AS country,
        code_gp,
        NULLIF(trim(nomenclature), '') AS nomenclature,
        CAST(date AS date) AS doc_date,
        upper(trim(currency)) AS currency,
        COALESCE(
            TRY_CAST(price_per_package AS decimal(18, 4)),
            TRY_CAST(
                replace(
                    replace(
                        replace(trim(CAST(price_per_package AS varchar)), chr(160), ''),
                        ' ',
                        ''
                    ),
                    ',',
                    '.'
                ) AS decimal(18, 4)
            )
        ) AS price_per_package,
        COALESCE(
            TRY_CAST(amount_in_units AS decimal(18, 3)),
            TRY_CAST(
                replace(
                    replace(
                        replace(trim(CAST(amount_in_units AS varchar)), chr(160), ''),
                        ' ',
                        ''
                    ),
                    ',',
                    '.'
                ) AS decimal(18, 3)
            )
        ) AS amount_in_units
    FROM iceberg.db.realisation
),
priced AS (
    SELECT
        l.country,
        l.code_gp,
        l.nomenclature,
        l.currency,
        l.doc_date,
        l.price_per_package,
        l.amount_in_units,
        CASE
            WHEN l.currency IN ('BYN', 'BYR') THEN COALESCE(r.course_per_unit, CAST(1 AS decimal(12, 8)))
            ELSE r.course_per_unit
        END AS course_per_unit
    FROM lines AS l
    LEFT JOIN rates AS r
        ON l.doc_date = r.rate_date
        AND l.currency = r.currency
    WHERE l.price_per_package IS NOT NULL
        AND l.amount_in_units IS NOT NULL
)
SELECT
    country AS "страна",
    code_gp AS "код гп",
    nomenclature AS "наименование препарата",
    round(sum(price_per_package * amount_in_units * course_per_unit), 2) AS "общая цена byn"
FROM priced
WHERE course_per_unit IS NOT NULL
GROUP BY 1, 2, 3
ORDER BY 1, 2, 3;
