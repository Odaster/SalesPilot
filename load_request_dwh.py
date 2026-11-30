import argparse
from datetime import datetime
from io import BytesIO
import os
import boto3
import pandas as pd
from pyspark.sql import SparkSession
from pyspark.sql.functions import (
    coalesce, col, concat_ws, lit, sha2, regexp_replace, try_to_timestamp, substring_index,
)
from pyspark.sql.types import DecimalType


SOURCES = {
    "1C": {
        "skiprows": 8,
        "sep": None,
        "columns": {
            "Заявка клиента.Контрагент": "counteragent",
            "Заявка клиента.Дата": "date",
            "Характеристика.Код ГП": "code_gp",
            "Номенклатура": "nomenclature",
            "Страна исполнения": "country_of_execution",
            "Заявка клиента.Валюта": "currency",
            "Заявлено или общее количество": "declared_or_requested",
            "Цена упаковки рассчитанная": "calculated_package_price",
        },
    },
    "ASYFP": {
        "skiprows": 0,
        "sep": ";",
        "columns": {
            "RequestDate": "date",
            "ShortName": "counteragent",
            "Currency": "currency",
            "Country": "country_of_execution",
            "ProductCode": "code_gp",
            "CommercialName": "nomenclature",
            "Amount": "declared_or_requested",
            "Price": "calculated_package_price",
        },
    },
}

parser = argparse.ArgumentParser(description="Загрузка заявок (XLSX и CSV) в iceberg.db.requests")
parser.add_argument("--s3-key", required=True, help="Путь к файлу в бакете lake")
parser.add_argument("--source", required=True, choices=SOURCES.keys(), help="Источник данных")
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
TARGET_TABLE = "iceberg.db.requests"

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
expected_cols = list(cfg["columns"].values())
pdf = pdf[expected_cols]

REQUIRED_COLS = ["code_gp"]
for req_col in REQUIRED_COLS:
    pdf[req_col] = pdf[req_col].replace(r"^\s*$", pd.NA, regex=True)
pdf = pdf.dropna(subset=REQUIRED_COLS)

for c in pdf.select_dtypes(include=["object"]).columns:
    pdf[c] = pdf[c].astype(str).replace({"nan": None, "None": None, "<NA>": None})

spark = (
    SparkSession.builder.appName("RequestLandingToIceberg")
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

df = df.withColumn("date_str", regexp_replace(col("date").cast("string"), "T", " "))
df = df.withColumn("date_str", regexp_replace(col("date_str"), "Z$", ""))

df = df.withColumn(
    "date",
    coalesce(
        try_to_timestamp(col("date_str"), lit("dd.MM.yyyy HH:mm:ss")),
        try_to_timestamp(col("date_str"), lit("dd.MM.yyyy H:mm:ss")),
        try_to_timestamp(col("date_str"), lit("yyyy-MM-dd HH:mm:ss")),
        try_to_timestamp(col("date_str"), lit("yyyy-MM-dd HH:mm:ss.SSS")),
        try_to_timestamp(col("date_str"), lit("yyyy-MM-dd")),
        try_to_timestamp(col("date_str"), lit("dd.MM.yyyy")),
    ),
).drop("date_str")

df = df.withColumn("code_gp", col("code_gp").cast("int"))
df = df.withColumn("declared_or_requested", col("declared_or_requested").cast("int"))
df = df.withColumn(
    "declared_or_requested",
    regexp_replace(col("declared_or_requested").cast("string"), ",", "."),
)
df = df.withColumn(
    "declared_or_requested",
    regexp_replace(col("declared_or_requested"), r"\s+", "").cast(DecimalType(18, 2)),
)

# Оставить текст только до первой запятой
df = df.withColumn("nomenclature", substring_index(col("nomenclature"), ",", 1))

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