```markdown
# AI Chatbot Online - Gemini API Integration with MBA & Forecasting

Proyek ini adalah sistem chatbot cerdas yang mengintegrasikan Large Language Model (LLM) **Gemini** dengan database relasional untuk menangani tugas tanya jawab produk, rekomendasi belanja, dan prediksi stok.

## 🌟 Fitur Utama
- **AI Chatbot (Gemini API)**: Menangani tanya jawab cerdas mengenai data di database menggunakan API Gemini (Paid Tier).
- **Market Basket Analysis (MBA)**: Fitur rekomendasi barang otomatis yang menganalisis pola pembelian konsumen menggunakan algoritma MBA.
- **History Belanja**: Fitur untuk melihat riwayat transaksi pengguna yang tercatat dalam database.
- **Sales Forecasting**: Analisis peramalan penjualan untuk membantu estimasi tren stok di masa depan (versi sederhana).

## 📁 Struktur Proyek & File Penting
- `ui_server.py`: Server utama berbasis **Flask**. Jalankan file ini untuk memulai aplikasi.
- `core_chatbot.py`: Modul inti yang menangani komunikasi antara API Gemini dan query database.
- `config.py`: File konfigurasi untuk API Key Gemini dan kredensial koneksi database.
- `/forecasting`: Direktori yang berisi logika untuk menangani tugas peramalan.
- `/sql_new.zip`: Berisi file SQL untuk database bernama **carta1**.

---

## 🛠️ Instalasi & Persiapan

1. **Database**: 
   - Ekstrak file dari `sql_new.zip`.
   - Import file SQL tersebut ke MySQL Anda dengan nama database **carta1**.
2. **Library**: 
   Pastikan library berikut sudah terinstal di lingkungan Python Anda:
   ```bash
   pip install flask google-generativeai mysql-connector-python pandas

```

3. **Konfigurasi**:
* Buka file `config.py`.
* Masukkan API Key Gemini Anda (Disarankan versi berbayar untuk performa maksimal).
* Sesuaikan kredensial database MySQL Anda (host, user, password).



---

## 🚀 Cara Menjalankan Program

1. Jalankan server dengan perintah Python pada file utama:
```bash
python ui_server.py

```


2. Setelah server berjalan, terminal akan menampilkan alamat **HTTPS server** lokal.
3. Salin alamat tersebut dan tempelkan ke browser Anda untuk membuka antarmuka chatbot (UI Flask).

---

## 📝 Catatan Tambahan

* **API Gemini**: Proyek ini membutuhkan API Key Gemini berbayar karena fitur yang digunakan memerlukan biaya operasional API.
* **Forecasting**: Fitur peramalan saat ini masih dikembangkan secara sederhana.

---

**Dibuat oleh:** Jane Iolana
**Status Proyek:** Research & Development of Chatbot

```
