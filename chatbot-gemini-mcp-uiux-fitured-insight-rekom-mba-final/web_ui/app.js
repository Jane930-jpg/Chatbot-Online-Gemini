// web_ui/app.js

const chatEl = document.getElementById("chat");
const inputEl = document.getElementById("question-input");
const sendBtn = document.getElementById("send-btn");
const modeSelect = document.getElementById("mode-select");
const algoSelect = document.getElementById("algorithm-select");
const horizonInput = document.getElementById("horizon-input");

let isSending = false;

/* -----------------------------------------------------------
   UTILITY : APPEND MESSAGE BUBBLE
------------------------------------------------------------ */
function appendMessage(text, role, metaText = "") {
  const wrapper = document.createElement("div");
  wrapper.className = `message ${role}`;

  const bubble = document.createElement("div");
  bubble.className = "message-content";
  bubble.textContent = text;
  wrapper.appendChild(bubble);

  if (metaText) {
    const meta = document.createElement("div");
    meta.className = "meta";
    meta.textContent = metaText;
    wrapper.appendChild(meta);
  }

  chatEl.appendChild(wrapper);
  chatEl.scrollTop = chatEl.scrollHeight;
}

/* -----------------------------------------------------------
   UTILITY : FORECAST GRAPH BUBBLE (Chart.js)
------------------------------------------------------------ */
function appendForecastChartBubble(series, label = "Forecast Penjualan") {
  if (typeof Chart === "undefined") {
    appendMessage("⚠️ Chart.js belum dimuat.", "bot");
    return;
  }

  const wrapper = document.createElement("div");
  wrapper.className = "message bot";

  const bubble = document.createElement("div");
  bubble.className = "message-content";

  const title = document.createElement("div");
  title.textContent = label;
  title.style.fontWeight = "bold";
  title.style.marginBottom = "4px";
  bubble.appendChild(title);

  const canvas = document.createElement("canvas");
  canvas.width = 600;
  canvas.height = 300;
  bubble.appendChild(canvas);

  wrapper.appendChild(bubble);
  chatEl.appendChild(wrapper);
  chatEl.scrollTop = chatEl.scrollHeight;

  const ctx = canvas.getContext("2d");

  new Chart(ctx, {
    type: "line",
    data: {
      labels: series.labels,
      datasets: [
        {
          label: "Forecast",
          data: series.yhat,
          borderColor: "#2c82ff",
          tension: 0.25
        },
        {
          label: "Lower",
          data: series.lower,
          borderColor: "orange",
          borderDash: [5, 5],
          tension: 0.25
        },
        {
          label: "Upper",
          data: series.upper,
          borderColor: "green",
          borderDash: [5, 5],
          tension: 0.25
        }
      ]
    },
    options: {
      responsive: true,
      scales: {
        y: {
          ticks: {
            callback: val => val.toLocaleString("id-ID")
          }
        }
      }
    }
  });
}

function appendForecastTable(series, label = "Forecast Penjualan") {
  const wrapper = document.createElement("div");
  wrapper.className = "message bot";

  const bubble = document.createElement("div");
  bubble.className = "message-content";

  const title = document.createElement("div");
  title.textContent = label + " (angka detail)";
  title.style.fontWeight = "bold";
  title.style.marginBottom = "6px";
  bubble.appendChild(title);

  const table = document.createElement("table");
  table.style.width = "100%";
  table.style.borderCollapse = "collapse";
  table.style.fontSize = "13px";

  table.innerHTML = `
    <tr>
        <th style="text-align:left;">Bulan</th>
        <th style="text-align:right;">yhat</th>
        <th style="text-align:right;">Lower</th>
        <th style="text-align:right;">Upper</th>
    </tr>
  `;

  for (let i = 0; i < series.labels.length; i++) {
    const row = document.createElement("tr");
    row.innerHTML = `
      <td>${series.labels[i]}</td>
      <td style="text-align:right;">${series.yhat[i].toLocaleString("id-ID")}</td>
      <td style="text-align:right;">${series.lower[i].toLocaleString("id-ID")}</td>
      <td style="text-align:right;">${series.upper[i].toLocaleString("id-ID")}</td>
    `;
    table.appendChild(row);
  }

  bubble.appendChild(table);
  wrapper.appendChild(bubble);
  chatEl.appendChild(wrapper);
  chatEl.scrollTop = chatEl.scrollHeight;
}


