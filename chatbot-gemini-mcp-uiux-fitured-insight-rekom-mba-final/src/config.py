import os
from dotenv import load_dotenv
import mysql.connector
from mysql.connector import Error

load_dotenv()

# Gemini
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
GEMINI_MODEL_NAME = os.environ.get("GEMINI_MODEL_NAME", "gemini-2.5-pro")

if not GEMINI_API_KEY:
    raise RuntimeError(
        "GEMINI_API_KEY belum diset. Isi di file .env atau environment variable."
    )

# Database MySQL
DB_NAME = os.environ.get("DB_NAME", "carta1")
DB_USER = os.environ.get("DB_USER", "root")
DB_PASSWORD = os.environ.get("DB_PASSWORD", "")
DB_HOST = os.environ.get("DB_HOST", "localhost")

# SQLAlchemy connection string (optional)
CONN_STR = f"mysql+mysqlconnector://{DB_USER}:{DB_PASSWORD}@{DB_HOST}/{DB_NAME}"


def get_connection():
    """
    Fungsi resmi koneksi database untuk seluruh project.
    Sekarang setiap modul cukup: from config import get_connection
    """
    try:
        conn = mysql.connector.connect(
            host=DB_HOST,
            user=DB_USER,
            password=DB_PASSWORD,
            database=DB_NAME,
            autocommit=True,
            charset="utf8mb4",
        )
        return conn

    except Error as e:
        raise RuntimeError(f"Gagal konek ke database: {e}")
