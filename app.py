import io
from datetime import date

import pandas as pd
import streamlit as st

st.set_page_config(page_title="Waver Offline Agent", layout="wide")
st.title("🌊 Offline Waver Agent")
st.caption(
    "Upload pool + step3(B2B) + Donna files to generate matched wave release list and optional replen alerts."
)


def read_uploaded_file(uploaded_file: st.runtime.uploaded_file_manager.UploadedFile) -> pd.DataFrame:
    name = uploaded_file.name.lower()
    if name.endswith(".csv"):
        return pd.read_csv(uploaded_file)
    return pd.read_excel(uploaded_file)


def normalize_series(series: pd.Series) -> pd.Series:
    return series.astype(str).str.strip()


def require_columns(df: pd.DataFrame, required: list[str], label: str) -> None:
    missing = [c for c in required if c not in df.columns]
    if missing:
        st.error(f"{label} is missing required columns: {missing}")
        st.stop()


with st.sidebar:
    st.header("1) Upload files")
    pool_file = st.file_uploader("Pool file (Step 2)", type=["csv", "xlsx", "xls"], key="pool")
    step3_file = st.file_uploader("Step3 Logireport/B2B file", type=["csv", "xlsx", "xls"], key="step3")
    donna_file = st.file_uploader("Donna file (optional)", type=["csv", "xlsx", "xls"], key="donna")

if not pool_file or not step3_file:
    st.info("Upload at least Pool + Step3 files to continue.")
    st.stop()

pool_df = read_uploaded_file(pool_file)
step3_df = read_uploaded_file(step3_file)
donna_df = read_uploaded_file(donna_file) if donna_file else None

st.subheader("2) Map columns")
map_col1, map_col2, map_col3 = st.columns(3)

with map_col1:
    st.markdown("**Pool columns**")
    pool_order_col = st.selectbox("Pool Order ID", pool_df.columns, index=0)
    pool_wave_col = st.selectbox("Pool Wave ID", pool_df.columns, index=min(1, len(pool_df.columns) - 1))
    pool_qty_col = st.selectbox("Pool Qty (optional)", ["<none>"] + list(pool_df.columns), index=0)
    pool_pickface_col = st.selectbox("Pool Pickface Qty (optional)", ["<none>"] + list(pool_df.columns), index=0)

with map_col2:
    st.markdown("**Step3 columns**")
    step3_wave_col = st.selectbox("Step3 Wave ID", step3_df.columns, index=0)
    step3_ship_by_col = st.selectbox("Step3 Ship By Date", ["<none>"] + list(step3_df.columns), index=0)
    step3_pending_col = st.selectbox("Step3 Pending Flag (optional)", ["<none>"] + list(step3_df.columns), index=0)

with map_col3:
    st.markdown("**Donna columns (optional)**")
    donna_ref_col = "<none>"
    if donna_df is not None:
        donna_ref_col = st.selectbox("Donna Order/Wave reference", donna_df.columns, index=0)

st.subheader("3) Business rules")
rule1, rule2, rule3 = st.columns(3)
with rule1:
    max_orders_per_wave = st.number_input("Max orders per generated wave", min_value=1, value=50)
with rule2:
    prioritize_days = st.number_input("Priority window (ship-by within N days)", min_value=0, value=2)
with rule3:
    require_pending = st.checkbox("Only include Step3 rows marked pending", value=False)

if st.button("Generate plan", type="primary"):
    require_columns(pool_df, [pool_order_col, pool_wave_col], "Pool")
    require_columns(step3_df, [step3_wave_col], "Step3")

    working_pool = pool_df.copy()
    working_step3 = step3_df.copy()

    working_pool[pool_order_col] = normalize_series(working_pool[pool_order_col])
    working_pool[pool_wave_col] = normalize_series(working_pool[pool_wave_col])
    working_step3[step3_wave_col] = normalize_series(working_step3[step3_wave_col])

    # Step3 priority set from wave IDs
    wave_candidates = set(working_step3[step3_wave_col].dropna().tolist())

    # Optional pending filter
    if require_pending and step3_pending_col != "<none>":
        pending_mask = normalize_series(working_step3[step3_pending_col]).str.contains("pending", case=False, na=False)
        wave_candidates = set(working_step3.loc[pending_mask, step3_wave_col].dropna().tolist())

    # Optional urgency filter using ship-by date
    if step3_ship_by_col != "<none>":
        ship_by = pd.to_datetime(working_step3[step3_ship_by_col], errors="coerce").dt.date
        urgent_mask = ship_by.notna() & (ship_by <= (date.today() + pd.Timedelta(days=prioritize_days)))
        urgent_waves = set(working_step3.loc[urgent_mask, step3_wave_col].dropna().tolist())
        wave_candidates = wave_candidates.intersection(urgent_waves) if urgent_waves else wave_candidates

    # Optional Donna matching (order or wave references)
    donna_refs: set[str] = set()
    if donna_df is not None and donna_ref_col != "<none>":
        donna_refs = set(normalize_series(donna_df[donna_ref_col]).dropna().tolist())

    matched_by_wave = working_pool[working_pool[pool_wave_col].isin(wave_candidates)]
    if donna_refs:
        matched_by_donna = working_pool[
            working_pool[pool_order_col].isin(donna_refs) | working_pool[pool_wave_col].isin(donna_refs)
        ]
        matched = pd.concat([matched_by_wave, matched_by_donna], ignore_index=True).drop_duplicates()
    else:
        matched = matched_by_wave

    if matched.empty:
        st.error("No matches found with current mappings/rules.")
        st.stop()

    matched = matched.sort_values([pool_wave_col, pool_order_col]).reset_index(drop=True)
    matched["Release_Batch"] = [f"BATCH-{i // max_orders_per_wave + 1:03d}" for i in range(len(matched))]

    st.success(f"Matched {len(matched)} pool rows across {matched[pool_wave_col].nunique()} waves.")
    st.dataframe(matched, use_container_width=True)

    # Wave copy/paste helper
    st.markdown("#### Wave IDs to paste into SCE")
    unique_waves = "\n".join(sorted(matched[pool_wave_col].unique().tolist()))
    st.text_area("Copy these values", unique_waves, height=140)

    # Optional replen alert
    if pool_qty_col != "<none>" and pool_pickface_col != "<none>":
        qty = pd.to_numeric(matched[pool_qty_col], errors="coerce")
        pickface = pd.to_numeric(matched[pool_pickface_col], errors="coerce")
        replen = matched[qty > pickface]
        st.markdown("#### Replen alerts")
        if replen.empty:
            st.success("No replenishment alerts.")
        else:
            st.warning(f"{len(replen)} rows need replenishment before release.")
            st.dataframe(replen, use_container_width=True)

    # Download result
    out = io.BytesIO()
    with pd.ExcelWriter(out, engine="openpyxl") as writer:
        matched.to_excel(writer, index=False, sheet_name="wave_plan")
    st.download_button(
        "📥 Download matched wave plan",
        data=out.getvalue(),
        file_name="matched_wave_plan.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
