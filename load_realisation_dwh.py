from datetime import datetime
from io import BytesIO
import boto3
import pandas as pd
from pyspark.sql import SparkSession
from pyspark.sql.functions import coalesce, col, concat_ws, lit, sha2, regexp_replace, try_to_timestamp


# 1. НАСТРОЙКИ И СЛОВАРЬ ПЕРЕВОДА КОЛОНОК
S3_ENDPOINT = "http://seaweedfs:8333"
ACCESS_KEY = "admin"
SECRET_KEY = "password"
BUCKET_LANDING = "lake"

load_date = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
s3_key = f"landing/realisation_reports/load_date=2026-11-20/ВыгрузкаРТУ3.xlsx"

SKIP_ROWS_TOP = 8

COLUMN_TRANSLATION = {
    "Реализация товаров и услуг.Клиент": "client",
    "Реализация товаров и услуг.Дата": "date",
    "Характеристика.Код ГП": "code_gp",
    "Номенклатура": "nomenclature",
    "Серия.Страна исполнения": "country_of_execition",
    "Реализация товаров и услуг.Валюта": "currency",
    "Количество (в единицах хранения)": "amount_in_units",
    "Цена, упак": "price_per_package",
}

# 2. СКАЧИВАНИЕ СЫРОГО ФАЙЛА ИЗ S3 (LAKE)
s3_client = boto3.client(
    "s3",
    endpoint_url=S3_ENDPOINT,
    aws_access_key_id=ACCESS_KEY,
    aws_secret_access_key=SECRET_KEY,
    region_name="us-east-1",
)

response = s3_client.get_object(Bucket=BUCKET_LANDING, Key=s3_key)
excel_bytes = BytesIO(response["Body"].read())

# 3. ОЧИСТКА И ПЕРЕВОД В PANDAS
pdf = pd.read_excel(excel_bytes, skiprows=SKIP_ROWS_TOP, engine="openpyxl")

# А. Убираем пустые столбцы между данными (R8C2, R8C3 и т.д.)
pdf = pdf.dropna(axis=1, how="all")
pdf = pdf.loc[:, ~pdf.columns.astype(str).str.startswith("Unnamed:")]

# Убираем случайные пробелы и переносы строк в русских заголовках перед маппингом
pdf.columns = [str(c).strip().replace("\n", " ") for c in pdf.columns]

# Б. Отрезаем строку "Итого" и всё, что может идти после нее (подписи, примечания)
# Ищем слово "Итого" в любом столбце таблицы
mask_total = pdf.apply(
    lambda row: row.astype(str).str.contains(r"\bИтого\b", case=False, na=False).any(),
    axis=1,
)

if mask_total.any():
    # Находим индекс первой строки со словом "Итого" и обрезаем таблицу строго до нее
    first_total_idx = mask_total.idxmax()
    pdf = pdf.loc[: first_total_idx - 1]

# Дополнительно убираем полностью пустые строки, если они были перед "Итого"
pdf = pdf.dropna(how="all")

# В. Переводим названия колонок по словарю
pdf = pdf.rename(columns=COLUMN_TRANSLATION)

expected_cols = list(COLUMN_TRANSLATION.values())
pdf = pdf[expected_cols]

REQUIRED_COLS = ["code_gp"]

for req_col in REQUIRED_COLS:
    pdf[req_col] = pdf[req_col].replace(r"^\s*$", pd.NA, regex=True)
pdf = pdf.dropna(subset=REQUIRED_COLS)

# Г. Защита от конфликта типов при передаче в Spark
for c in pdf.select_dtypes(include=["object"]).columns:
    pdf[c] = pdf[c].astype(str).replace({"nan": None, "None": None})

# 4. ЗАПИСЬ В ICEBERG ЧЕРЕЗ SPARK
spark = (
    SparkSession.builder.appName("ExcelRTYLandingToIceberg")
    .config("spark.sql.legacy.timeParserPolicy", "CORRECTED")
    .config("spark.sql.catalog.iceberg", "org.apache.iceberg.spark.SparkCatalog")
    .config("spark.sql.catalog.iceberg.type", "rest")
    .config("spark.sql.catalog.iceberg.uri", "http://iceberg-rest:8181")
    .config("spark.sql.catalog.iceberg.warehouse", "s3://warehouse/")
    .config(
        "spark.sql.catalog.iceberg.io-impl", "org.apache.iceberg.aws.s3.S3FileIO"
    )
    .config("spark.sql.catalog.iceberg.s3.endpoint", S3_ENDPOINT)
    .config("spark.sql.catalog.iceberg.s3.path-style-access", "true")
    .config("spark.sql.catalog.iceberg.s3.access-key-id", ACCESS_KEY)
    .config("spark.sql.catalog.iceberg.s3.secret-access-key", SECRET_KEY)
    .config("spark.sql.defaultCatalog", "iceberg")
    .getOrCreate()
)

df = spark.createDataFrame(pdf)

df = df.withColumn("date_str", regexp_replace(col("date").cast("string"), "T", " ")) \
       .withColumn("date_str", regexp_replace(col("date_str"), "Z$", ""))

df = df.withColumn(
    "date",
    coalesce(
        try_to_timestamp(col("date_str"), lit("dd.MM.yyyy HH:mm:ss")),
        try_to_timestamp(col("date_str"), lit("dd.MM.yyyy H:mm:ss")),
        try_to_timestamp(col("date_str"), lit("yyyy-MM-dd HH:mm:ss")),
        try_to_timestamp(col("date_str"), lit("yyyy-MM-dd HH:mm:ss.SSS")),
        try_to_timestamp(col("date_str"), lit("yyyy-MM-dd")),
        try_to_timestamp(col("date_str"), lit("dd.MM.yyyy"))
    )
).drop("date_str")

df = df.withColumn("code_gp", col("code_gp").cast("int"))

# Добавляем технический хэш строки row_id и дату загрузки
df = df.withColumn(
    "row_id",
    sha2(
        concat_ws(
            "||", *[coalesce(col(c).cast("string"), lit("__NULL__")) for c in expected_cols]
        ),
        256,
    ),
).withColumn("load_date", lit(load_date))

# Создаем базу (namespace) и сохраняем таблицу в формате Parquet под управлением Iceberg
spark.sql("CREATE NAMESPACE IF NOT EXISTS iceberg.db")

df.writeTo("iceberg.db.realisation") \
    .tableProperty("format-version", "2") \
    .tableProperty("write.format.default", "parquet") \
    .createOrReplace()

print(f"[SUCCESS] Загружено строк в Iceberg: {df.count()}")
spark.stop()
