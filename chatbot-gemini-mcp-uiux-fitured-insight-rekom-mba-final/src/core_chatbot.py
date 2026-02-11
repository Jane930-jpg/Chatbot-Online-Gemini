import time
from typing import Any, Dict, List, Optional

import pandas as pd
import pymysql
from sqlalchemy import create_engine, text, MetaData

from llama_index.core import SQLDatabase, Settings
from llama_index.llms.gemini import Gemini
from llama_index.embeddings.gemini import GeminiEmbedding
from llama_index.core.query_engine import NLSQLTableQueryEngine

import google.generativeai as genai

from .config import CONN_STR, GEMINI_API_KEY, GEMINI_MODEL_NAME, DB_HOST, DB_USER, DB_PASSWORD, DB_NAME

# ==========================
# 🔌 KONEKSI DB (SQLAlchemy)
# ==========================
engine = create_engine(CONN_STR, pool_recycle=3600)

# Test koneksi saat import (kalau gagal, MCP server akan error lebih awal)
with engine.connect() as conn:
    conn.execute(text("SELECT 1"))

# ==========================
# 🧠 LLM UNTUK LlamaIndex (SQL MODE)
# ==========================
llm_index = Gemini(
    model=GEMINI_MODEL_NAME,
    api_key=GEMINI_API_KEY,
    temperature=0,
)

Settings.embed_model = GeminiEmbedding(
    model_name="text-embedding-004",
    api_key=GEMINI_API_KEY,
)

metadata = MetaData()

sql_db = SQLDatabase(
    engine,
    metadata=metadata,
    include_tables=[
        "salesorder",
        "customer",
        "salesman",
        "group_customer",
        "city",
        "province",
        "sales_detail",
        "product",
        "product_brand",
        "product_type",
    ],
)

schema_hint = """
Database menggunakan MySQL.
SQL harus valid MySQL.
Gunakan fungsi umum seperti YEAR(), MONTH(), DATE_FORMAT(), CURDATE(), NOW().
Jangan gunakan fungsi non-MySQL (STRFTIME, DATE_TRUNC, PARSE_DATETIME, dll).
"""

query_engine = NLSQLTableQueryEngine(
    sql_database=sql_db,
    llm=llm_index,
    schema_extract_prompt=schema_hint,
    verbose=False,
)

# ==========================
# 🤝 KONEKSI DB UNTUK DATA MINING
# ==========================
def db_connection():
    return pymysql.connect(
        host=DB_HOST,
        user=DB_USER,
        password=DB_PASSWORD,
        database=DB_NAME,
    )

# ==========================
# 🧹 BERSIHKAN SQL
# ==========================
def clean_sql(sql_query: str) -> str:
    if not isinstance(sql_query, str):
        return ""
    return (
        sql_query.replace("```sql", "")
        .replace("```", "")
        .strip()
    )

# ==========================
# 🤖 GEMINI LANGSUNG (DATA MINING)
# ==========================
genai.configure(api_key=GEMINI_API_KEY)
gen_model = genai.GenerativeModel(GEMINI_MODEL_NAME)


def generate_sql_datamining(user_input: str) -> str:
    """
    Generate SQL untuk mengambil data yang relevan untuk tugas data mining.
    """
    prompt_sql = f"""
    Kamu adalah AI SQL Generator untuk MySQL.
    Gunakan tabel berikut:

    - salesorder(sales_id, sales_no, customer_id, sales_date, total_amount)
    - customer(customer_id, salesman_id, group_id, fullname, city_id, province_id)
    - salesman(salesman_id, sales_name)
    - sales_detail(detail_id, sales_id, product_id, qty, price, subtotal)
    - product(product_id, label, brand_id, type_id, color_code, cogs)
    - product_brand(brand_id, brand_name)
    - product_type(type_id, type_name)
    - city(city_id, province_id, name)
    - province(province_id, name)

    Tugasmu:
    - Buatkan SQL SELECT valid untuk mengambil data yang dibutuhkan
      agar bisa dilakukan analisis data mining (slope, regression, forecasting, clustering, statistik, dsb).
    - SQL harus valid untuk MySQL.
    - HANYA keluarkan SQL murni, tanpa penjelasan, tanpa markdown, tanpa komentar.
    - Jangan gunakan fungsi yang tidak ada di MySQL (REGR_SLOPE, CORR, dll).

    Pertanyaan user:
    {user_input}
    """

    sql_raw = gen_model.generate_content(prompt_sql).text
    return clean_sql(sql_raw)