/* -----------------------------------------------------------
   UTILITY : PARSE PROPHET FORECAST
------------------------------------------------------------ */
function buildSeriesFromProphet(obj) {
  if (!obj || !obj.yhat) return null;

  const dsMap = obj.ds || {};
  const keys = Object.keys(obj.yhat).sort((a, b) => Number(a) - Number(b));

  const labels = [];
  const yVals = [];
  const loVals = [];
  const upVals = [];

  for (const k of keys) {
    const rawTs = dsMap[k];
    let label;

    if (typeof rawTs === "number") {
      const d = new Date(rawTs);
      label = d.toISOString().slice(0, 7);
    } else if (typeof rawTs === "string") {
      label = rawTs.slice(0, 7);
    } else {
      label = String(k);
    }

    labels.push(label);
    yVals.push(Number(obj.yhat[k]));
    loVals.push(Number(obj.yhat_lower[k] ?? NaN));
    upVals.push(Number(obj.yhat_upper[k] ?? NaN));
  }

  return { labels, yhat: yVals, lower: loVals, upper: upVals };
}

/* -----------------------------------------------------------
   TYPING INDICATOR
------------------------------------------------------------ */
let typingEl = null;

function showTyping() {
  if (!typingEl) {
    typingEl = document.createElement("div");
    typingEl.className = "typing";
    typingEl.textContent = "Chatbot sedang memproses...";
    chatEl.appendChild(typingEl);
  }
}

function hideTyping() {
  if (typingEl) {
    typingEl.remove();
    typingEl = null;
  }
}

/* -----------------------------------------------------------
   SEND QUESTION HANDLER
------------------------------------------------------------ */
async function sendQuestion() {
  const question = inputEl.value.trim();
  if (!question || isSending) return;

  const mode = modeSelect.value;

  appendMessage(question, "user");
  inputEl.value = "";
  isSending = true;
  sendBtn.disabled = true;
  showTyping();

  /* --------------------------
     FORECASTING MODE
  ---------------------------*/
  if (mode === "forecasting") {
    let algorithm = algoSelect?.value || "prophet";
    let horizon = parseInt(horizonInput?.value) || 12;

    try {
      const response = await fetch("/api/forecast", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
              question,
              algorithm,
              horizon  // ← ini WAJIB, jangan dihapus
          }),
      });


      const data = await response.json();
      hideTyping();
      isSending = false;
      sendBtn.disabled = false;

      if (!response.ok || !data.ok) {
        appendMessage("❌ Error forecasting: " + data.error, "bot");
        return;
      }

      appendMessage(
        data.format_text || data.answer || "Forecast selesai.",
        "bot",
        `Forecast (${algorithm}, ${horizon} bulan) untuk ${data.filter_used} • ${data.response_time}s`
      );

      if (data.forecast) {
          const forecast = data.forecast;

          // Jika forecast grouped (misal per brand)
          if (typeof forecast === "object" && !Array.isArray(forecast) && !forecast.yhat) {
              for (const group in forecast) {
                  const series = buildSeriesFromProphet(forecast);
                  if (series) {
                      appendForecastChartBubble(series, "Forecast Penjualan");
                      appendForecastTable(series, "Forecast Penjualan");
                  }
              }
          } 
          // Forecast tunggal
          else {
              const series = buildSeriesFromProphet(forecast);
              if (series) {
                  appendForecastChartBubble(series, "Forecast Penjualan");
                  appendForecastTable(series, "Forecast Penjualan");
              }
          }
      }


      return;
    } catch (err) {
      hideTyping();
      isSending = false;
      sendBtn.disabled = false;
      appendMessage("❌ Forecast error: " + err.message, "bot");
      return;
    }
  }

  /* --------------------------
     OTHER MODES (AUTO / SQL / DATA MINING)
  ---------------------------*/
  try {
    const response = await fetch("/api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, mode }),
    });

    const data = await response.json();
    hideTyping();
    isSending = false;
    sendBtn.disabled = false;

    if (!response.ok || !data.ok) {
      appendMessage("❌ " + (data.error || "Unknown error"), "bot");
      return;
    }

    appendMessage(
      data.answer || "(Jawaban kosong)",
      "bot",
      `Mode: ${data.mode} | Response Time: ${data.response_time}s`
    );
  } catch (err) {
    hideTyping();
    isSending = false;
    sendBtn.disabled = false;
    appendMessage("❌ Network error: " + err.message, "bot");
  }
}

