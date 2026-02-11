# src/ai_insights.py
import json
import re
import datetime as dt
from typing import Any

import pandas as pd
import google.generativeai as genai

from src.config import GEMINI_API_KEY, GEMINI_MODEL_NAME

genai.configure(api_key=GEMINI_API_KEY)
_gemini = genai.GenerativeModel(GEMINI_MODEL_NAME)


def make_output_user_friendly(answer: str) -> str:
    """
    Dipakai untuk:
    - membersihkan output JSON forecasting
    - atau JSON lain
    - atau text biasa
    """
    # Coba parse JSON
    try:
        data = json.loads(answer)

        # Prophet-style JSON (dari df.to_json())
        if (
            isinstance(data, dict)
            and "yhat" in data
            and "yhat_lower" in data
            and "yhat_upper" in data
        ):
            ds_map = data.get("ds", {})
            rows = []
            for key in sorted(data["yhat"].keys(), key=lambda x: int(x)):
                ts = None
                if isinstance(ds_map, dict) and key in ds_map:
                    ts = ds_map[key]
                    # asumsikan epoch ms
                    ds_str = dt.datetime.utcfromtimestamp(ts / 1000.0).strftime(
                        "%Y-%m"
                    )
                else:
                    ds_str = key

                y = float(data["yhat"][key])
                lo = float(data["yhat_lower"][key])
                up = float(data["yhat_upper"][key])
                rows.append((ds_str, y, lo, up))

            lines = [
                "=== Hasil Forecasting ===",
                "Bulan | yhat | lower | upper",
                "------------------------------",
            ]
            for ds_str, y, lo, up in rows:
                lines.append(
                    f"{ds_str} | {y:,.0f} | {lo:,.0f} | {up:,.0f}"
                )
            return "\n".join(lines)

        # JSON umum → pretty-print saja
        return json.dumps(data, indent=2, ensure_ascii=False)
    except Exception:
        pass

    # Fallback: format angka besar
    def fmt_num(m: re.Match) -> str:
        num = float(m.group())
        return f"{num:,.0f}"

    formatted = re.sub(r"\b\d+\.\d+\b", fmt_num, answer)
    return formatted


def _df_to_text(df: pd.DataFrame) -> str:
    tmp = df.copy()
    tmp["ds"] = pd.to_datetime(tmp["ds"]).dt.strftime("%Y-%m-%d")
    return tmp.to_string(index=False)


def summarize_forecast(df: pd.DataFrame) -> str:
    """
    Buat ringkasan forecasting dengan Gemini.
    """
    preview = _df_to_text(df)
    prompt = f"""
Kamu adalah analis data penjualan.

Berikut hasil forecasting penjualan (per bulan):

{preview}

Tolong buat ringkasan yang jelas dan padat:
- Tren umum (naik / turun / stabil)
- Bulan dengan nilai tertinggi dan terendah
- Perkiraan pertumbuhan/penurunan total (secara kualitatif, tidak harus angka pasti)
- Pola musiman jika ada
- Jelaskan dalam bahasa Indonesia yang mudah dipahami user bisnis non-teknis.
"""
    resp = _gemini.generate_content(prompt)
    return resp.text.strip()


def recommend_business_actions(df: pd.DataFrame) -> str:
    """
    Buat rekomendasi bisnis dari tren penjualan.
    """
    preview = _df_to_text(df)
    prompt = f"""
Kamu adalah konsultan bisnis.

Berikut hasil forecasting penjualan per bulan:

{preview}

Berdasarkan data tersebut, berikan rekomendasi bisnis yang actionable:
- Strategi inventory / stok barang
- Strategi marketing (kapan push promo, kapan hemat budget)
- Pengelolaan cashflow dan budget
- Risiko yang perlu diwaspadai
- Peluang pertumbuhan yang bisa dimanfaatkan

Jawab dalam bahasa Indonesia yang rapi, dengan bullet point.
"""
    resp = _gemini.generate_content(prompt)
    return resp.text.strip()
