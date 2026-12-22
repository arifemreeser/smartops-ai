"""SmartOps AI — Streamlit frontend for the existing FastAPI backend.

Design adapted from "Inventory Management Dashboard" by Praveen Kumar C:
https://www.figma.com/community/file/1200315869750662232/inventory-management-dashboard
CC BY 4.0: https://creativecommons.org/licenses/by/4.0/
Changes: SmartOps branding, Turkish UI, real inventory KPIs, CSV upload,
stock charts and AI assistant connected to the existing HTTP API.
"""
import html
import io
import os

import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st

API_URL = os.getenv("SMARTOPS_API_URL", "http://127.0.0.1:8000").rstrip("/")
SAMPLE = "__sample__"
BLUE = "#1570EF"
GREEN = "#12B76A"
AMBER = "#F79009"
RED = "#D92D20"
TEXT = "#383E49"
MUTED = "#667085"
BORDER = "#E4E7EC"
COLUMNS = ["product_id", "product_name", "current_stock", "min_stock"]

st.set_page_config(
    page_title="SmartOps AI",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    :root {color-scheme: light;}
    [data-testid="stAppViewContainer"], .stApp {
        background: #F3F5F8; color: #383E49;
    }
    [data-testid="stHeader"] {background: #F3F5F8;}
    [data-testid="stSidebar"] {
        background: white; border-right: 1px solid #E8EBF0;
    }
    [data-testid="stSidebarContent"] {padding-top: 1.4rem;}
    [data-testid="stSidebar"] [data-testid="stMarkdownContainer"],
    [data-testid="stSidebar"] label, [data-testid="stSidebar"] p {
        color: #475467;
    }
    [data-testid="stSidebar"] [role="radiogroup"] {gap: 5px;}
    [data-testid="stSidebar"] [role="radiogroup"] label {
        border-radius: 7px; padding: 10px 12px; width: 100%;
        font-weight: 500;
    }
    [data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {
        background: #EAF2FF; color: #1570EF;
    }
    [data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) p {
        color:#1570EF; font-weight: 650;
    }
    .block-container {
        max-width: 1500px; padding-top: 2rem; padding-bottom: 2rem;
    }
    h1,h2,h3 {color: #383E49 !important; letter-spacing: -.025em;}
    h1 {font-size: 1.9rem !important; font-weight: 650 !important;}
    h2 {font-size: 1.25rem !important; font-weight: 600 !important;}
    h3 {font-size: 1.05rem !important; font-weight: 600 !important;}
    [data-testid="stVerticalBlockBorderWrapper"] {
        background:#fff; border: 1px solid #EAECF0 !important;
        border-radius: 10px !important;
        box-shadow: 0 1px 2px rgba(16,24,40,.025);
    }
    [data-testid="stMetric"] {
        background: #FFFFFF; border: 1px solid #EAECF0;
        border-radius: 9px; padding: 14px 16px;
    }
    [data-testid="stMetricLabel"] {color:#667085;}
    [data-testid="stMetricValue"] {color:#383E49;}
    .stButton button, .stDownloadButton button {border-radius: 7px;}
    .stButton button[kind="primary"] {
        background: #1570EF; border-color: #1570EF; color: white;
    }
    .brand {display:flex; gap:10px; align-items:center; margin:0 0 20px;}
    .brand-mark {
        background:#1570EF; color:#fff; font-size:23px; font-weight:800;
        width:38px; height:38px; display:flex; align-items:center;
        justify-content:center; border-radius:9px; line-height:1;
    }
    .brand-name {color:#1570EF; font-size:22px; font-weight:750; letter-spacing:-.7px;}
    .brand-sub {font-size:11px; color:#667085; margin-top:0;}
    .section-top {display:flex; flex-wrap:wrap; justify-content:space-between;
        gap:10px; align-items:center; padding: 0 0 11px; border-bottom:1px solid #E4E7EC;
        margin-bottom:18px;}
    .breadcrumb {font-size:13px; color:#667085;}
    .source-pill {font-size:12px; font-weight:600; color:#175CD3;
        background:#EFF8FF; border:1px solid #D1E9FF; border-radius:16px; padding:5px 10px;}
    .summary-stat {padding:0 8px;}
    .summary-icon {width:33px; height:33px; border-radius:8px; display:flex;
        align-items:center; justify-content:center; font-size:17px; font-weight:600;
        margin-bottom:10px;}
    .summary-value {font-size:24px; font-weight:700; color:#383E49; line-height:1.2;}
    .summary-label {font-size:12px; color:#667085; margin-top:4px;}
    .source-note {font-size:11px; color:#98A2B3; line-height:1.5;}
    .small-status {font-size:13px; color:#475467;}
    .stDataFrame {border-radius:8px;}
    </style>
    """,
    unsafe_allow_html=True,
)


class ApiError(Exception):
    pass


def api(method, path, *, timeout=20, **kwargs):
    """Request data from FastAPI; report backend failures without fake data."""
    try:
        response = requests.request(method, f"{API_URL}{path}", timeout=timeout, **kwargs)
    except requests.RequestException as exc:
        raise ApiError("Backend'e ulaşılmıyor. FastAPI sunucusunun 8000 portunda çalıştığını kontrol et.") from exc
    if not response.ok:
        try:
            detail = response.json().get("detail", response.text)
        except ValueError:
            detail = response.text
        raise ApiError(f"API hatası ({response.status_code}): {detail}")
    try:
        return response.json()
    except ValueError as exc:
        raise ApiError("Backend geçerli bir JSON yanıtı döndürmedi.") from exc


def dataset_params():
    dataset = st.session_state.get("source_choice", SAMPLE)
    return {} if dataset == SAMPLE else {"dataset_id": dataset}


def stock_frame(records):
    df = pd.DataFrame(records, columns=COLUMNS)
    for column in ("current_stock", "min_stock"):
        df[column] = pd.to_numeric(df[column], errors="raise").astype(int)
    df["status"] = df.apply(
        lambda row: "Tükendi" if row.current_stock == 0
        else "Kritik" if row.current_stock <= row.min_stock else "Normal", axis=1
    ) if not df.empty else pd.Series(dtype=str)
    return df


def products():
    dataset = st.session_state.get("source_choice", SAMPLE)
    if dataset == SAMPLE:
        return stock_frame(api("GET", "/api/products")["data"])
    # The original products endpoint accepts no dataset_id. Store only the
    # exact CSV preview that was accepted by /api/upload for this session.
    return stock_frame(st.session_state.datasets[dataset]["records"])


def summary():
    return api("GET", "/api/analytics/summary", params=dataset_params())


def pretty_table(df):
    return df.rename(columns={
        "product_id": "Ürün kodu", "product_name": "Ürün adı",
        "current_stock": "Mevcut stok", "min_stock": "Minimum stok",
        "status": "Stok durumu",
    })


def show_table(df, height=None):
    kwargs = {"height": height} if height else {}
    st.dataframe(pretty_table(df), hide_index=True, width="stretch", **kwargs)


def page_header(section, description):
    current = st.session_state.get("source_choice", SAMPLE)
    name = "Proje veri seti" if current == SAMPLE else st.session_state.datasets[current]["filename"]
    st.markdown(
        '<div class="section-top"><span class="breadcrumb">SmartOps AI / '
        + html.escape(section) + '</span><span class="source-pill">'
        + html.escape(name) + '</span></div>',
        unsafe_allow_html=True,
    )
    st.title(section)
    st.caption(description)


def stat(label, value, icon, bg, color):
    st.markdown(
        f'<div class="summary-stat"><div class="summary-icon" style="background:{bg};color:{color}">'
        f'{html.escape(icon)}</div><div class="summary-value">{html.escape(str(value))}</div>'
        f'<div class="summary-label">{html.escape(label)}</div></div>',
        unsafe_allow_html=True,
    )


def stock_chart(df):
    visible = df.sort_values("current_stock", ascending=False).head(12)
    fig = go.Figure()
    fig.add_trace(go.Bar(
        name="Mevcut stok", x=visible.product_name, y=visible.current_stock,
        marker_color=BLUE, hovertemplate="%{x}<br>Mevcut: %{y}<extra></extra>",
    ))
    fig.add_trace(go.Bar(
        name="Minimum stok", x=visible.product_name, y=visible.min_stock,
        marker_color="#A6DCEF", hovertemplate="%{x}<br>Minimum: %{y}<extra></extra>",
    ))
    fig.update_layout(
        barmode="group", bargap=0.24, height=295,
        margin=dict(l=9,r=9,t=12,b=12),
        plot_bgcolor="white", paper_bgcolor="white",
        font=dict(color=MUTED, size=11),
        legend=dict(orientation="h", y=1.10, x=0),
        yaxis=dict(gridcolor="#EAECF0", title="Adet", rangemode="tozero"),
        xaxis=dict(tickangle=-30 if len(visible)>6 else 0),
    )
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    if len(df)>12:
        st.caption("Stok miktarı en yüksek 12 ürün gösteriliyor. Tüm ürünler Stok Analizi ekranında.")


def risk_chart(data):
    values = [
        data["normal_products"],
        max(0, data["critical_products"] - data["out_of_stock"]),
        data["out_of_stock"],
    ]
    fig = go.Figure(go.Pie(
        labels=["Normal", "Kritik", "Tükendi"], values=values,
        hole=.72, textinfo="none", sort=False,
        marker=dict(colors=[GREEN,AMBER,RED]),
        hovertemplate="%{label}: %{value} ürün<extra></extra>",
    ))
    fig.add_annotation(
        text=f'<b>%{data["risk_percentage"]:g}</b><br><span style="font-size:10px">kritik</span>',
        x=.5, y=.5, showarrow=False, font=dict(size=19, color=TEXT)
    )
    fig.update_layout(
        height=295, margin=dict(l=4,r=4,t=10,b=4),
        paper_bgcolor="white", font=dict(color=MUTED,size=11),
        legend=dict(orientation="h",xanchor="center",x=.5,y=-.05),
        showlegend=True
    )
    st.plotly_chart(fig, width="stretch", config={"displayModeBar":False})


def download_table(df, filename):
    st.download_button(
        "CSV olarak indir",
        df.drop(columns=["status"], errors="ignore").to_csv(index=False).encode("utf-8-sig"),
        file_name=filename, mime="text/csv",
    )


if "datasets" not in st.session_state:
    st.session_state.datasets = {}
if "chat_history" not in st.session_state:
    st.session_state.chat_history = {}
if "pending_dataset" in st.session_state:
    st.session_state.source_choice = st.session_state.pop("pending_dataset")

with st.sidebar:
    st.markdown(
        '<div class="brand"><div class="brand-mark">S</div><div>'
        '<div class="brand-name">SmartOps AI</div>'
        '<div class="brand-sub">Inventory & Operations</div></div></div>',
        unsafe_allow_html=True,
    )
    page = st.radio(
        "Menü",
        ["Dashboard", "Stok Analizi", "Veri Yönetimi", "AI Assistant", "Talep Tahmini", "Tedarikçiler"],
        format_func=lambda name: {
            "Dashboard":"▦   Dashboard", "Stok Analizi":"▤   Stok Analizi",
            "Veri Yönetimi":"◫   Veri Yönetimi", "AI Assistant":"✦   AI Assistant",
            "Talep Tahmini":"⌁   Talep Tahmini", "Tedarikçiler":"⇄   Tedarikçiler",
        }[name],
        label_visibility="collapsed",
    )
    st.divider()
    options = [SAMPLE] + list(st.session_state.datasets)
    st.selectbox(
        "Aktif veri seti", options, key="source_choice",
        format_func=lambda value: "Proje veri seti" if value == SAMPLE
        else f'{st.session_state.datasets[value]["filename"]} · {value[:6]}',
    )
    if st.button("Verileri yenile", width="stretch"):
        st.rerun()
    try:
        health = api("GET", "/health", timeout=3)
        if health.get("status") == "healthy":
            st.success("Backend bağlantısı aktif")
        else:
            st.warning("Backend yanıt verdi; durum kontrol edilmeli.")
    except ApiError:
        st.error("Backend bağlantısı yok")
    st.divider()
    st.markdown(
        "Tasarım: [Inventory Management Dashboard](https://www.figma.com/community/file/1200315869750662232/inventory-management-dashboard) — Praveen Kumar C. "
        "[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). SmartOps AI için uyarlanmıştır."
    )

if page == "Dashboard":
    page_header("Dashboard", "Stok performansı ve güncel operasyon özeti")
    try:
        data, df = summary(), products()
        left, right = st.columns([2.25, 1])
        with left:
            with st.container(border=True):
                st.subheader("Stok Genel Bakış")
                cols = st.columns(4)
                with cols[0]:
                    stat("Ürün çeşidi", data["total_products"], "▤", "#EAF2FF", BLUE)
                with cols[1]:
                    stat("Toplam stok", data["total_stock"], "▦", "#E8F9F1", GREEN)
                with cols[2]:
                    stat("Kritik ürün", data["critical_products"], "!", "#FFF4E5", AMBER)
                with cols[3]:
                    stat("Tükenen ürün", data["out_of_stock"], "×", "#FEEDEB", RED)
        with right:
            with st.container(border=True):
                st.subheader("Envanter Özeti")
                a,b=st.columns(2)
                with a:
                    stat("Normal ürün", data["normal_products"], "✓", "#E8F9F1", GREEN)
                with b:
                    stat("Kritik oranı", f'%{data["risk_percentage"]:g}', "%", "#FFF4E5", AMBER)
        left, right = st.columns([2.25, 1])
        with left:
            with st.container(border=True):
                st.subheader("Ürün Bazında Stok")
                stock_chart(df)
        with right:
            with st.container(border=True):
                st.subheader("Stok Durumu")
                risk_chart(data)
        with st.container(border=True):
            st.subheader("Kritik Stok Listesi")
            risks = stock_frame(data["critical_details"])
            if risks.empty:
                st.success("Kritik stok bulunmuyor.")
            else:
                show_table(risks)
                download_table(risks, "kritik_stoklar.csv")
    except (ApiError, KeyError, ValueError) as exc:
        st.error(str(exc))

elif page == "Stok Analizi":
    page_header("Stok Analizi", "Ürünlerini ara, stok durumuna göre filtrele ve sonuçları dışa aktar.")
    try:
        df = products()
        with st.container(border=True):
            st.subheader("Ürünler")
            a,b=st.columns([2,1])
            with a:
                search = st.text_input("Ürün ara", placeholder="Ürün adı veya kodu")
            with b:
                selected = st.selectbox("Stok durumu", ["Tümü", "Normal", "Kritik", "Tükendi"])
            filtered = df
            if search.strip():
                mask = filtered["product_name"].astype(str).str.contains(search.strip(),case=False,regex=False) | filtered["product_id"].astype(str).str.contains(search.strip(),case=False,regex=False)
                filtered = filtered[mask]
            if selected != "Tümü":
                filtered = filtered[filtered.status == selected]
            st.caption(f"{len(filtered)} / {len(df)} ürün")
            show_table(filtered)
            download_table(filtered, "stok_analizi.csv")
        with st.container(border=True):
            st.subheader("Mevcut Stok / Minimum Stok")
            if filtered.empty:
                st.info("Bu filtreye uyan ürün yok.")
            else:
                stock_chart(filtered)
    except (ApiError, KeyError, ValueError) as exc:
        st.error(str(exc))

elif page == "Veri Yönetimi":
    page_header("Veri Yönetimi", "CSV dosyanı yükle ve analizlerde kullanılacak veri setini seç.")
    with st.container(border=True):
        st.subheader("Stok verisi yükle")
        st.caption("Gerekli sütunlar: product_id, product_name, current_stock, min_stock. UTF-8, virgülle ayrılmış CSV, en fazla 5 MB.")
        st.download_button(
            "Örnek CSV şablonu",
            "product_id,product_name,current_stock,min_stock\nT01,Laptop,2,10\nT02,Tablet,50,5\n".encode("utf-8"),
            file_name="ornek_stok.csv", mime="text/csv",
        )
        uploaded=st.file_uploader("Stok CSV dosyası", type=["csv"])
        if st.button("Yükle ve aktif et", type="primary", disabled=uploaded is None):
            if uploaded is not None:
                try:
                    raw=uploaded.getvalue()
                    if not raw or len(raw)>5*1024*1024:
                        raise ValueError("CSV boş olmamalı ve 5 MB sınırını aşmamalı.")
                    # Parse before posting so the accepted data can also be previewed.
                    df=pd.read_csv(io.BytesIO(raw),encoding="utf-8-sig",dtype={"product_id":str,"product_name":str},keep_default_na=False)
                    records=df[COLUMNS].to_dict("records")
                    for record in records:
                        record["product_id"]=str(record["product_id"]).strip()
                        record["product_name"]=str(record["product_name"]).strip()
                    stock_frame(records)
                    with st.spinner("Dosya doğrulanıyor..."):
                        result=api("POST","/api/upload",files={"file":(uploaded.name,raw,"text/csv")},timeout=30)
                    did=result["dataset_id"]
                    st.session_state.datasets[did]={"filename":result["filename"],"records":records,"product_count":result["product_count"]}
                    st.session_state.pending_dataset=did
                    st.session_state.upload_notice=f'{result["filename"]}: {result["product_count"]} ürün, {result["critical_stock_count"]} kritik ürün.'
                    st.rerun()
                except (ApiError, ValueError, KeyError, pd.errors.ParserError) as exc:
                    st.error(f"Yükleme tamamlanamadı: {exc}")
        notice=st.session_state.pop("upload_notice",None)
        if notice:
            st.success(notice)
    with st.container(border=True):
        st.subheader("Aktif veri önizlemesi")
        try:
            show_table(products())
        except (ApiError, ValueError, KeyError) as exc:
            st.error(str(exc))
        st.caption("Yüklediğin veri setleri bu Streamlit oturumu boyunca seçilebilir.")

elif page == "AI Assistant":
    page_header("AI Assistant", "Aktif veri setin hakkında doğal dilde soru sor.")
    current=st.session_state.get("source_choice", SAMPLE)
    messages=st.session_state.chat_history.setdefault(current,[])
    with st.container(border=True):
        st.caption("Stoklar seçili dosyadan, satışlar proje veri setinden (Mart–Kasım 2026) gelir. Örnek soru • Önümüzdeki 30 günde hangi ürünlerin stokları tükenebilir?")
        demo=st.toggle("Demo modu (LLM olmadan)", value=False)
        if st.button("Bu veri setinin sohbetini temizle"):
            messages.clear()
            st.rerun()
        for item in messages:
            with st.chat_message(item["role"]):
                # Markdown tek satır sonunu boşluk sayar; her satır ayrı görünsün diye sert satır sonu.
                st.markdown(item["text"].replace("\n", "  \n"))
                if item.get("agents"):
                    st.caption(" → ".join(item["agents"]))
                if item.get("tool"):
                    st.caption(f'Kullanılan araç: {item["tool"]}')
                if item.get("data"):
                    rows=item["data"]
                    if all(isinstance(r,dict) and all(k in r for k in COLUMNS) for r in rows):
                        show_table(stock_frame(rows))
                    else:
                        st.dataframe(rows,hide_index=True)
        question=st.chat_input("Örneğin: Hangi ürünlerin stoğu kritik?")
        if question and question.strip():
            messages.append({"role":"user","text":question.strip()})
            payload={"message":question.strip(),"demo":demo,**dataset_params()}
            try:
                with st.spinner("Agent analiz ediyor..."):
                    result=api("POST","/api/chat",json=payload,timeout=180)
                messages.append({"role":"assistant","text":result.get("answer","Yanıt alınamadı."),"tool":result.get("tool"),"agents":result.get("agents"),"data":result.get("data",[])})
            except ApiError as exc:
                messages.append({"role":"assistant","text":str(exc)})
            st.rerun()

elif page == "Talep Tahmini":
    page_header("Talep Tahmini", "Aralık 2026 tahmini • 30 günlük ay ve %20 güvenlik payı")
    try:
        report=api("GET","/api/analytics/forecast",params=dataset_params())
        rows=report["data"]
        st.caption("Proje veri setinin stokları kullanılıyor." if not dataset_params() else "Yüklenen stoklarla eşleşen ürünler gösteriliyor.")
        if not rows:
            st.warning(report["answer"])
        else:
            frame=pd.DataFrame(rows)
            a,b,c=st.columns(3)
            a.metric("Eşleşen ürün",len(frame))
            b.metric("30 gün içinde tükenen",(frame.days_left<=30).sum().item())
            c.metric("Sipariş önerilen",(frame.recommended_order_qty>0).sum().item())
            if st.checkbox("Yalnızca sipariş önerilenler"):
                frame=frame[frame.recommended_order_qty>0]
            names={"stock_code":"Kod","description":"Ürün","current_stock":"Stok","forecast_next_month_qty":"Talep","days_left":"Kalan gün","recommended_order_qty":"Sipariş önerisi"}
            st.dataframe(frame[list(names)].rename(columns=names),hide_index=True)
            st.caption(" → ".join(report["agents"]))
            if "Hesap dışı" in report["answer"]:
                st.warning(report["answer"].splitlines()[-1])
    except ApiError as exc:
        st.error(str(exc))

elif page == "Tedarikçiler":
    page_header("Tedarikçiler", "Proje veri seti • tedarik süresi ve son 6 ay zamanında teslim oranı")
    try:
        report=api("GET","/api/suppliers")
        frame=pd.DataFrame(report["data"])
        if dataset_params():
            st.caption("Tedarikçi bilgisi yalnızca proje veri setinde var; yüklenen stok dosyalarında tedarikçi sütunu yok.")
        a,b,c=st.columns(3)
        a.metric("Tedarikçi",len(frame))
        b.metric("Kritik ürünü olan tedarikçi",(frame.critical_products>0).sum().item())
        c.metric("Gecikmiş parça",int(frame.pieces_past_due.sum()))
        frame["on_time_rate"]=frame.on_time_rate.map(lambda v: "—" if pd.isna(v) else f"%{v:.1f}")
        names={"supplier_id":"Kod","supplier_name":"Tedarikçi","product_count":"Ürün","critical_products":"Kritik ürün",
               "avg_lead_time_weeks":"Ort. tedarik süresi (hafta)","on_time_rate":"Zamanında teslim","pieces_past_due":"Gecikmiş parça"}
        st.dataframe(frame[list(names)].rename(columns=names),hide_index=True)
        st.caption("Zamanında teslim boşsa tedarikçinin performans geçmişi yoktur. Kaynak: data/suppliers.csv")
    except ApiError as exc:
        st.error(str(exc))
