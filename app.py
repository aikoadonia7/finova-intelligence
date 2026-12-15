import os
import pandas as pd
import plotly.express as px
import streamlit as st
import streamlit.components.v1 as components
from dotenv import load_dotenv

from modules.ai_analyst import generate_executive_commentary, get_available_groq_models
from modules.charts import (
    make_absorption_donut,
    make_budget_vs_actual_bar,
    make_variance_delta_bar,
    make_variance_pct_line,
)
from modules.forecasting_and_xai import compute_explainable_factors, forecast_financial_series
from modules.reporting import build_ai_pdf_report, build_excel_report
from modules.risk_and_anomaly import detect_budget_anomalies, evaluate_financial_risk
from modules.simulator import run_budget_simulation
from modules.variance_engine import (
    calculate_summary,
    compute_variance_df,
    filter_variance_df,
    load_uploaded_dataset,
)

load_dotenv()
GROQ_API_KEY = os.getenv("GROQ_API_KEY") or st.secrets.get("GROQ_API_KEY", "")
WATERMARK_TEXT = "Akutansi Keuangan Publik • Aiko Adonia & Rika Afriant"

st.set_page_config(
    page_title="FINOVA INTELLIGENCE | Financial Variance & AI Suite",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)


def load_css(path: str = "assets/styles.css") -> None:
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            st.markdown(f"<style>{f.read()}</style>", unsafe_allow_html=True)


def bind_refresh_shortcut() -> None:
    """Mendengarkan tombol 'R' pada keyboard untuk me-refresh halaman (aman saat mengetik di input)."""
    components.html(
        """
        <script>
        const doc = window.parent.document;
        if (!doc._finovaRefreshBound) {
            doc._finovaRefreshBound = true;
            doc.addEventListener('keydown', function(e) {
                const tag = e.target.tagName.toLowerCase();
                const isEditable = tag === 'input' || tag === 'textarea' || tag === 'select' || e.target.isContentEditable;
                if (!isEditable && !e.ctrlKey && !e.metaKey && !e.altKey && (e.key === 'r' || e.key === 'R')) {
                    e.preventDefault();
                    window.parent.location.reload();
                }
            });
        }
        </script>
        """,
        height=0,
        width=0,
    )


@st.dialog("🤖 Panduan Penggunaan Ai Finova")
def show_copilot_guide_dialog(watermark: str) -> None:
    st.markdown(
        f"""
        **Ai Finova** membantu merangkum kondisi anggaran, risiko, anomali, dan rekomendasi berdasarkan data aktif **FINOVA INTELLIGENCE**.

        **Cara Menggunakan:**
1. Pastikan **Pemetaan Kolom** & **Filter** di *sidebar* kiri sudah sesuai dengan dataset aktif.
2. Pilih **Bahasa Analisis** (*Bahasa Indonesia* atau *English*).
3. Isi **Fokus Pertanyaan Tambahan** (opsional), misalnya:
  - *"Fokus pada akun dengan varians terbesar dan risiko defisit."*
  - *"Susun rencana efisiensi 15% untuk periode berikutnya."*
4. Klik **✨ Generate Executive AI Commentary**, lalu unduh hasilnya dalam format **PDF** bila diperlukan.

        > **Catatan:** Ai Finova merujuk pada metrik, skor risiko, dan sinyal anomali yang dihitung sistem sebagai bahan pertimbangan keputusan.

        *FINOVA INTELLIGENCE • {watermark}*
        """
    )
    if st.button("Mengerti, Tutup Panduan", type="primary"):
        st.rerun()


load_css()
bind_refresh_shortcut()

st.session_state.setdefault("ai_commentary", None)
st.session_state.setdefault("active_upload", None)
st.session_state.setdefault("last_side_id", None)
st.session_state.setdefault("last_center_id", None)
st.session_state.setdefault("copilot_toast_shown", False)