def analyze_data(
        user_input: str,
        df: Optional[pd.DataFrame],
        sql_query: Optional[str],
        sql_success: bool,
        sql_error: Optional[str] = None,
    ) -> str:
        """
        Analisis Data Mining yang benar-benar:
        - Tidak mengarang angka
        - Hanya menghitung dari df jika SQL sukses
        - Jika SQL gagal → hanya jawaban konseptual tanpa angka
        """

        if sql_success and df is not None and not df.empty:
            # Kirim data asli sebagai dasar perhitungan
            data_repr = df.to_string()

            prompt = f"""
    Kamu adalah AI Data Mining yang KETAT dan TIDAK BOLEH MENGARANG ANGKA.

    SQL berhasil dieksekusi.
    Kamu HARUS menghitung SEMUA angka, statistik, slope, tren, dll
    • hanya dari DataFrame berikut
    • tidak boleh mengubah nilai
    • tidak boleh menggunakan perkiraan
    • tidak boleh menggunakan contoh angka lain

    SQL Query:
    {sql_query}

    DataFrame:
    {data_repr}

    Tugas user:
    "{user_input}"

    Jika user meminta:
    - slope → hitung slope dari df
    - regression → lakukan perhitungan dari df
    - total penjualan → hitung dari df
    - trend → analisis df tanpa mengubah nilai

    JANGAN gunakan SATU ANGKA pun yang tidak berasal dari DataFrame di atas.
    """
        else:
            # SQL gagal → hanya konsep
            prompt = f"""
    SQL GAGAL dieksekusi sehingga TIDAK ADA DATA.

    SQL Error:
    {sql_error}

    Tugas user:
    "{user_input}"

    Instruksi:
    - Jelaskan konsep metode data mining (slope, regression, trend, forecasting, clustering, dll)
    - Jangan menyebut angka sama sekali
    - Jangan membuat contoh angka
    - Jangan memberikan hasil numerik
    - Hanya jelaskan metodologi, formula, langkah-langkah
    """

        resp = gen_model.generate_content(prompt)
        return resp.text.strip()



# ==========================
# DETEKSI MODE
# ==========================
analysis_keywords = [
    "slope",
    "regression",
    "regresi",
    "forecast",
    "forecasting",
    "prediksi",
    "prediction",
    "trend",
    "tren",
    "statistik",
    "analisis",
    "analysis",
    "correlation",
    "korelasi",
    "cluster",
    "clustering",
    "prophet",
    "arima",
    "time series",
    "time-series",
]

def is_data_mining_question(q: str) -> bool:
    q_lower = q.lower()
    return any(word in q_lower for word in analysis_keywords)

# ==========================
# FUNGSI MODE SQL
# ==========================
def run_sql_mode(user_input: str) -> Dict[str, Any]:
    """
    Mode NLSQL (LlamaIndex) -> generate SQL + eksekusi + jawaban LLM.
    Return dalam bentuk dict agar enak dipakai di MCP.
    """
    start = time.time()
    try:
        resp = query_engine.query(user_input)
        sql_used = resp.metadata.get("sql_query", None)

        rows: List[Dict[str, Any]] = []
        if sql_used:
            with engine.connect() as conn:
                df = pd.read_sql(sql_used, conn)
                rows = df.to_dict(orient="records")

        elapsed = time.time() - start
        return {
            "mode": "SQL",
            "success": True,
            "sql": sql_used,
            "rows": rows,
            "llm_answer": str(resp),
            "elapsed_seconds": elapsed,
        }
    except Exception as e:
        elapsed = time.time() - start
        return {
            "mode": "SQL",
            "success": False,
            "error": str(e),
            "elapsed_seconds": elapsed,
        }

