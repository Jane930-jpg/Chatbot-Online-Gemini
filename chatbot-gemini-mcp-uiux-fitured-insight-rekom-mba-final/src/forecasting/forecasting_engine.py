# ============================================================
#   FORECASTING ENGINE – FINAL VERSION (STABLE)
# ============================================================
import re
import json
import pandas as pd
from prophet import Prophet
from mysql.connector import Error
from src.config import get_connection, GEMINI_API_KEY, GEMINI_MODEL_NAME
import google.generativeai as genai

genai.configure(api_key=GEMINI_API_KEY)
llm = genai.GenerativeModel(GEMINI_MODEL_NAME)


# ============================================================
#  SANITIZE INPUT
# ============================================================

def sanitize_like_value(v):
    if not v:
        return ""
    return str(v).replace("'", "''")


# ============================================================
#  SQL BUILDER – FINAL FIXED VERSION
# ============================================================

def build_sql_from_spec(spec: dict) -> str:
    metric = spec["metric"]
    group_by = spec["group_by"]
    filters = spec["filters"]

    # Metric
    if metric == "qty":
        metric_expr = "SUM(COALESCE(sd.qty, 0))"
    elif metric == "order_count":
        metric_expr = "COUNT(DISTINCT so.sales_id)"
    else:
        metric_expr = "SUM(COALESCE(sd.subtotal, so.total_amount))"

    # Group mapping
    group_map = {
        "product_label": "p.label",
        "brand_name": "pb.brand_name",
        "salesman_name": "sm.sales_name",
        "customer_name": "c.fullname",
        "city_name": "ct.name",
        "province_name": "pr.name",
    }
    group_expr = group_map.get(group_by) if group_by else None

    # FROM + JOIN
    from_clause = """
        salesorder so
        LEFT JOIN sales_detail sd ON sd.sales_id = so.sales_id
        LEFT JOIN product p ON p.product_id = sd.product_id
        LEFT JOIN product_brand pb ON pb.brand_id = p.brand_id
        LEFT JOIN customer c ON c.customer_id = so.customer_id
        LEFT JOIN salesman sm ON sm.salesman_id = c.salesman_id
        LEFT JOIN city ct ON ct.city_id = c.city_id
        LEFT JOIN province pr ON pr.province_id = ct.province_id
    """

    # WHERE
    wc = ["so.sales_date IS NOT NULL"]

    if filters.get("single_year"):
        wc.append(f"YEAR(so.sales_date) = {int(filters['single_year'])}")
    else:
        if filters.get("year_from"):
            wc.append(f"YEAR(so.sales_date) >= {int(filters['year_from'])}")
        if filters.get("year_to"):
            wc.append(f"YEAR(so.sales_date) <= {int(filters['year_to'])}")

    # LIKE filters
    like_fields = {
        "product_keyword": "p.label",
        "brand_keyword": "pb.brand_name",
        "salesman_keyword": "sm.sales_name",
        "customer_keyword": "c.fullname",
        "city_keyword": "ct.name",
        "province_keyword": "pr.name",
    }

    for key, col in like_fields.items():
        v = sanitize_like_value(filters.get(key, ""))
        if v:
            wc.append(f"{col} LIKE '%{v}%'")

    where_clause = " AND ".join(wc)
    date_expr = "DATE_FORMAT(so.sales_date, '%Y-%m-01')"

    # Final SQL — CORRECT ORDER (tidak ada kolom setelah ORDER BY)
    if group_expr:
        sql = f"""
            SELECT
                {date_expr} AS date,
                {group_expr} AS group_value,
                {metric_expr} AS value
            FROM {from_clause}
            WHERE {where_clause}
            GROUP BY date, group_value
            ORDER BY date ASC, group_value ASC
        """

    else:
        sql = f"""
            SELECT
                {date_expr} AS date,
                {metric_expr} AS value
            FROM {from_clause}
            WHERE {where_clause}
            GROUP BY date
            ORDER BY date ASC
        """

    return sql.strip()


# ============================================================
#  CALL LLM → SPEC PARSER
# ============================================================