/* -----------------------------------------------------------
   LOAD CUSTOMERS FOR HISTORY & RECOM
------------------------------------------------------------ */
async function loadCustomers() {
  const res = await fetch("/api/customers");
  const customers = await res.json();

  const select = document.getElementById("customer-select");

  customers.forEach(c => {
    const opt = document.createElement("option");
    opt.value = c.customer_id;
    opt.textContent = c.fullname;
    select.appendChild(opt);
  });
}

loadCustomers();

/* -----------------------------------------------------------
   FUNGSI: Load History Belanja
------------------------------------------------------------ */
async function loadHistory() {
  const id = document.getElementById("customer-select").value;
  const out = document.getElementById("insight-output");

  if (!id) {
    out.textContent = "Pilih customer dulu!";
    return;
  }

  out.textContent = "Memuat history belanja...";

  try {
    const res = await fetch(`/api/customer-history/${id}`);
    const data = await res.json();

    out.textContent =
      "=== HISTORY BELANJA ===\n" + JSON.stringify(data, null, 2);
  } catch (err) {
    out.textContent = "❌ Error: " + err.message;
  }
}

/* -----------------------------------------------------------
   TOMBOL: HISTORY BELANJA
------------------------------------------------------------ */
document
  .getElementById("btn-history")
  .addEventListener("click", loadHistory);


/* -----------------------------------------------------------
   FUNGSI: Load Rekomendasi Produk (MBA)
------------------------------------------------------------ */
async function loadRecommendations() {
  const id = document.getElementById("customer-select").value;
  const out = document.getElementById("insight-output");

  if (!id) {
    out.textContent = "Pilih customer terlebih dahulu!";
    return;
  }

  out.textContent = "Memuat rekomendasi produk (MBA)...";

  try {
    const res = await fetch(`/api/recommendations/mba/${id}`);
    const data = await res.json();

    if (!Array.isArray(data) || data.length === 0) {
      out.textContent = "Belum ada rekomendasi produk.";
      return;
    }

    let text = "=== REKOMENDASI PRODUK (MBA) ===\n";
    text += "Berdasarkan pola barang yang sering dibeli bersamaan.\n\n";

    data.forEach((item, idx) => {
      const confPct = (item.confidence * 100).toFixed(1);
      text += `${idx + 1}. ${item.product_label} (dibeli bersama "${item.from_label}", confidence ${confPct}%, lift ${item.lift.toFixed(2)}, transaksi: ${item.cooccurrence})\n`;
    });

    out.textContent = text;
  } catch (err) {
    out.textContent = "❌ Error rekomendasi: " + err.message;
  }
}

/* -----------------------------------------------------------
   TOMBOL: REKOMENDASI PRODUK (MBA)
------------------------------------------------------------ */
document
  .getElementById("btn-reco")
  .addEventListener("click", loadRecommendations);


/* -----------------------------------------------------------
   SEND BUTTON & ENTER KEY
------------------------------------------------------------ */
sendBtn.addEventListener("click", sendQuestion);

inputEl.addEventListener("keydown", e => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    sendQuestion();
  }
});

/* -----------------------------------------------------------
   WELCOME MESSAGE
------------------------------------------------------------ */
appendMessage(
  "Hai! Saya Chatbot Gemini MCP.\nSilakan tanya apa saja tentang data penjualan Anda.",
  "bot",
  "Mode Auto (default)"
);
