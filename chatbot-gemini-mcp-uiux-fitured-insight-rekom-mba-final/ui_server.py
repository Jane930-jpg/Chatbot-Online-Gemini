# ui_server.py
import os
import sys
import time
from flask import Flask, send_from_directory, request, jsonify
import pandas as pd
from src.core_chatbot import db_connection
from collections import defaultdict
from src.forecasting.forecasting_engine import run_forecast, format_forecast_output

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.join(BASE_DIR, "src")
if SRC_DIR not in sys.path:
    sys.path.append(SRC_DIR)

from src.core_chatbot import (
    run_auto_mode,
    run_sql_mode,
    run_data_mining_mode,
)

from src.ai_insights import (
    make_output_user_friendly,
    summarize_forecast,
    recommend_business_actions,
)

app = Flask(__name__)


@app.route("/")
def index():
    return send_from_directory("web_ui", "index.html")


@app.route("/web_ui/<path:path>")
def static_files(path):
    return send_from_directory("web_ui", path)


# ----------------- CHATBOT /api/ask -----------------
@app.post("/api/ask")
def api_ask():
    start_time = time.time()
    data = request.get_json(force=True) or {}
    question = data.get("question", "").strip()
    mode = data.get("mode", "auto")

    if not question:
        return jsonify({"ok": False, "error": "Pertanyaan tidak boleh kosong."}), 400

    try:
        if mode == "sql":
            result = run_sql_mode(question)
        elif mode == "data_mining":
            result = run_data_mining_mode(question)
        else:
            result = run_auto_mode(question)

        # SUPAYA SQL TIDAK DIUBAH OLEH GEMINI
        if isinstance(result, dict) and result.get("mode") == "AUTO-SQL":
            answer = result.get("raw_data")
        else:
            raw_answer = (
                result.get("analysis")
                or result.get("llm_answer")
                or str(result)
            )
            answer = make_output_user_friendly(raw_answer)

        elapsed = round(time.time() - start_time, 3)

        return jsonify(
            {
                "ok": True,
                "mode": mode,
                "answer": answer,
                "response_time": elapsed,
            }
        )

    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500



# ----------------- FORECASTING /api/forecast -----------------
@app.post("/api/forecast")
def api_forecast():
    data = request.get_json(force=True) or {}

    question = data.get("question", "").strip()
    algorithm = data.get("algorithm", "prophet")  # disimpan, tapi belum dipakai
    horizon = int(data.get("horizon", 12))

    try:
        result, spec, sql = run_forecast(
            user_query=question,
            periods=horizon
        )

        # ==============================
        #   CONVERT DATAFRAME → JSON
        # ==============================
        def df_to_json(df):
            df2 = df.copy()
            df2["ds"] = df2["ds"].astype(str)
            return {
                "ds": df2["ds"].tolist(),
                "yhat": df2["yhat"].tolist(),
                "yhat_lower": df2["yhat_lower"].tolist(),
                "yhat_upper": df2["yhat_upper"].tolist(),
            }

        # grouped forecast → dict of DataFrame
        if isinstance(result, dict):
            forecast_json = {group: df_to_json(df) for group, df in result.items()}
        else:
            forecast_json = df_to_json(result)

        return jsonify({
            "ok": True,
            "forecast": forecast_json,  # <-- frontend memakai key ini
            "spec": spec,
            "sql": sql
        })

    except Exception as e:
        return jsonify({
            "ok": False,
            "mode": "INTERNAL_BACKEND_ERROR",
            "error": str(e)
        })





@app.get("/api/customers")
def get_customers():
    conn = db_connection()
    df = pd.read_sql("SELECT customer_id, fullname FROM customer ORDER BY fullname", conn)
    conn.close()
    return df.to_dict(orient="records")