st.markdown(
    f"""
    <div class="ui-header-card">
        <div class="ui-brand-row">
            <div class="ui-icon-box">F</div>
            <div>
                <h1 class="ui-title">FINOVA INTELLIGENCE</h1>
                <p class="ui-date-sub">AI-Powered Financial Intelligence & Predictive Analytics Suite • <b>{WATERMARK_TEXT}</b></p>
            </div>
        </div>
        <div style="display:flex; align-items:center; gap:0.65rem; flex-wrap:wrap;">
            <span class="ui-pill-live"><span class="live-dot"></span> 8 MODULES ACTIVE</span>
            <span class="ui-pill-dark">✦ {WATERMARK_TEXT}</span>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

if not GROQ_API_KEY:
    st.error("API Key is missing! Set GROQ_API_KEY in a .env file or Streamlit Secrets.")
    st.stop()

st.sidebar.markdown("### 🎛️ Control Panel")
side_file = st.sidebar.file_uploader("Upload Dataset (.xlsx / .csv)", type=["xlsx", "csv"], key="side_drop")

center_file = None
if st.session_state.active_upload is None and side_file is None:
    with st.container(border=True):
        st.markdown(
            """
            <div style="text-align:center; padding: 0.75rem 1rem 0.25rem 1rem;">
                <div style="font-size: 2rem; margin-bottom: 0.25rem;">📥</div>
                <h3 style="margin:0; color:#0F172A; font-weight:800;">Silakan Upload Dataset Keuangan (.xlsx / .csv)</h3>
                <p style="color:#475569; max-width:640px; margin: 0.35rem auto 0.5rem auto; font-size:0.9rem;">
                    Drop file langsung di area di bawah ini atau lewat <b>Control Panel</b> di sebelah kiri—keduanya otomatis tersinkron.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        center_file = st.file_uploader(
            "Drop atau pilih file .xlsx / .csv di sini",
            type=["xlsx", "csv"],
            key="center_drop",
            label_visibility="collapsed",
        )

if side_file is not None and side_file.file_id != st.session_state.last_side_id:
    st.session_state.active_upload = side_file
    st.session_state.last_side_id = side_file.file_id
elif center_file is not None and center_file.file_id != st.session_state.last_center_id:
    st.session_state.active_upload = center_file
    st.session_state.last_center_id = center_file.file_id
elif side_file is not None:
    st.session_state.active_upload = side_file
elif center_file is not None:
    st.session_state.active_upload = center_file

uploaded_file = st.session_state.active_upload

if uploaded_file is None:
    st.markdown(
        f'<div class="ui-footer">FINOVA INTELLIGENCE • Created by <strong>{WATERMARK_TEXT}</strong> • Tekan <b>[R]</b> untuk Refresh Halaman</div>',
        unsafe_allow_html=True,
    )
    st.stop()

st.sidebar.success(f"File Aktif: {uploaded_file.name}")
if st.sidebar.button("🔄 Ganti / Reset File"):
    st.session_state.active_upload = None
    st.session_state.last_side_id = None
    st.session_state.last_center_id = None
    st.rerun()

try:
    sheet = (
        st.sidebar.selectbox("Pilih Sheet Excel", pd.ExcelFile(uploaded_file).sheet_names)
        if uploaded_file.name.lower().endswith(".xlsx")
        else None
    )
    raw_df, active_source_label = load_uploaded_dataset(uploaded_file, sheet)
except Exception as e:
    st.error(f"Gagal membaca file: {e}")
    st.stop()

if raw_df.empty or len(raw_df.columns) < 3:
    st.error("File kosong atau memiliki kurang dari 3 kolom.")
    st.stop()

cols = list(raw_df.columns)
cat_idx = next((i for i, c in enumerate(cols) if str(c).strip().lower() in {"category", "kategori", "akun", "account"}), 0)
bud_idx = next((i for i, c in enumerate(cols) if str(c).strip().lower() in {"budget", "anggaran", "plan"}), min(1, len(cols) - 1))
act_idx = next((i for i, c in enumerate(cols) if str(c).strip().lower() in {"actual", "realisasi", "real"}), min(2, len(cols) - 1))

st.sidebar.divider()
st.sidebar.markdown("### 🗂️ Pemetaan Kolom")
cat_col = st.sidebar.selectbox("Kolom Kategori / Akun", cols, index=cat_idx)
budget_col = st.sidebar.selectbox("Kolom Budget", cols, index=bud_idx)
actual_col = st.sidebar.selectbox("Kolom Actual", cols, index=act_idx)

st.sidebar.divider()
st.sidebar.markdown("### 🔍 Filter & Parameter")
selected_statuses = st.sidebar.multiselect(
    "Status Varians",
    ["Over Budget", "Under Budget", "On Budget"],
    default=["Over Budget", "Under Budget", "On Budget"],
)
search_query = st.sidebar.text_input("Cari Kategori", "")
threshold_pct = st.sidebar.slider("Ambang Batas Varians (%)", min_value=5.0, max_value=50.0, value=10.0, step=1.0)
anomaly_algo = st.sidebar.selectbox(
    "Algoritma Deteksi Anomali",
    ["Isolation Forest", "Local Outlier Factor (LOF)", "DBSCAN"],
    index=0,
)
contamination = st.sidebar.slider("Sensitivitas Anomali", min_value=0.05, max_value=0.30, value=0.15, step=0.01)

df = compute_variance_df(raw_df, cat_col, budget_col, actual_col, threshold_pct)
if df.empty:
    st.warning("Tidak ada baris data valid setelah pembersihan kategori.")
    st.stop()

filtered_df = filter_variance_df(df, selected_statuses, search_query)
summary = calculate_summary(filtered_df)
anomaly_df = detect_budget_anomalies(filtered_df, contamination=contamination, algorithm=anomaly_algo)
risk_info = evaluate_financial_risk(summary, anomaly_df)
forecast_df, forecast_meta = forecast_financial_series(filtered_df, periods=3)
xai_df = compute_explainable_factors(filtered_df)

health_score = max(0, min(100, 100 - int(risk_info["score"] * 0.7)))

tab_dash, tab_risk_anom, tab_fc_xai, tab_sim_rep, tab_copilot = st.tabs([
    "🏠 Financial Dashboard",
    "🛡️ Risk & Anomaly Detection",
    "📈 Forecasting & XAI",
    "🎛️ Simulator & Reports",
    "🤖 Ai Finova",
])

with tab_dash:
    st.caption(
        f"Sumber Data: **{active_source_label}** • Ditampilkan: **{len(filtered_df)}/{len(df)}** kategori • "
        f"Health Score: **{health_score}/100** • Risk Score: **{risk_info['score']}/100 ({risk_info['level']})**"
    )
    if filtered_df.empty:
        st.info("Tidak ada data sesuai filter aktif.")
    else:
        c1, c2, c3 = st.columns(3)
        badge_cls = "badge-rose" if summary["total_variance"] > 0 else "badge-mint"
        c1.markdown(
            f"""<div class="mod-card"><div style="display:flex;justify-content:space-between;"><span class="mod-label">Total Budget</span><span class="badge-mint">{len(filtered_df)} Akun</span></div><div class="mod-num">{summary['total_budget']:,.2f}</div><div style="margin-top:0.45rem;font-size:0.82rem;color:#475569;">Rasio Serapan: <b style="color:#0F766E;">{summary['absorption_rate']:.1f}%</b></div></div>""",
            unsafe_allow_html=True,
        )
        c2.markdown(
            f"""<div class="mod-card"><div style="display:flex;justify-content:space-between;"><span class="mod-label">Total Actual & Variance</span><span class="{badge_cls}">{summary['total_var_pct']:+.2f}%</span></div><div class="mod-num">{summary['total_actual']:,.2f}</div><div style="margin-top:0.45rem;font-size:0.82rem;color:#475569;">Selisih: <b style="color:#0F172A;">{summary['total_variance']:+,.2f}</b></div></div>""",
            unsafe_allow_html=True,
        )
        c3.markdown(
            f"""<div class="mod-card"><div style="display:flex;justify-content:space-between;"><span class="mod-label">Health & Risk</span><span class="badge-amber">Health {health_score}/100</span></div><div class="mod-num">{len(summary['over_df'])} <span style="font-size:0.95rem;font-weight:600;color:#475569;">Over Budget</span></div><div style="margin-top:0.45rem;font-size:0.82rem;color:#475569;">Risk: <b>{risk_info['level']} ({risk_info['score']})</b> • Anomali: <b>{risk_info['anomaly_count']}</b></div></div>""",
            unsafe_allow_html=True,
        )

        st.markdown("<div style='height: 14px;'></div>", unsafe_allow_html=True)
        m1, m2, m3 = st.columns([1.15, 1.15, 1.7])
        top_row = summary["over_df"].iloc[0] if not summary["over_df"].empty else None
        top_name = top_row["Category"] if top_row is not None else "Semua Terkendali"
        top_var = float(top_row["Variance"]) if top_row is not None else 0.0

        with m1:
            st.markdown(
                f"""<div class="forest-hero-card"><div style="font-size:0.74rem;font-weight:700;letter-spacing:0.06em;opacity:0.9;">FINOVA PRIORITY FOCUS</div><div style="font-size:1.2rem;font-weight:800;margin-top:0.4rem;line-height:1.28;">Pantau varians & kendalikan anggaran secara presisi.</div><div style="background:rgba(255,255,255,0.14);border-radius:12px;padding:0.75rem 0.85rem;margin-top:0.9rem;"><div style="font-size:0.75rem;opacity:0.9;">Deviasi Tertinggi</div><div style="font-size:1.1rem;font-weight:800;margin-top:0.15rem;">{top_name}</div><div style="font-size:0.84rem;color:#A7F3D0;font-weight:700;">{top_var:+,.2f}</div></div></div>""",
                unsafe_allow_html=True,
            )
        with m2:
            with st.container(border=True):
                st.markdown('<div class="mod-label">PROPORSI SERAPAN ANGGARAN</div>', unsafe_allow_html=True)
                st.plotly_chart(make_absorption_donut(summary["absorption_rate"]), use_container_width=True, config={"displayModeBar": False})
        with m3:
            with st.container(border=True):
                st.markdown('<div class="mod-label">BUDGET VS ACTUAL PER KATEGORI</div>', unsafe_allow_html=True)
                st.plotly_chart(make_budget_vs_actual_bar(filtered_df), use_container_width=True, config={"displayModeBar": False})

        st.markdown("<div style='height: 14px;'></div>", unsafe_allow_html=True)
        b1, b2 = st.columns(2)
        with b1:
            with st.container(border=True):
                st.markdown('<div class="mod-label">VARIANS NOMINAL PER KATEGORI</div>', unsafe_allow_html=True)
                st.plotly_chart(make_variance_delta_bar(filtered_df), use_container_width=True, config={"displayModeBar": False})
        with b2:
            with st.container(border=True):
                st.markdown('<div class="mod-label">PERSENTASE VARIANS (%) VS THRESHOLD</div>', unsafe_allow_html=True)
                st.plotly_chart(make_variance_pct_line(filtered_df, threshold_pct), use_container_width=True, config={"displayModeBar": False})

        st.markdown("<div style='height: 14px;'></div>", unsafe_allow_html=True)
        st.subheader("Variance Ledger")
        display_df = filtered_df[["Category", "Budget", "Actual", "Variance", "Variance_Pct", "Status", "Alert"]].copy()
        st.dataframe(
            display_df.style.format({"Budget": "{:,.2f}", "Actual": "{:,.2f}", "Variance": "{:+,.2f}", "Variance_Pct": "{:+.2f}%"}),
            use_container_width=True,
            hide_index=True,
        )

with tab_risk_anom:
    st.subheader("Financial Risk Intelligence & Advanced Anomaly Detection")
    st.caption("Deteksi anomali (Isolation Forest / LOF / DBSCAN) merupakan sinyal pemeriksaan awal, bukan bukti kecurangan.")
    r1, r2, r3 = st.columns(3)
    r1.metric("Risk Score", f"{risk_info['score']}/100", risk_info["level"])
    r2.metric("Anomaly Signals", f"{risk_info['anomaly_count']}", anomaly_algo)
    r3.metric("Over Budget Items", f"{len(summary.get('over_df', []))}")

    for reason in risk_info["reasons"]:
        st.write(f"- {reason}")

    if not anomaly_df.empty:
        st.dataframe(
            anomaly_df[["Category", "Budget", "Actual", "Variance", "Variance_Pct", "Status", "Detector", "Anomaly_Flag", "Anomaly_Score"]].style.format(
                {"Budget": "{:,.2f}", "Actual": "{:,.2f}", "Variance": "{:+,.2f}", "Variance_Pct": "{:+.2f}%"}
            ),
            use_container_width=True,
            hide_index=True,
        )

with tab_fc_xai:
    st.subheader("AI Financial Forecasting & Explainable AI (XAI)")
    st.caption(f"Metode Forecasting: **{forecast_meta['method']}** — {forecast_meta['note']}")

    f_col, x_col = st.columns(2)
    with f_col:
        st.markdown("#### Proyeksi Periode Berikutnya")
        if not forecast_df.empty:
            st.dataframe(forecast_df.style.format({"Forecast_Value": "{:,.2f}"}), use_container_width=True, hide_index=True)
            st.plotly_chart(
                px.bar(forecast_df, x="Label", y="Forecast_Value", title="Proyeksi Nilai Keuangan"),
                use_container_width=True,
                config={"displayModeBar": False},
            )
    with x_col:
        st.markdown("#### Faktor Kontribusi Utama (Explainable AI)")
        if not xai_df.empty:
            st.dataframe(xai_df.style.format({"Importance": "{:.2%}"}), use_container_width=True, hide_index=True)
            st.plotly_chart(
                px.bar(xai_df, x="Importance", y="Feature", orientation="h", title="Bobot Kontribusi Fitur"),
                use_container_width=True,
                config={"displayModeBar": False},
            )

with tab_sim_rep:
    st.subheader("Financial Scenario Simulator & Automated Financial Reporting")
    if filtered_df.empty:
        st.info("Tidak ada data untuk disimulasikan atau diekspor.")
        sim_df = pd.DataFrame()
    else:
        s_col1, s_col2 = st.columns(2)
        budget_adj = s_col1.slider("Penyesuaian Budget (%)", min_value=-50.0, max_value=50.0, value=0.0, step=5.0)
        actual_adj = s_col2.slider("Penyesuaian Actual / Biaya (%)", min_value=-50.0, max_value=50.0, value=15.0, step=5.0)

        sim_df, sim_metrics = run_budget_simulation(filtered_df, budget_adj, actual_adj)
        m_a, m_b, m_c = st.columns(3)
        m_a.metric("Simulasi Budget", f"{sim_metrics['sim_budget']:,.2f}", f"{budget_adj:+.0f}%")
        m_b.metric("Simulasi Actual", f"{sim_metrics['sim_actual']:,.2f}", f"{actual_adj:+.0f}%")
        m_c.metric("Simulasi Variance", f"{sim_metrics['sim_variance']:+,.2f}", f"{sim_metrics['sim_over_count']} Over Budget")

        st.dataframe(
            sim_df.style.format(
                {
                    "Budget": "{:,.2f}",
                    "Actual": "{:,.2f}",
                    "Sim_Budget": "{:,.2f}",
                    "Sim_Actual": "{:,.2f}",
                    "Sim_Variance": "{:+,.2f}",
                    "Sim_Variance_Pct": "{:+.2f}%",
                }
            ),
            use_container_width=True,
            hide_index=True,
        )

        st.divider()
        st.markdown("#### Automated Financial Reporting (Export)")
        d_col1, d_col2 = st.columns(2)
        excel_bytes = build_excel_report(filtered_df, anomaly_df, forecast_df, xai_df, sim_df, WATERMARK_TEXT)
        d_col1.download_button(
            "📊 Unduh Laporan Lengkap (.XLSX)",
            data=excel_bytes,
            file_name="finova_intelligence_report.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        d_col2.download_button(
            "📄 Unduh Tabel Varians (.CSV)",
            data=filtered_df.to_csv(index=False).encode("utf-8"),
            file_name="finova_variance_report.csv",
            mime="text/csv",
        )

with tab_copilot:
    if not st.session_state.copilot_toast_shown:
        st.toast("Ai Finova siap! Klik 'Panduan Penggunaan' untuk melihat cara pakai.", icon="🤖")
        st.session_state.copilot_toast_shown = True

    head_left, head_right = st.columns([4, 1.2])
    with head_left:
        st.subheader("Ai Finova")
    with head_right:
        if st.button("ℹ️ Panduan Penggunaan", use_container_width=True):
            show_copilot_guide_dialog(WATERMARK_TEXT)

    col_lang, col_prompt = st.columns([1, 2.5])
    report_lang = col_lang.selectbox("Bahasa Analisis", ["Bahasa Indonesia", "English"], index=0)
    custom_prompt = col_prompt.text_input("Fokus Pertanyaan Tambahan (Opsional)", placeholder="Contoh: Fokus pada efisiensi 15% kuartal depan...")

    if st.button("✨ Generate Executive AI Commentary"):
        if filtered_df.empty:
            st.warning("Data kosong. Sesuaikan filter terlebih dahulu.")
        else:
            try:
                models = get_available_groq_models(GROQ_API_KEY)
            except Exception:
                models = []
            selected_model = models[0] if models else "llama-3.1-8b-instant"

            extra_context = (
                f"{custom_prompt.strip()} | Health Score: {health_score}/100, "
                f"Risk Score: {risk_info['score']}/100 ({risk_info['level']}), "
                f"Anomaly Signals ({anomaly_algo}): {risk_info['anomaly_count']}"
            ).strip(" |")
            with st.spinner("Ai Finova sedang menganalisis data keuangan..."):
                try:
                    st.session_state.ai_commentary = generate_executive_commentary(
                        GROQ_API_KEY, selected_model, report_lang, active_source_label, summary, filtered_df, threshold_pct, extra_context
                    )
                except Exception as err:
                    st.error(f"Gagal memanggil Groq API: {err}")

    if st.session_state.ai_commentary:
        st.markdown(st.session_state.ai_commentary)
        pdf_bytes = build_ai_pdf_report(st.session_state.ai_commentary, active_source_label, WATERMARK_TEXT)
        st.download_button(
            "🖨️ Cetak / Unduh Hasil Ai Finova (.PDF)",
            data=pdf_bytes,
            file_name="ai_finova_executive_report.pdf",
            mime="application/pdf",
        )

st.markdown(
    f'<div class="ui-footer">FINOVA INTELLIGENCE • Created by <strong>{WATERMARK_TEXT}</strong> • Tekan <b>[R]</b> untuk Refresh Halaman</div>',
    unsafe_allow_html=True,
)