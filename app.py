import streamlit as st
import pandas as pd
import numpy as np
import json
import math
import os
import io
from datetime import datetime

st.set_page_config(
    page_title="サテライト設計シミュレーター",
    page_icon="♠",
    layout="wide",
)

PATTERNS_DIR = os.path.join(os.path.dirname(__file__), "patterns")
os.makedirs(PATTERNS_DIR, exist_ok=True)

# ---------------------------------------------------------------------------
# Default values
# ---------------------------------------------------------------------------
DEFAULT_PRIZE = [3, 3, 3, 3, 3, 3, 0, 0, 0, 0]
DEFAULT_TICKET_COST = 12000
DEFAULT_TIERS = [
    {"name": "早割り①", "price": 5000, "ratio": 20},
    {"name": "早割り②", "price": 7000, "ratio": 20},
    {"name": "女・学", "price": 6000, "ratio": 15},
    {"name": "定価", "price": 10000, "ratio": 45},
]
DEFAULT_LABOR = 40000
DEFAULT_FIXED = 20000

ENTRY_RANGE = list(range(10, 60, 5))
PRICE_RANGE = list(range(2000, 16000, 1000))


def load_pattern(name: str) -> dict | None:
    path = os.path.join(PATTERNS_DIR, f"{name}.json")
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return None


