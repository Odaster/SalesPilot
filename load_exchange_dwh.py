from datetime import datetime
from io import BytesIO
import os
import boto3
import pandas as pd
from pyspark.sql import SparkSession
from pyspark.sql.types import DecimalType
from pyspark.sql.functions import coalesce, col, concat_ws, lit, sha2, regexp_replace, try_to_timestamp


S3_ENDPOINT = "http://seaweedfs:8333"
ACCESS_KEY = "admin"
SECRET_KEY = "password"
BUCKET_LANDING = "lake"

load_date = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
s3_key = f"landing/exchange_reports/load_date=2026-11-20/КурсыВалют.xlsx"

source_file = os.path.basename(s3_key)

SKIP_ROWS_TOP = 8

COLUMN_TRANSLATION = {
    "Валюта": "currency",
    "Базовая валюта": "base_currency",
    "Дата курса": "course_date",
    "Курс (Числитель)": "course_numerator",
    "Курс (Знаменатель)": "course_denominator",
    "Курс к единице": "course_per_unit",
    "Количество записей": "amount_of_records",
}

s3_client = boto3.client(
    "s3",
    endpoint_url=S3_ENDPOINT,
    aws_access_key_id=ACCESS_KEY,
    aws_secret_access_key=SECRET_KEY,
    region_name="us-east-1",
)

response = s3_client.get_object(Bucket=BUCKET_LANDING, Key=s3_key)
excel_bytes = BytesIO(response["Body"].read())

pdf = pd.read_excel(excel_bytes, skiprows=SKIP_ROWS_TOP, engine="openpyxl")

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

pdf = pdf.rename(columns=COLUMN_TRANSLATION)

expected_cols = list(COLUMN_TRANSLATION.values())
pdf = pdf[expected_cols]

for c in pdf.select_dtypes(include=["object"]).columns:
    pdf[c] = pdf[c].astype(str).replace({"nan": None, "None": None})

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

df = df.withColumn("date_str", regexp_replace(col("course_date").cast("string"), "T", " ")) \
       .withColumn("date_str", regexp_replace(col("date_str"), "Z$", ""))

df = df.withColumn(
    "course_date",
    coalesce(
        try_to_timestamp(col("date_str"), lit("dd.MM.yyyy")),
        try_to_timestamp(col("date_str"), lit("yyyy-MM-dd")),
        try_to_timestamp(col("date_str"), lit("dd-MM-yyyy"))
    )
).drop("date_str")

df = df.withColumn("course_numerator", regexp_replace(col("course_numerator").cast("string"), ",", "."))

df = df.withColumn("course_numerator", regexp_replace(col("course_numerator"), r"\s+", "").cast(DecimalType(18, 4)))

df = df.withColumn("course_denominator", regexp_replace(col("course_denominator").cast("string"), ",", "."))

df = df.withColumn("course_denominator", regexp_replace(col("course_denominator"), r"\s+", "").cast(DecimalType(18, 4)))

df = df.withColumn("course_per_unit", regexp_replace(col("course_per_unit").cast("string"), ",", "."))

df = df.withColumn("course_per_unit", regexp_replace(col("course_per_unit"), r"\s+", "").cast(DecimalType(18, 4)))

df = df.withColumn("source_file", lit(source_file))

df = df.withColumn("load_date", lit(load_date)) 

spark.sql("CREATE NAMESPACE IF NOT EXISTS iceberg.db")

df.writeTo("iceberg.db.exchange_rates") \
    .tableProperty("format-version", "2") \
    .tableProperty("write.format.default", "parquet") \
    .createOrReplace()

print(f"[SUCCESS] Загружено строк в Iceberg: {df.count()}")
spark.stop()