SYSTEM_PROMPT = """
Anda adalah engine perintah SQL. Tugas Anda:

1. Ambil maksud user (misal: forecasting total penjualan 2026 per produk).
2. Kembalikan JSON dengan format KETAT berikut:

{
 "metric": "total_amount" | "qty" | "order_count",
 "group_by": null OR salah satu:
      "product_label","brand_name","salesman_name",
      "customer_name","city_name","province_name",
 "filters": {
      "single_year": 2026,
      "product_keyword": "",
      "brand_keyword": "",
      "salesman_keyword": "",
      "customer_keyword": "",
      "city_keyword": "",
      "province_keyword": ""
 }
}

3. Tidak boleh memberikan SQL, hanya JSON valid.
4. group_by WAJIB diisi jika user minta "setiap produk / brand / salesman".
- Jangan pernah menggunakan tahun target forecast (misal 2026) sebagai filter SQL.
- SQL HARUS memakai data historis tanpa filter tahun masa depan.
- SQL hanya boleh memfilter tahun atau kondisi yang muncul dari data historis.
- Forecast dilakukan oleh model, bukan oleh SQL.

"""

def extract_json_from_text(text: str):
    """
    Mengambil JSON dari output LLM walaupun:
    - ada ```json
    - ada kata 'json {'
    - ada penjelasan setelah/before JSON
    - ada whitespace/markdown
    """

    # ambil blok {...} pertama dengan regex
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise ValueError("Tidak menemukan objek JSON valid pada output LLM:\n" + text)

    cleaned = match.group(0)

    # hapus trailing koma pada akhir objek (sering dibuat LLM)
    cleaned = re.sub(r",\s*}", "}", cleaned)

    try:
        return json.loads(cleaned)
    except Exception as e:
        raise ValueError("Gagal parse JSON hasil LLM:\n" + cleaned)

def ask_llm_for_spec(user_query):
    resp = llm.generate_content(SYSTEM_PROMPT + "\nUser: " + user_query)
    raw = resp.text.strip()
    spec = extract_json_from_text(raw)

    # HARD FIX: jangan pakai tahun masa depan sebagai filter
    year_fields = ["single_year", "year_from", "year_to"]
    for f in year_fields:
        if spec["filters"].get(f) and int(spec["filters"][f]) > 2025:  # assuming data max 2025
            spec["filters"][f] = None

    return spec




# ============================================================
#  FETCH DATA
# ============================================================

def fetch_timeseries(sql: str):
    conn = get_connection()
    df = pd.read_sql(sql, conn)
    conn.close()

    if df.empty:
        raise ValueError("Dataset kosong untuk query tersebut.")

    return df


# ============================================================
#  RUN PROPHET
# ============================================================

def run_prophet_forecast(df: pd.DataFrame, periods: int):
    df2 = df.copy()
    df2["ds"] = pd.to_datetime(df2["date"])
    df2["y"] = df2["value"]

    model = Prophet()
    model.fit(df2[["ds", "y"]])

    future = model.make_future_dataframe(periods=periods, freq="MS")
    forecast = model.predict(future)

    return forecast[["ds", "yhat", "yhat_lower", "yhat_upper"]]


def extract_json(text: str):
    """
    Menangkap JSON di dalam output LLM secara aman.
    Membersihkan:
    - ```json ... ```
    - prefix seperti 'json {'
    - whitespace di luar JSON
    """
    # ambil blok JSON paling pertama
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise ValueError("Tidak menemukan objek JSON di output LLM.")

    cleaned = match.group(0)

    # kadang LLM menambahkan trailing koma
    cleaned = re.sub(r",\s*}", "}", cleaned)

    return json.loads(cleaned)


# ============================================================
#  MAIN ENGINE
# ============================================================

def run_forecast(user_query: str, periods: int = 6):
    spec = ask_llm_for_spec(user_query)
    sql = build_sql_from_spec(spec)
    df = fetch_timeseries(sql)

    # apakah grouped?
    if "group_value" in df.columns:
        results = {}
        for g, part in df.groupby("group_value"):
            fc = run_prophet_forecast(part, periods)
            results[g] = fc
        return results, spec, sql

    else:
        fc = run_prophet_forecast(df, periods)
        return fc, spec, sql



# ============================================================
#  FORMAT OUTPUT UNTUK UI
# ============================================================

def format_forecast_output(result):
    return "Forecast sukses. Data siap ditampilkan."