# ==========================
# FUNGSI MODE DATA MINING
# ==========================
def run_data_mining_mode(user_input: str) -> Dict[str, Any]:
    """
    Mode Data Mining:
    1) Coba generate SQL (Gemini)
    2) Coba eksekusi SQL -> DataFrame
    3) Teruskan ke Gemini untuk analisis (konseptual +/ data)
    """
    start = time.time()

    sql_query: Optional[str] = None
    df: Optional[pd.DataFrame] = None
    sql_success: bool = False
    sql_error: Optional[str] = None

    # 1) Generate SQL
    try:
        sql_query = generate_sql_datamining(user_input)
    except Exception as e:
        sql_error = f"Gagal generate SQL: {e}"

    # 2) Eksekusi SQL kalau ada
    if sql_query:
        try:
            conn = db_connection()
            df = pd.read_sql(sql_query, conn)
            conn.close()
            sql_success = True
        except Exception as e:
            sql_success = False
            sql_error = str(e)

    # 3) Analisis dengan Gemini
    try:
        analysis_result = analyze_data(
            user_input=user_input,
            df=df,
            sql_query=sql_query,
            sql_success=sql_success,
            sql_error=sql_error,
        )
    except Exception as e:
        analysis_result = f"Error saat analisis Gemini: {e}"

    elapsed = time.time() - start
    rows: List[Dict[str, Any]] = []
    if df is not None and not df.empty:
        rows = df.to_dict(orient="records")

    return {
        "mode": "DATA_MINING",
        "success": True,
        "sql": sql_query,
        "sql_success": sql_success,
        "sql_error": sql_error,
        "rows": rows,
        "analysis": analysis_result,
        "elapsed_seconds": elapsed,
    }

# ==========================
# FUNGSI AUTO MODE (logika asli)
# ==========================
def run_auto_mode(user_input: str) -> Dict[str, Any]:
    """
    FINAL AUTO MODE — sesuai logika yang kamu mau

        1. Coba SQL dahulu (selalu)
        2. Jika SQL BERHASIL:
              - kembalikan RAW DATA
              - jika bukan pertanyaan SQL murni → tambahkan ANALISIS GEMINI
        3. Jika SQL GAGAL:
              - Gemini hanya menjelaskan konsep (NO NUMBERS ALLOWED)
    """

    # ---------------------------------------------------
    # 1) Generate SQL dari Gemini untuk ambil data mentah
    # ---------------------------------------------------
    try:
        sql_query = generate_sql_datamining(user_input)
    except Exception as e:
        sql_query = None

    df = None
    sql_success = False
    sql_error = None

    # ---------------------------------------------------
    # 2) Eksekusi SQL
    # ---------------------------------------------------
    if sql_query:
        try:
            conn = db_connection()
            df = pd.read_sql(sql_query, conn)
            conn.close()
            sql_success = True
        except Exception as e:
            sql_success = False
            sql_error = str(e)

    # ---------------------------------------------------
    # 3) JIKA SQL BERHASIL
    # ---------------------------------------------------
    if sql_success and df is not None and not df.empty:

        rows = df.to_dict(orient="records")

        # -------------------------------
        # Case A — user hanya tanya SQL
        # -------------------------------
        if user_input.lower().strip().startswith(("select", "berapa", "tampilkan", "list")):
            return {
                "mode": "AUTO-SQL",
                "sql_used": sql_query,
                "raw_data": format_raw_data(rows),
                "analysis": None
            }

        # ----------------------------------------------------
        # Case B — user minta analisis (slope/regresi/tren)
        # ----------------------------------------------------
        analysis = analyze_data(
            user_input=user_input,
            df=df,
            sql_query=sql_query,
            sql_success=True
        )

        return {
            "mode": "AUTO-ANALYSIS",
            "sql_used": sql_query,
            "raw_data": rows,
            "analysis": analysis
        }

    # ---------------------------------------------------
    # 4) SQL GAGAL → Gemini menjawab tanpa angka
    # ---------------------------------------------------
    fallback = analyze_data(
        user_input=user_input,
        df=None,
        sql_query=sql_query,
        sql_success=False,
        sql_error=sql_error
    )

    return {
        "mode": "AUTO-FALLBACK",
        "sql_used": sql_query,
        "raw_data": None,
        "analysis": fallback,
        "error": sql_error
    }
    
def format_raw_data(rows):
    if not rows:
        return "(data kosong)"

    try:
        import json
        return json.dumps(rows, indent=2)
    except:
        return str(rows)


    
    