@app.get("/api/customer-history/<int:customer_id>")
def customer_history(customer_id):
    try:
        sql = """
        SELECT 
            so.sales_date,
            p.label AS product,
            sd.qty,
            sd.price,
            sd.subtotal
        FROM sales_detail sd
        JOIN salesorder so ON sd.sales_id = so.sales_id
        JOIN product p ON sd.product_id = p.product_id
        WHERE so.customer_id = %s
        ORDER BY so.sales_date DESC
        """

        conn = db_connection()
        df = pd.read_sql(sql, conn, params=[customer_id])
        conn.close()

        # pastikan semua nilai JSON valid
        df = df.fillna("").astype(str)

        return jsonify(df.to_dict(orient="records"))

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.get("/api/recommendations/mba/<int:customer_id>")
def recommend_mba(customer_id: int):
    """
    Rekomendasi produk berbasis Market Basket Analysis (MBA)
    - Gunakan seluruh transaksi sales_detail + salesorder
    - Buat rule pasangan produk A -> B
    - Untuk customer tertentu, rekomendasikan B yang belum pernah dibeli
    """

    # 1) Ambil seluruh transaksi produk
    sql = """
    SELECT 
        so.sales_id,
        so.customer_id,
        sd.product_id,
        p.label AS product_label
    FROM sales_detail sd
    JOIN salesorder so ON sd.sales_id = so.sales_id
    JOIN product p ON sd.product_id = p.product_id
    """
    conn = db_connection()
    df = pd.read_sql(sql, conn)
    conn.close()

    if df.empty:
        return []

    # 2) Produk yang pernah dibeli customer ini
    cust_products = set(
        df.loc[df["customer_id"] == customer_id, "product_id"].unique()
    )
    if not cust_products:
        return []

    # 3) Mapping product_id -> nama produk
    prod_labels = (
        df[["product_id", "product_label"]]
        .drop_duplicates()
        .set_index("product_id")["product_label"]
        .to_dict()
    )

    # 4) Bangun transaksi: setiap sales_id = 1 keranjang
    transactions = (
        df.groupby("sales_id")["product_id"]
        .apply(lambda s: set(s))
        .tolist()
    )
    n_trans = len(transactions)

    # 5) Hitung frekuensi item & pasangan item (A,B)
    item_counts = defaultdict(int)
    pair_counts = defaultdict(int)

    for items in transactions:
        for a in items:
            item_counts[a] += 1
        for a in items:
            for b in items:
                if a == b:
                    continue
                pair_counts[(a, b)] += 1

    # 6) Bangun kandidat rekomendasi B utk setiap A yg pernah dibeli customer
    raw_recs = []

    for (a, b), c_ab in pair_counts.items():
        if a not in cust_products:
            continue              # A harus produk yang pernah dibeli customer
        if b in cust_products:
            continue              # B jangan produk yang sudah pernah dibeli

        support_ab = c_ab / n_trans
        support_a = item_counts[a] / n_trans
        support_b = item_counts[b] / n_trans

        confidence = c_ab / item_counts[a]
        lift = confidence / support_b if support_b > 0 else 0.0

        # Filter rule yang terlalu lemah
        if c_ab < 2:             # muncul di < 2 transaksi, buang
            continue
        if confidence < 0.05:    # confidence < 5%, buang
            continue

        raw_recs.append({
            "from_product_id": int(a),
            "from_label": prod_labels.get(a, str(a)),
            "product_id": int(b),
            "product_label": prod_labels.get(b, str(b)),
            "support": float(round(support_ab, 4)),
            "confidence": float(round(confidence, 4)),
            "lift": float(round(lift, 4)),
            "cooccurrence": int(c_ab),
        })

    if not raw_recs:
        return []

    # 7) Dedup per product B -> ambil rule terbaik
    best_by_product = {}
    for r in raw_recs:
        key = r["product_id"]
        score = (r["confidence"], r["lift"], r["cooccurrence"])
        if key not in best_by_product or score > best_by_product[key]["_score"]:
            tmp = r.copy()
            tmp["_score"] = score
            best_by_product[key] = tmp

    final_list = list(best_by_product.values())
    for r in final_list:
        r.pop("_score", None)

    # Urutkan: confidence, lift, lalu jumlah co-occurrence
    final_list.sort(
        key=lambda r: (r["confidence"], r["lift"], r["cooccurrence"]),
        reverse=True,
    )

    # Maksimal 20 rekomendasi
    return final_list[:20]



if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