def save_pattern(name: str, data: dict):
    path = os.path.join(PATTERNS_DIR, f"{name}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def list_patterns() -> list[str]:
    if not os.path.exists(PATTERNS_DIR):
        return []
    return sorted(
        f.replace(".json", "")
        for f in os.listdir(PATTERNS_DIR)
        if f.endswith(".json")
    )


def collect_state() -> dict:
    """Collect current sidebar inputs into a serialisable dict."""
    return {
        "tournament_name": st.session_state.get("tournament_name", "JOPT"),
        "prize": [st.session_state.get(f"prize_{i}", DEFAULT_PRIZE[i]) for i in range(10)],
        "ticket_cost": st.session_state.get("ticket_cost", DEFAULT_TICKET_COST),
        "tiers": st.session_state.get("tiers", DEFAULT_TIERS),
        "labor_cost": st.session_state.get("labor_cost", DEFAULT_LABOR),
        "fixed_cost": st.session_state.get("fixed_cost", DEFAULT_FIXED),
    }


def apply_pattern(data: dict):
    """Push loaded pattern values into session_state."""
    st.session_state["tournament_name"] = data.get("tournament_name", "JOPT")
    for i, v in enumerate(data.get("prize", DEFAULT_PRIZE)):
        st.session_state[f"prize_{i}"] = v
    st.session_state["ticket_cost"] = data.get("ticket_cost", DEFAULT_TICKET_COST)
    st.session_state["tiers"] = data.get("tiers", DEFAULT_TIERS)
    st.session_state["labor_cost"] = data.get("labor_cost", DEFAULT_LABOR)
    st.session_state["fixed_cost"] = data.get("fixed_cost", DEFAULT_FIXED)


def profit_color(profit: float, abs_max: float) -> str:
    """Return CSS background-color based on profit value."""
    if abs_max == 0:
        return "background-color: rgb(255,255,255)"
    ratio = profit / abs_max  # -1 to +1
    ratio = max(-1.0, min(1.0, ratio))
    if ratio < 0:
        # red(220,53,69) -> white(255,255,255)
        t = 1 + ratio  # 0 (deep red) to 1 (white)
        r = int(220 + (255 - 220) * t)
        g = int(53 + (255 - 53) * t)
        b = int(69 + (255 - 69) * t)
    else:
        # white(255,255,255) -> green(40,167,69)
        t = ratio  # 0 (white) to 1 (deep green)
        r = int(255 + (40 - 255) * t)
        g = int(255 + (167 - 255) * t)
        b = int(255 + (69 - 255) * t)
    return f"background-color: rgb({r},{g},{b})"


def format_yen(val: int | float) -> str:
    """Format number as yen string like ¥123,456."""
    return f"¥{int(val):,}"


# =========================================================================
# Sidebar – inputs
# =========================================================================
with st.sidebar:
    st.header("パラメータ設定")

    # --- Pattern load ---
    patterns = list_patterns()
    if patterns:
        st.subheader("パターン読込")
        sel = st.selectbox("保存済みパターン", ["（選択してください）"] + patterns, key="pattern_select")
        if st.button("読込") and sel != "（選択してください）":
            data = load_pattern(sel)
            if data:
                apply_pattern(data)
                st.rerun()

    st.divider()

    # --- Tournament name ---
    tournament_name = st.text_input("対象大会", value=st.session_state.get("tournament_name", "JOPT"), key="tournament_name")

    # --- Prize structure ---
    st.subheader("プライズ構造")
    prize_tickets = []
    cols_prize = st.columns(2)
    for i in range(10):
        default_val = st.session_state.get(f"prize_{i}", DEFAULT_PRIZE[i])
        with cols_prize[i % 2]:
            v = st.number_input(
                f"{i+1}位",
                min_value=0,
                max_value=50,
                value=default_val,
                step=1,
                key=f"prize_{i}",
            )
            prize_tickets.append(v)
    total_tickets = sum(prize_tickets)
    st.metric("チケット合計", f"{total_tickets} 枚")

    # --- Ticket unit cost ---
    ticket_cost = st.number_input(
        "チケット原価 (円/枚)",
        min_value=0,
        value=st.session_state.get("ticket_cost", DEFAULT_TICKET_COST),
        step=1000,
        key="ticket_cost",
    )

    st.divider()

    # --- Price tiers ---
    st.subheader("価格帯設定（想定構成比）")
    if "tiers" not in st.session_state:
        st.session_state["tiers"] = [dict(t) for t in DEFAULT_TIERS]

    tiers = st.session_state["tiers"]

    # Number of tiers
    num_tiers = st.number_input("価格帯数", min_value=1, max_value=8, value=len(tiers), step=1)
    while len(tiers) < num_tiers:
        tiers.append({"name": f"価格帯{len(tiers)+1}", "price": 8000, "ratio": 0})
    while len(tiers) > num_tiers:
        tiers.pop()

    for idx, tier in enumerate(tiers):
        with st.expander(f"{tier['name']}", expanded=True):
            tier["name"] = st.text_input("名前", value=tier["name"], key=f"tier_name_{idx}")
            tier["price"] = st.number_input(
                "価格 (円)", min_value=0, value=tier["price"], step=500, key=f"tier_price_{idx}"
            )
            tier["ratio"] = st.number_input(
                "構成比 (%)", min_value=0, max_value=100, value=tier["ratio"], step=5, key=f"tier_ratio_{idx}"
            )

    total_ratio = sum(t["ratio"] for t in tiers)
    if total_ratio > 0:
        avg_price = sum(t["price"] * t["ratio"] for t in tiers) / total_ratio
    else:
        avg_price = 0
    if total_ratio != 100:
        st.warning(f"構成比合計: {total_ratio}%（100%になるよう調整してください）")
    else:
        st.success(f"構成比合計: 100% → 平均単価: {format_yen(avg_price)}")

    st.divider()

    # --- Costs ---
    st.subheader("コスト")
    labor_cost = st.number_input(
        "人件費 (円)",
        min_value=0,
        value=st.session_state.get("labor_cost", DEFAULT_LABOR),
        step=5000,
        key="labor_cost",
    )
    fixed_cost = st.number_input(
        "固定費 (円)",
        min_value=0,
        value=st.session_state.get("fixed_cost", DEFAULT_FIXED),
        step=5000,
        key="fixed_cost",
    )

    st.divider()

    # --- Pattern save ---
    st.subheader("パターン保存")
    save_name = st.text_input("パターン名", key="save_name")
    if st.button("保存") and save_name:
        save_pattern(save_name, collect_state())
        st.success(f"「{save_name}」を保存しました")
        st.rerun()

# =========================================================================
# Main area – calculations & display
# =========================================================================
st.title("♠ サテライトトーナメント設計シミュレーター")

# --- Compact cost metrics (1 row) ---
ticket_total_cost = ticket_cost * total_tickets
operational_cost = labor_cost + fixed_cost
total_cost = ticket_total_cost + operational_cost

c1, c2, c3, c4 = st.columns(4)
c1.metric("チケット原価", format_yen(ticket_total_cost), f"{total_tickets}枚 × {format_yen(ticket_cost)}")
c2.metric("運営費", format_yen(operational_cost), f"人件費{format_yen(labor_cost)} + 固定費{format_yen(fixed_cost)}")
c3.metric("原価合計", format_yen(total_cost))
if total_ratio == 100 and avg_price > 0:
    c4.metric("平均単価", format_yen(avg_price), f"BEP {math.ceil(total_cost / avg_price)}人")
else:
    c4.metric("平均単価", "---", "構成比を100%に")

st.divider()

# --- E/R Matrix ---
col_matrix_header, col_mode = st.columns([3, 1])
with col_matrix_header:
    st.subheader("E/R マトリクス")
with col_mode:
    display_mode = st.selectbox("表示", ["売上", "利益"], index=0, label_visibility="collapsed")

# Build matrices
revenue_matrix = np.zeros((len(ENTRY_RANGE), len(PRICE_RANGE)))
profit_matrix = np.zeros_like(revenue_matrix)

for i, entries in enumerate(ENTRY_RANGE):
    for j, price in enumerate(PRICE_RANGE):
        rev = price * entries
        revenue_matrix[i, j] = rev
        profit_matrix[i, j] = rev - total_cost

display_matrix = revenue_matrix if display_mode == "売上" else profit_matrix

col_labels = [f"¥{p:,}" for p in PRICE_RANGE]
row_labels = [f"{e}人" for e in ENTRY_RANGE]

display_df = pd.DataFrame(display_matrix, index=row_labels, columns=col_labels)

abs_max = max(abs(profit_matrix.min()), abs(profit_matrix.max()), 1)


def style_cell(row_idx, col_idx):
    p = profit_matrix[row_idx, col_idx]
    color_css = profit_color(p, abs_max)
    ratio = max(-1.0, min(1.0, p / abs_max))
    text_color = "color: white" if abs(ratio) > 0.6 else "color: #222"
    return f"{color_css}; {text_color}; font-weight: bold; text-align: right"


def apply_gradient(styler):
    styles = [[style_cell(i, j) for j in range(len(PRICE_RANGE))] for i in range(len(ENTRY_RANGE))]
    styler.apply(lambda _: pd.DataFrame(styles, index=display_df.index, columns=display_df.columns), axis=None)
    return styler


styled = display_df.style.format("{:,.0f}")
apply_gradient(styled)

st.dataframe(styled, use_container_width=True, height=385)
st.caption("背景色: 利益額ベース（赤=赤字 → 白=BEP → 緑=黒字）")

st.divider()

# --- Profit matrix: ticket count × avg price (given entries) ---
st.subheader("チケット枚数 × 平均単価 利益マトリクス")

given_entries = st.slider("想定エントリー数", min_value=5, max_value=80, value=30, step=5)

TICKET_RANGE = list(range(3, 31, 3))
tp_profit = np.zeros((len(TICKET_RANGE), len(PRICE_RANGE)))
for i, t in enumerate(TICKET_RANGE):
    for j, p in enumerate(PRICE_RANGE):
        revenue = p * given_entries
        cost = ticket_cost * t + operational_cost
        tp_profit[i, j] = revenue - cost

tp_row_labels = [f"{t}枚" for t in TICKET_RANGE]
tp_df = pd.DataFrame(tp_profit, index=tp_row_labels, columns=col_labels)

tp_abs_max = max(abs(tp_profit.min()), abs(tp_profit.max()), 1)

def tp_style_cell(row_idx, col_idx):
    p = tp_profit[row_idx, col_idx]
    color_css = profit_color(p, tp_abs_max)
    ratio = max(-1.0, min(1.0, p / tp_abs_max))
    text_color = "color: white" if abs(ratio) > 0.6 else "color: #222"
    return f"{color_css}; {text_color}; font-weight: bold; text-align: right"

def apply_tp_gradient(styler):
    styles = [[tp_style_cell(i, j) for j in range(len(PRICE_RANGE))] for i in range(len(TICKET_RANGE))]
    styler.apply(lambda _: pd.DataFrame(styles, index=tp_df.index, columns=tp_df.columns), axis=None)
    return styler

tp_styled = tp_df.style.format("{:,.0f}")
apply_tp_gradient(tp_styled)

st.dataframe(tp_styled, use_container_width=True, height=500)
st.caption(
    f"{given_entries}人エントリー時の利益額（赤=赤字 → 白=BEP → 緑=黒字）／ "
    f"チケット原価: {format_yen(ticket_cost)}/枚, 運営費: {format_yen(operational_cost)}"
)

st.divider()

# --- Excel export ---

def generate_excel() -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        rev_df = pd.DataFrame(revenue_matrix, index=row_labels, columns=col_labels)
        rev_df.index.name = "エントリー数 \\ 平均単価"
        rev_df.to_excel(writer, sheet_name="売上")

        prof_df = pd.DataFrame(profit_matrix, index=row_labels, columns=col_labels)
        prof_df.index.name = "エントリー数 \\ 平均単価"
        prof_df.to_excel(writer, sheet_name="利益")

        cost_summary = pd.DataFrame({
            "項目": [f"チケット ({total_tickets}枚 × {ticket_cost:,}円)", "人件費", "固定費", "合計"],
            "金額": [ticket_total_cost, labor_cost, fixed_cost, total_cost],
        })
        cost_summary.to_excel(writer, sheet_name="原価", index=False)

        bep_export = pd.DataFrame({
            "プライズ枚数": TICKET_RANGE,
            **{f"BEP @¥{p:,}": [math.ceil((ticket_cost * t + operational_cost) / p) for t in TICKET_RANGE] for p in PRICE_RANGE},
        })
        bep_export.to_excel(writer, sheet_name="BEP", index=False)

    return buf.getvalue()


col_dl, _ = st.columns([1, 3])
with col_dl:
    excel_bytes = generate_excel()
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    st.download_button(
        label="Excelダウンロード",
        data=excel_bytes,
        file_name=f"satellite_sim_{timestamp}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
