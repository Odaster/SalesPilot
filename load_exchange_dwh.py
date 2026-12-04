import argparse
from datetime import datetime
from io import BytesIO
import os
import boto3
import pandas as pd
from pyspark.sql import SparkSession
from pyspark.sql.functions import coalesce, col, lit, regexp_replace, try_to_timestamp
from pyspark.sql.types import DecimalType

TARGET_COLS = [
    "currency",
    "base_currency",
    "course_date",
    "course_numerator",
    "course_denominator",
    "course_per_unit",
    "amount_of_records",
]

SOURCES = {
    "1C": {
        "skiprows": 8,
        "sep": None,
        "columns": {
            "Валюта": "currency",
            "Базовая валюта": "base_currency",
            "Дата курса": "course_date",
            "Курс (Числитель)": "course_numerator",
            "Курс (Знаменатель)": "course_denominator",
            "Курс к единице": "course_per_unit",
            "Количество записей": "amount_of_records",
        },
    },
    "ASYFP": {
        "skiprows": 0,
        "sep": ";",
        "columns": {
            "Валюта": "currency",
            "Дата курса": "course_date",
            "Курс к единице": "course_per_unit",
        },
    },
}

parser = argparse.ArgumentParser(description="Загрузка курсов валют (XLSX и CSV) в iceberg.db.exchange_rates")
parser.add_argument("--s3-key", required=True, help="Путь к файлу в бакете lake")
parser.add_argument("--source", required=True, choices=SOURCES.keys(), help="Источник (excel 1C или csv ASYFP)")
args = parser.parse_args()

cfg = SOURCES[args.source]
s3_key = args.s3_key
source_file = os.path.basename(s3_key)
_, file_ext = os.path.splitext(source_file.lower())
load_date = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

S3_ENDPOINT = "http://seaweedfs:8333"
ACCESS_KEY = "admin"
SECRET_KEY = "password"
BUCKET_LANDING = "lake"
TARGET_TABLE = "iceberg.db.exchange_rates"

s3_client = boto3.client(
    "s3",
    endpoint_url=S3_ENDPOINT,
    aws_access_key_id=ACCESS_KEY,
    aws_secret_access_key=SECRET_KEY,
    region_name="us-east-1",
)

response = s3_client.get_object(Bucket=BUCKET_LANDING, Key=s3_key)
file_bytes = BytesIO(response["Body"].read())

if file_ext in [".xlsx", ".xls"]:
    pdf = pd.read_excel(file_bytes, skiprows=cfg["skiprows"], engine="openpyxl")
elif file_ext == ".csv":
    try:
        pdf = pd.read_csv(file_bytes, skiprows=cfg["skiprows"], sep=cfg["sep"], encoding="utf-8")
    except UnicodeDecodeError:
        file_bytes.seek(0)
        pdf = pd.read_csv(file_bytes, skiprows=cfg["skiprows"], sep=cfg["sep"], encoding="cp1251")
else:
    raise ValueError(f"Неподдерживаемый формат файла: {file_ext}")

pdf = pdf.dropna(axis=1, how="all")
pdf = pdf.loc[:, ~pdf.columns.astype(str).str.startswith("Unnamed:")]
pdf.columns = [str(c).strip().replace("\n", " ") for c in pdf.columns]

mask_total = pdf.apply(
    lambda row: row.astype(str).str.contains(r"\bИтого\b", case=False, na=False).any(),
    axis=1,
)
if mask_total.any():
    first_total_idx = mask_total.idxmax()
    pdf = pdf.loc[: first_total_idx - 1]

pdf = pdf.dropna(how="all")

pdf = pdf.rename(columns=cfg["columns"])
present_cols = [c for c in TARGET_COLS if c in pdf.columns]
pdf = pdf[present_cols]

for c in pdf.columns:
    pdf[c] = pdf[c].astype(object).where(pdf[c].notna(), None)

spark = (
    SparkSession.builder.appName("ExchangeLandingToIceberg")
    .config("spark.sql.legacy.timeParserPolicy", "CORRECTED")
    .config("spark.sql.catalog.iceberg", "org.apache.iceberg.spark.SparkCatalog")
    .config("spark.sql.catalog.iceberg.type", "rest")
    .config("spark.sql.catalog.iceberg.uri", "http://iceberg-rest:8181")
    .config("spark.sql.catalog.iceberg.warehouse", "s3://warehouse/")
    .config("spark.sql.catalog.iceberg.io-impl", "org.apache.iceberg.aws.s3.S3FileIO")
    .config("spark.sql.catalog.iceberg.s3.endpoint", S3_ENDPOINT)
    .config("spark.sql.catalog.iceberg.s3.path-style-access", "true")
    .config("spark.sql.catalog.iceberg.s3.access-key-id", ACCESS_KEY)
    .config("spark.sql.catalog.iceberg.s3.secret-access-key", SECRET_KEY)
    .config("spark.sql.defaultCatalog", "iceberg")
    .getOrCreate()
)

df = spark.createDataFrame(pdf)

for target_col in TARGET_COLS:
    if target_col not in df.columns:
        df = df.withColumn(target_col, lit(None))

df = df.select(TARGET_COLS)

df = df.withColumn("date_str", regexp_replace(col("course_date").cast("string"), "T", " "))
df = df.withColumn("date_str", regexp_replace(col("date_str"), "Z$", ""))

df = df.withColumn(
    "course_date",
    coalesce(
        try_to_timestamp(col("date_str"), lit("dd.MM.yyyy HH:mm:ss")),
        try_to_timestamp(col("date_str"), lit("dd.MM.yyyy H:mm:ss")),
        try_to_timestamp(col("date_str"), lit("yyyy-MM-dd HH:mm:ss")),
        try_to_timestamp(col("date_str"), lit("yyyy-MM-dd HH:mm:ss.SSS")),
        try_to_timestamp(col("date_str"), lit("dd.MM.yyyy")),
        try_to_timestamp(col("date_str"), lit("yyyy-MM-dd")),
        try_to_timestamp(col("date_str"), lit("dd-MM-yyyy")),
    ),
).drop("date_str")

df = df.withColumn("base_currency", col("base_currency").cast("string"))

for dec_col, scale in [
    ("course_numerator", 5),
    ("course_denominator", 5),
    ("course_per_unit", 5),
]:
    df = df.withColumn(dec_col, regexp_replace(col(dec_col).cast("string"), ",", "."))
    df = df.withColumn(dec_col, regexp_replace(col(dec_col), r"\s+", "").cast(DecimalType(18, scale)))

df = df.withColumn("amount_of_records", col("amount_of_records").cast("int"))

df = df.withColumn(
    "base_currency",
    coalesce(col("base_currency").cast("string"), lit("BYN"))
)


df = df.withColumn("source_system", lit(args.source))
df = df.withColumn("source_file", lit(source_file))
df = df.withColumn("load_date", lit(load_date))

spark.sql("CREATE NAMESPACE IF NOT EXISTS iceberg.db")

if not spark.catalog.tableExists(TARGET_TABLE):
    df.writeTo(TARGET_TABLE) \
        .tableProperty("format-version", "2") \
        .tableProperty("write.format.default", "parquet") \
        .create()
else:
    safe_sys = args.source.replace("'", "''")
    safe_file = source_file.replace("'", "''")
    spark.sql(
        f"DELETE FROM {TARGET_TABLE} "
        f"WHERE source_system = '{safe_sys}' AND source_file = '{safe_file}'"
    )
    df.writeTo(TARGET_TABLE).append()

print(f"[SUCCESS] Источник '{args.source}', файл '{source_file}': загружено {df.count()} строк.")
spark.stop()
