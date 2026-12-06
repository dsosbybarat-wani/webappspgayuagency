# Source: pages/admin/evaluation_advanced.py
"""
Menu Evaluasi Lanjutan — Productivity, Target per SPG, Heatmap, Tren,
Cross-tab Demografi, Brand Performance, Export Excel.
"""

from datetime import datetime, timedelta
from io import BytesIO

import pandas as pd
import streamlit as st
import json
from pathlib import Path

WIB_OFFSET = timedelta(hours=7)
MAX_MAP_POINTS = 2000


# ---------------------------------------------------------------------------
# Helper umum
# ---------------------------------------------------------------------------
def _normalize_name(value) -> str:
    return " ".join(str(value or "").strip().casefold().split())


def _normalize_brand(value) -> str:
    return "".join(str(value or "").casefold().split())


def _render_toggle_table(data, state_key: str, title: str, **kwargs) -> None:
    is_visible = bool(st.session_state.get(state_key, False))
    col_lbl, col_btn = st.columns([0.72, 0.28])
    with col_lbl:
        st.caption(f"📋 {title}")
    with col_btn:
        label = "🙈 Unview Tabel" if is_visible else "👁️ View Tabel"
        if st.button(label, key=f"btn_toggle_{state_key}", use_container_width=True):
            st.session_state[state_key] = not is_visible
            st.rerun()
    if st.session_state.get(state_key, False):
        st.dataframe(data, **kwargs)


def _prepare_period(df_sales: pd.DataFrame, start_date, end_date) -> pd.DataFrame:
    if df_sales is None or df_sales.empty:
        return pd.DataFrame()
    work = df_sales.copy()
    timestamps = work["Waktu"].astype(str).str.replace(
        r"\s*\(WIB\)$", "", case=False, regex=True
    )
    work["Waktu_Dt"] = pd.to_datetime(timestamps, errors="coerce")
    work["Tanggal_Date"] = work["Waktu_Dt"].dt.date
    start_key = pd.Timestamp(start_date).strftime("%Y-%m-%d")
    end_key = pd.Timestamp(end_date).strftime("%Y-%m-%d")
    date_keys = work["Waktu_Dt"].dt.strftime("%Y-%m-%d")
    work = work[date_keys.between(start_key, end_key)].copy()
    if "Jumlah_Bungkus" in work.columns:
        work["Jumlah_Bungkus"] = pd.to_numeric(
            work["Jumlah_Bungkus"], errors="coerce"
        ).fillna(0)
    return work


def _try_import_reportspg():
    """Import fungsi dari reportspg secara aman (hindari circular import di top-level)."""
    try:
        from reportspg import (
            clean_brand_target_name,
            get_target_for_brand,
            normalize_brand_key,
        )
        return {
            "clean_brand_target_name": clean_brand_target_name,
            "get_target_for_brand": get_target_for_brand,
            "normalize_brand_key": normalize_brand_key,
        }
    except Exception:
        return {}

def _load_master_target_brand() -> dict:
    """Membaca isi master_target_brand.json jika tersedia."""
    candidate_paths = [
        Path("master_target_brand.json"),
        Path("data/master_target_brand.json"),
        Path(__file__).resolve().parent / "master_target_brand.json",
        Path(__file__).resolve().parent.parent / "master_target_brand.json",
        Path(__file__).resolve().parent.parent.parent / "master_target_brand.json",
    ]
    for path in candidate_paths:
        if path.exists():
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    return data
            except Exception:
                pass
    return {}


def _extract_spg_target_from_json(master_data: dict, key_name: str) -> int | None:
    """Mencari nilai target SPG berdasarkan nama brand atau tim di master_target_brand.json."""
    if not master_data or not key_name:
        return None

    target_key_norm = str(key_name).strip().lower()
    candidate_fields = ("target_spg", "target_harian_spg", "target_per_spg", "daily_target_spg", "target")

    def _parse_int(val) -> int | None:
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            return int(val)
        if isinstance(val, dict):
            for field in candidate_fields:
                if field in val and val[field] is not None:
                    parsed = _parse_int(val[field])
                    if parsed is not None:
                        return parsed
        return None

    # Pencocokan langsung (case-insensitive)
    for k, v in master_data.items():
        if str(k).strip().lower() == target_key_norm:
            parsed = _parse_int(v)
            if parsed is not None:
                return parsed

    # Pencocokan substring jika nama tim/brand mengandung kata kunci di JSON
    for k, v in master_data.items():
        k_norm = str(k).strip().lower()
        if k_norm and (k_norm in target_key_norm or target_key_norm in k_norm):
            parsed = _parse_int(v)
            if parsed is not None:
                return parsed

    return None

def _resolve_spg_target_for_team(
    team_name: str,
    team_rows: pd.DataFrame | None = None,
    fallback_spg_target: int = 40,
) -> int:
    """Menentukan target harian per SPG dari master_target_brand.json."""
    master_data = _load_master_target_brand()

    # 1. Cek target per brand dari master_target_brand.json
    if master_data and team_rows is not None and not team_rows.empty and "Brand_Rokok" in team_rows.columns:
        brands = (
            team_rows["Brand_Rokok"]
            .dropna()
            .astype(str)
            .map(lambda b: b.strip())
        )
        brand_targets = []
        for b in dict.fromkeys(brands):
            if not b or b == "-":
                continue
            val = _extract_spg_target_from_json(master_data, b)
            if val is not None:
                brand_targets.append(val)
        if brand_targets:
            return int(round(sum(brand_targets) / len(brand_targets)))

    # 2. Cek kecocokan nama tim di master_target_brand.json
    if master_data and team_name:
        team_val = _extract_spg_target_from_json(master_data, team_name)
        if team_val is not None:
            return int(team_val)

    # 3. Fallback ke aturan nama tim bawaan
    t_lower = str(team_name or "").strip().lower()
    for key_word, tgt in TEAM_SPG_TARGET_RULES.items():
        if key_word in t_lower:
            return int(tgt)

    # 4. Fallback ke reportspg bila tersedia
    helpers = _try_import_reportspg()
    get_target = helpers.get("get_target_for_brand")
    clean_brand = helpers.get("clean_brand_target_name")
    if (
        callable(get_target)
        and callable(clean_brand)
        and team_rows is not None
        and not team_rows.empty
        and "Brand_Rokok" in team_rows.columns
    ):
        brands = (
            team_rows["Brand_Rokok"]
            .dropna()
            .astype(str)
            .map(lambda b: str(clean_brand(b)).strip())
        )
        brands = [b for b in brands if b and b != "-"]
        if brands:
            targets = [int(get_target(b, "target_spg", fallback_spg_target)) for b in dict.fromkeys(brands)]
            if targets:
                return int(round(sum(targets) / len(targets)))

    return int(fallback_spg_target)

# ---------------------------------------------------------------------------
# POIN 3 — PRODUCTIVITY / EFFICIENCY REPORT
# ---------------------------------------------------------------------------
def build_productivity_report(df_sales: pd.DataFrame) -> pd.DataFrame:
    """Rata-rata bungkus per kunjungan, per konsumen, conversion rate per SPG."""
    if df_sales is None or df_sales.empty:
        return pd.DataFrame()

    grouped = (
        df_sales.groupby(["Promotor", "Nama_SPG"], dropna=False)
        .agg(
            Total_Bungkus=("Jumlah_Bungkus", "sum"),
            Total_Transaksi=("Nama_Konsumen", "count"),
            Warkop_Unik=("Warkop_LKK", "nunique"),
            Hari_Aktif=("Tanggal_Date", "nunique"),
        )
        .reset_index()
    )
    grouped["Rata2_Bungkus_per_Kunjungan"] = (
        grouped["Total_Bungkus"] / grouped["Warkop_Unik"].replace(0, pd.NA)
    ).round(2)
    grouped["Rata2_Bungkus_per_Konsumen"] = (
        grouped["Total_Bungkus"] / grouped["Total_Transaksi"].replace(0, pd.NA)
    ).round(2)
    grouped["Rata2_Konsumen_per_Kunjungan"] = (
        grouped["Total_Transaksi"] / grouped["Warkop_Unik"].replace(0, pd.NA)
    ).round(2)
    grouped["Rata2_Bungkus_per_Hari"] = (
        grouped["Total_Bungkus"] / grouped["Hari_Aktif"].replace(0, pd.NA)
    ).round(2)

    # Efisiensi: bungkus per hari kerja (bukan total)
    grouped["Skor_Efisiensi"] = (
        grouped["Rata2_Bungkus_per_Hari"].fillna(0)
        * grouped["Rata2_Bungkus_per_Konsumen"].fillna(1)
    ).round(2)

    return grouped.sort_values("Skor_Efisiensi", ascending=False)


def render_productivity_report(df_sales: pd.DataFrame) -> None:
    st.markdown("### ⚡ Productivity & Efficiency Report")
    st.caption(
        "Mengukur efektivitas SPG: rata-rata bungkus per kunjungan, per konsumen, "
        "dan per hari kerja. Skor efisiensi tinggi = produktif tanpa harus kerja lama."
    )

    df_prod = build_productivity_report(df_sales)
    if df_prod.empty:
        st.info("Tidak ada data untuk menghitung produktivitas.")
        return

    # KPI ringkas
    total_bks = int(df_prod["Total_Bungkus"].sum())
    total_spg = len(df_prod)
    rata_bks_spg = round(total_bks / total_spg, 1) if total_spg else 0
    c1, c2, c3 = st.columns(3)
    c1.metric("Total Bungkus", f"{total_bks:,}")
    c2.metric("SPG Aktif", total_spg)
    c3.metric("Rata2 Bungkus/SPG", rata_bks_spg)

    # Top 5 & bottom 5
    st.markdown("#### 🏆 Top 5 SPG Paling Efisien")
    _render_toggle_table(
        df_prod.head(5)[[
            "Nama_SPG", "Promotor", "Total_Bungkus",
            "Skor_Efisiensi", "Rata2_Bungkus_per_Hari",
        ]],
        "eval_adv_tbl_top_efisiensi",
        "Top 5 Efisiensi", use_container_width=True, hide_index=True,
    )

    st.markdown("#### 🔻 Bottom 5 SPG (Perlu Coaching)")
    _render_toggle_table(
        df_prod.tail(5)[[
            "Nama_SPG", "Promotor", "Total_Bungkus",
            "Skor_Efisiensi", "Rata2_Bungkus_per_Hari",
        ]],
        "eval_adv_tbl_bottom_efisiensi",
        "Bottom 5 Efisiensi", use_container_width=True, hide_index=True,
    )

    st.markdown("#### 📊 Tabel Lengkap Produktivitas")
    _render_toggle_table(
        df_prod, "eval_adv_tbl_produktivitas",
        "Tabel Productivity per SPG",
        use_container_width=True, hide_index=True,
    )


# ---------------------------------------------------------------------------
# POIN 4 — TARGET VS REALISASI PER SPG
# ---------------------------------------------------------------------------
def build_target_per_spg(df_sales: pd.DataFrame, start_date, end_date) -> pd.DataFrame:
    """Target vs realisasi per SPG per brand (termasuk grup gabungan)."""
    if df_sales is None or df_sales.empty:
        return pd.DataFrame()

    helpers = _try_import_reportspg()
    get_target = helpers.get("get_target_for_brand")
    clean_brand = helpers.get("clean_brand_target_name")

    if not get_target or not clean_brand:
        return pd.DataFrame()

    work = df_sales.copy()
    work["Brand_Target"] = work["Brand_Rokok"].apply(clean_brand)

    grouped = (
        work.groupby(["Nama_SPG", "Promotor", "Brand_Target"], dropna=False)
        .agg(
            Realisasi_Bungkus=("Jumlah_Bungkus", "sum"),
            Hari_Aktif=("Tanggal_Date", "nunique"),
        )
        .reset_index()
    )
    # Target harian × jumlah hari aktif = target periode
    grouped["Target_Harian"] = grouped["Brand_Target"].apply(
        lambda b: int(get_target(b, "target_spg", 25))
    )
    grouped["Target_Periode"] = grouped["Target_Harian"] * grouped["Hari_Aktif"]
    grouped["Pencapaian_%"] = (
        grouped["Realisasi_Bungkus"]
        / grouped["Target_Periode"].replace(0, pd.NA) * 100
    ).round(1)
    grouped["Status"] = grouped.apply(
        lambda r: "✅ Achieved"
        if pd.notna(r["Pencapaian_%"]) and r["Pencapaian_%"] >= 100
        else "❌ Not Achieved",
        axis=1,
    )
    return grouped.sort_values(
        ["Pencapaian_%", "Realisasi_Bungkus"], ascending=[False, False]
    )


def render_target_per_spg(df_sales, start_date, end_date) -> None:
    st.markdown("### 🎯 Target vs Realisasi per SPG")
    st.caption(
        "Breakdown target per individu SPG, bukan hanya tim. Memakai aturan target "
        "dari `master_target_brand.json` (termasuk grup gabungan)."
    )

    df_target = build_target_per_spg(df_sales, start_date, end_date)
    if df_target.empty:
        st.info("Tidak dapat menghitung target per SPG (master target atau brand tidak tersedia).")
        return

    n_achieved = int((df_target["Status"].str.startswith("✅")).sum())
    n_total = len(df_target)
    c1, c2, c3 = st.columns(3)
    c1.metric("Total SPG-Brand", n_total)
    c2.metric("✅ Achieved", n_achieved)
    c3.metric("❌ Not Achieved", n_total - n_achieved)

    st.markdown("#### 📊 Tabel Target vs Realisasi")
    _render_toggle_table(
        df_target, "eval_adv_tbl_target_spg",
        "Tabel Target per SPG",
        use_container_width=True, hide_index=True,
    )

    st.markdown("#### ⚠️ SPG yang Belum Mencapai Target")
    df_below = df_target[df_target["Status"].str.startswith("❌")]
    if df_below.empty:
        st.success("✅ Semua SPG mencapai target.")
    else:
        _render_toggle_table(
            df_below, "eval_adv_tbl_target_below",
            "Tabel SPG Belum Achieved",
            use_container_width=True, hide_index=True,
        )

# ---------------------------------------------------------------------------
# POIN 5 — TARGET TEAM MINGGUAN (REKAP MINGGUAN & HARIAN PER TEAM)
# ---------------------------------------------------------------------------
def _add_week_columns(df: pd.DataFrame, date_col: str = "Tanggal_Date", mode: str = "calendar") -> pd.DataFrame:
    """Menambahkan kolom `Minggu_Ke` dan `_minggu_sort` berdasarkan tanggal."""
    work = df.copy()
    dates = pd.to_datetime(work[date_col], errors="coerce").dt.date
    work["_dt_tmp"] = dates

    if mode == "block7":
        valid_dates = sorted(d for d in dates.dropna().unique())
        start_anchor = valid_dates[0] if valid_dates else datetime.utcnow().date()
        week_num = work["_dt_tmp"].apply(
            lambda d: ((d - start_anchor).days // 7) + 1 if pd.notna(d) else 0
        )
        work["_minggu_sort"] = week_num
        work["Minggu_Ke"] = week_num.apply(lambda w: f"Minggu ke-{int(w)}" if int(w) > 0 else "-")
    else:
        iso_cal = pd.to_datetime(work["_dt_tmp"], errors="coerce").dt.isocalendar()
        iso_year = iso_cal["year"].fillna(0).astype(int)
        iso_week = iso_cal["week"].fillna(0).astype(int)
        work["_minggu_sort"] = iso_year * 100 + iso_week
        work["Minggu_Ke"] = iso_week.apply(lambda w: f"Minggu ke-{int(w)}" if int(w) > 0 else "-")

    return work.drop(columns=["_dt_tmp"], errors="ignore")


def _get_daily_target_map(work: pd.DataFrame, start_date=None, end_date=None) -> dict[str, int]:
    """Menghasilkan peta target harian per SPG berdasarkan tim/promotor."""
    helpers = _try_import_reportspg()
    get_target = helpers.get("get_target_for_brand")
    clean_brand = helpers.get("clean_brand_target_name")

    default_target_spg = 40
    if callable(get_target) and callable(clean_brand) and "Brand_Rokok" in work.columns:
        brands = (
            work["Brand_Rokok"]
            .dropna()
            .astype(str)
            .map(lambda b: str(clean_brand(b)).strip())
        )
        brands = [b for b in brands if b and b != "-"]
        if brands:
            brand_targets = [int(get_target(b, "target_spg", 40)) for b in dict.fromkeys(brands)]
            if brand_targets:
                default_target_spg = int(round(sum(brand_targets) / len(brand_targets)))

    teams = (
        work["Promotor"].dropna().astype(str).unique().tolist()
        if "Promotor" in work.columns
        else []
    )
    return {str(team): int(default_target_spg) for team in teams}
    



def build_daily_team_target_report(
    df_sales: pd.DataFrame,
    start_date=None,
    end_date=None,
    week_mode: str = "calendar",
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Kembalikan (rekap_tim_harian, detail_spg_harian) dengan informasi:
    - Minggu_Ke
    - Tanggal
    - Nama_Team
    - Realisasi_Tim vs Target_Tim & Capaian_Tim_%
    - SPG_Capai_Target & SPG_Tidak_Capai_Target
    """
    if df_sales is None or df_sales.empty:
        return pd.DataFrame(), pd.DataFrame()

    work = df_sales.dropna(subset=["Tanggal_Date", "Promotor", "Nama_SPG"]).copy()
    if work.empty:
        return pd.DataFrame(), pd.DataFrame()

    work = _add_week_columns(work, date_col="Tanggal_Date", mode=week_mode)
    target_map = _get_daily_target_map(work, start_date, end_date)

    daily_spg = (
        work.groupby(
            ["Minggu_Ke", "_minggu_sort", "Tanggal_Date", "Promotor", "Nama_SPG"],
            dropna=False,
        )
        .agg(
            Realisasi_Bks=("Jumlah_Bungkus", "sum"),
            Total_Transaksi=("Nama_Konsumen", "count"),
        )
        .reset_index()
    )
    daily_spg["Target_Harian_SPG"] = daily_spg["Promotor"].map(
        lambda p: int(target_map.get(str(p), 40))
    )
    daily_spg["Selisih_Bks"] = daily_spg["Realisasi_Bks"] - daily_spg["Target_Harian_SPG"]
    daily_spg["Pencapaian_%"] = (
        (daily_spg["Realisasi_Bks"] / daily_spg["Target_Harian_SPG"].replace(0, pd.NA)) * 100
    ).round(1)
    daily_spg["Status_Target"] = daily_spg.apply(
        lambda r: "✅ Capai Target"
        if r["Realisasi_Bks"] >= r["Target_Harian_SPG"]
        else "❌ Tidak Capai",
        axis=1,
    )

    team_rows = []
    for (m_ke, m_sort, tgl, prom), grp in daily_spg.groupby(
        ["Minggu_Ke", "_minggu_sort", "Tanggal_Date", "Promotor"],
        dropna=False,
    ):
        jml_spg = len(grp)
        target_unit = int(grp["Target_Harian_SPG"].iloc[0])
        target_tim = int(jml_spg * target_unit)
        realisasi_tim = int(grp["Realisasi_Bks"].sum())
        selisih_tim = int(realisasi_tim - target_tim)
        capaian_pct = round((realisasi_tim / target_tim) * 100, 1) if target_tim else 0.0

        capai_spg = [
            f"{r['Nama_SPG']} ({int(r['Realisasi_Bks'])}/{int(r['Target_Harian_SPG'])})"
            for _, r in grp.sort_values("Realisasi_Bks", ascending=False).iterrows()
            if r["Realisasi_Bks"] >= r["Target_Harian_SPG"]
        ]
        tidak_capai_spg = [
            f"{r['Nama_SPG']} ({int(r['Realisasi_Bks'])}/{int(r['Target_Harian_SPG'])}, {r['Pencapaian_%']}%)"
            for _, r in grp.sort_values("Realisasi_Bks", ascending=False).iterrows()
            if r["Realisasi_Bks"] < r["Target_Harian_SPG"]
        ]

        team_rows.append(
            {
                "_minggu_sort": m_sort,
                "Minggu_Ke": m_ke,
                "Tanggal": tgl,
                "Nama_Team": prom,
                "Jumlah_SPG": jml_spg,
                "Realisasi_Tim": realisasi_tim,
                "Target_Tim": target_tim,
                "Selisih_Tim": selisih_tim,
                "Capaian_Tim_%": capaian_pct,
                "Status_Tim": "✅ Capai Target" if realisasi_tim >= target_tim else "❌ Tidak Capai",
                "SPG_Capai_Target": ", ".join(capai_spg) if capai_spg else "-",
                "SPG_Tidak_Capai_Target": ", ".join(tidak_capai_spg) if tidak_capai_spg else "-",
            }
        )

    rekap_tim = pd.DataFrame(team_rows)
    if not rekap_tim.empty:
        rekap_tim = rekap_tim.sort_values(
            ["_minggu_sort", "Tanggal", "Nama_Team"]
        ).reset_index(drop=True)

    detail_spg = daily_spg.sort_values(
        ["_minggu_sort", "Tanggal_Date", "Promotor", "Realisasi_Bks"],
        ascending=[True, True, True, False],
    ).reset_index(drop=True)

    return rekap_tim, detail_spg

def render_daily_team_target_report(
    df_sales: pd.DataFrame,
    start_date=None,
    end_date=None,
) -> None:
    st.markdown("### 📅 Laporan Harian per Team — Pencapaian Target")
    st.caption(
        "Menampilkan pencapaian target harian per team (siapa yang **Capai Target** dan "
        "**Tidak Capai Target**), lengkap dengan rincian SPG dan filter **Minggu Ke-** serta **Nama Team**."
    )

    if df_sales is None or df_sales.empty:
        st.info("Tidak ada data penjualan untuk menghitung target harian per team.")
        return

    mode_label = st.selectbox(
        "Aturan Pengelompokan Minggu",
        options=[
            "Minggu Kalender (Senin–Minggu)",
            "Blok 7 Hari Sejak Tanggal Awal",
        ],
        index=0,
        key="eval_adv_daily_team_week_mode",
    )
    week_mode = "block7" if "7 Hari" in mode_label else "calendar"

    rekap_harian, detail_spg_harian = build_daily_team_target_report(
        df_sales, start_date=start_date, end_date=end_date, week_mode=week_mode
    )
    if rekap_harian.empty:
        st.info("Data tanggal/tim/SPG tidak lengkap untuk laporan harian per team.")
        return

    minggu_opts = (
        rekap_harian[["Minggu_Ke", "_minggu_sort"]]
        .drop_duplicates()
        .sort_values("_minggu_sort")["Minggu_Ke"]
        .tolist()
    )
    team_opts = sorted(rekap_harian["Nama_Team"].astype(str).unique().tolist())

    f1, f2 = st.columns(2)
    with f1:
        selected_weeks = st.multiselect(
            "Filter Minggu Ke-",
            options=minggu_opts,
            default=minggu_opts,
            key="eval_adv_daily_team_filter_minggu",
        )
    with f2:
        selected_teams = st.multiselect(
            "Filter Nama Team",
            options=team_opts,
            default=team_opts,
            key="eval_adv_daily_team_filter_team",
        )

    if not selected_weeks or not selected_teams:
        st.warning("Pilih minimal satu **Minggu Ke-** dan satu **Nama Team**.")
        return

    harian_filt = (
        rekap_harian[
            rekap_harian["Minggu_Ke"].isin(selected_weeks)
            & rekap_harian["Nama_Team"].isin(selected_teams)
        ]
        .drop(columns=["_minggu_sort"], errors="ignore")
        .reset_index(drop=True)
    )

    spg_filt = (
        detail_spg_harian[
            detail_spg_harian["Minggu_Ke"].isin(selected_weeks)
            & detail_spg_harian["Promotor"].isin(selected_teams)
        ]
        .drop(columns=["_minggu_sort"], errors="ignore")
        .reset_index(drop=True)
    )

    n_capai = int((harian_filt["Realisasi_Tim"] >= harian_filt["Target_Tim"]).sum())
    n_tidak_capai = len(harian_filt) - n_capai
    total_real = int(harian_filt["Realisasi_Tim"].sum())
    total_tgt = int(harian_filt["Target_Tim"].sum())
    pct_total = round((total_real / total_tgt) * 100, 1) if total_tgt else 0.0

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Total Hari-Team", len(harian_filt))
    k2.metric("✅ Capai Target", n_capai)
    k3.metric("❌ Tidak Capai", n_tidak_capai)
    k4.metric("Total Capaian", f"{total_real:,} / {total_tgt:,} ({pct_total}%)")

    st.markdown("#### 📊 Rekap Pencapaian Target Harian per Team")
    _render_toggle_table(
        harian_filt,
        "eval_adv_tbl_harian_per_team",
        "Tabel Pencapaian Target Harian per Team",
        use_container_width=True,
        hide_index=True,
    )

    c_ok, c_no = st.columns(2)
    with c_ok:
        st.markdown("#### ✅ Hari-Team Capai Target")
        df_capai = harian_filt[harian_filt["Realisasi_Tim"] >= harian_filt["Target_Tim"]]
        if df_capai.empty:
            st.info("Belum ada hari-team yang mencapai target pada filter ini.")
        else:
            _render_toggle_table(
                df_capai[[
                    "Minggu_Ke", "Tanggal", "Nama_Team",
                    "Realisasi_Tim", "Target_Tim", "Capaian_Tim_%", "SPG_Capai_Target",
                ]],
                "eval_adv_tbl_team_capai",
                "Tabel Team Capai Target",
                use_container_width=True,
                hide_index=True,
            )

    with c_no:
        st.markdown("#### ❌ Hari-Team Tidak Capai Target")
        df_tidak = harian_filt[harian_filt["Realisasi_Tim"] < harian_filt["Target_Tim"]]
        if df_tidak.empty:
            st.success("✅ Semua hari-team pada filter ini mencapai target.")
        else:
            _render_toggle_table(
                df_tidak[[
                    "Minggu_Ke", "Tanggal", "Nama_Team",
                    "Realisasi_Tim", "Target_Tim", "Selisih_Tim", "Capaian_Tim_%", "SPG_Tidak_Capai_Target",
                ]],
                "eval_adv_tbl_team_tidak_capai",
                "Tabel Team Tidak Capai Target",
                use_container_width=True,
                hide_index=True,
            )

    if not spg_filt.empty:
        st.markdown("#### 👩‍💼 Rincian Capaian Harian per SPG")
        _render_toggle_table(
            spg_filt,
            "eval_adv_tbl_detail_spg_harian_team",
            "Tabel Rincian SPG Harian",
            use_container_width=True,
            hide_index=True,
        )

def build_weekly_team_target_report(
    rekap_harian: pd.DataFrame,
    detail_spg_harian: pd.DataFrame,
) -> pd.DataFrame:
    """Agregasi pencapaian target per minggu per tim dari data harian tim & SPG."""
    if rekap_harian is None or rekap_harian.empty:
        return pd.DataFrame()

    weekly_rows = []
    for (m_ke, m_sort, prom), grp in rekap_harian.groupby(
        ["Minggu_Ke", "_minggu_sort", "Nama_Team"],
        dropna=False,
    ):
        hari_aktif = grp["Tanggal"].nunique()
        realisasi_minggu = int(grp["Realisasi_Tim"].sum())
        target_minggu = int(grp["Target_Tim"].sum())
        selisih_minggu = int(realisasi_minggu - target_minggu)
        capaian_pct = round((realisasi_minggu / target_minggu) * 100, 1) if target_minggu else 0.0

        sub_spg = detail_spg_harian[
            (detail_spg_harian["Minggu_Ke"] == m_ke)
            & (detail_spg_harian["Promotor"] == prom)
        ]

        spg_capai_summary = []
        spg_tidak_capai_summary = []
        if not sub_spg.empty:
            spg_grp = (
                sub_spg.groupby("Nama_SPG", dropna=False)
                .agg(
                    Realisasi_SPG=("Realisasi_Bks", "sum"),
                    Target_SPG=("Target_Harian_SPG", "sum"),
                    Hari_SPG=("Tanggal_Date", "nunique"),
                )
                .reset_index()
                .sort_values("Realisasi_SPG", ascending=False)
            )
            for _, sr in spg_grp.iterrows():
                pct_spg = round((sr["Realisasi_SPG"] / sr["Target_SPG"]) * 100, 1) if sr["Target_SPG"] else 0.0
                label_spg = f"{sr['Nama_SPG']} ({int(sr['Realisasi_SPG'])}/{int(sr['Target_SPG'])}, {pct_spg}%)"
                if sr["Realisasi_SPG"] >= sr["Target_SPG"]:
                    spg_capai_summary.append(label_spg)
                else:
                    spg_tidak_capai_summary.append(label_spg)

        weekly_rows.append(
            {
                "_minggu_sort": m_sort,
                "Minggu_Ke": m_ke,
                "Nama_Team": prom,
                "Hari_Aktif_Tim": int(hari_aktif),
                "Realisasi_Mingguan": realisasi_minggu,
                "Target_Mingguan": target_minggu,
                "Selisih_Mingguan": selisih_minggu,
                "Capaian_Mingguan_%": capaian_pct,
                "Status_Mingguan": "✅ Capai Target" if realisasi_minggu >= target_minggu else "❌ Tidak Capai",
                "SPG_Capai_Target": ", ".join(spg_capai_summary) if spg_capai_summary else "-",
                "SPG_Tidak_Capai_Target": ", ".join(spg_tidak_capai_summary) if spg_tidak_capai_summary else "-",
            }
        )

    out = pd.DataFrame(weekly_rows)
    if not out.empty:
        out = out.sort_values(["_minggu_sort", "Nama_Team"]).reset_index(drop=True)
    return out


def render_weekly_team_target_report(df_sales: pd.DataFrame, start_date=None, end_date=None) -> None:
    st.markdown("### 📅 Target Team Mingguan")
    st.caption(
        "Rekap pencapaian target per minggu per tim beserta daftar SPG yang **Capai Target** "
        "dan **Tidak Capai Target**, lengkap dengan filter **Minggu Ke-** dan **Nama Team**."
    )

    if df_sales is None or df_sales.empty:
        st.info("Tidak ada data penjualan untuk menghitung target mingguan tim.")
        return

    mode_label = st.selectbox(
        "Aturan Pengelompokan Minggu",
        options=[
            "Minggu Kalender (Senin–Minggu)",
            "Blok 7 Hari Sejak Tanggal Awal",
        ],
        index=0,
        key="eval_adv_week_mode",
    )
    week_mode = "block7" if "7 Hari" in mode_label else "calendar"

    rekap_harian, detail_spg_harian = build_daily_team_target_report(
        df_sales, start_date=start_date, end_date=end_date, week_mode=week_mode
    )
    weekly_all = build_weekly_team_target_report(rekap_harian, detail_spg_harian)
    if weekly_all.empty:
        st.info("Data tanggal/tim/SPG tidak lengkap untuk rekap target mingguan tim.")
        return

    minggu_opts = (
        weekly_all[["Minggu_Ke", "_minggu_sort"]]
        .drop_duplicates()
        .sort_values("_minggu_sort")["Minggu_Ke"]
        .tolist()
    )
    team_opts = sorted(weekly_all["Nama_Team"].astype(str).unique().tolist())

    f1, f2 = st.columns(2)
    with f1:
        selected_weeks = st.multiselect(
            "Filter Minggu Ke-",
            options=minggu_opts,
            default=minggu_opts,
            key="eval_adv_filter_minggu",
        )
    with f2:
        selected_teams = st.multiselect(
            "Filter Nama Team",
            options=team_opts,
            default=team_opts,
            key="eval_adv_filter_team",
        )

    if not selected_weeks or not selected_teams:
        st.warning("Pilih minimal satu **Minggu Ke-** dan satu **Nama Team**.")
        return

    weekly_filt = weekly_all[
        weekly_all["Minggu_Ke"].isin(selected_weeks)
        & weekly_all["Nama_Team"].isin(selected_teams)
    ].drop(columns=["_minggu_sort"], errors="ignore").reset_index(drop=True)

    harian_filt = rekap_harian[
        rekap_harian["Minggu_Ke"].isin(selected_weeks)
        & rekap_harian["Nama_Team"].isin(selected_teams)
    ].drop(columns=["_minggu_sort"], errors="ignore").reset_index(drop=True)

    n_week_team_capai = int((weekly_filt["Realisasi_Mingguan"] >= weekly_filt["Target_Mingguan"]).sum())
    total_real_wk = int(weekly_filt["Realisasi_Mingguan"].sum())
    total_tgt_wk = int(weekly_filt["Target_Mingguan"].sum())
    pct_tot_wk = round((total_real_wk / total_tgt_wk) * 100, 1) if total_tgt_wk else 0.0

    k1, k2, k3 = st.columns(3)
    k1.metric("Baris Minggu-Team", len(weekly_filt))
    k2.metric("Minggu-Team Capai", f"{n_week_team_capai} / {len(weekly_filt)}")
    k3.metric("Total Capaian Filter", f"{total_real_wk:,} / {total_tgt_wk:,} ({pct_tot_wk}%)")

    st.markdown("#### 📊 Rekap Target Team Mingguan")
    _render_toggle_table(
        weekly_filt,
        "eval_adv_tbl_target_mingguan_tim",
        "Tabel Target Team Mingguan",
        use_container_width=True,
        hide_index=True,
    )

    st.markdown("#### 🗓️ Rincian Harian per Team dalam Minggu Terpilih")
    _render_toggle_table(
        harian_filt,
        "eval_adv_tbl_target_harian_tim",
        "Tabel Rincian Harian per Team",
        use_container_width=True,
        hide_index=True,
    )

# ---------------------------------------------------------------------------
# POIN 6 — HEATMAP DENSITAS PENJUALAN
# ---------------------------------------------------------------------------
def render_heatmap(df_sales: pd.DataFrame) -> None:
    st.markdown("### 🗺️ Heatmap Densitas Penjualan")
    st.caption(
        "Visualisasi spasial sebaran penjualan. Titik disampling otomatis jika "
        f"melebihi {MAX_MAP_POINTS} titik agar tetap responsif."
    )

    if df_sales is None or df_sales.empty:
        st.info("Tidak ada data penjualan untuk dipetakan.")
        return

    work = df_sales.dropna(subset=["Latitude", "Longitude"]).copy()
    try:
        work["Latitude"] = pd.to_numeric(work["Latitude"], errors="coerce")
        work["Longitude"] = pd.to_numeric(work["Longitude"], errors="coerce")
    except Exception:
        st.error("Kolom Latitude/Longitude tidak valid.")
        return
    work = work.dropna(subset=["Latitude", "Longitude"])
    work = work[(work["Latitude"] != 0) | (work["Longitude"] != 0)]

    if work.empty:
        st.warning("Semua koordinat kosong / (0,0) — tidak bisa dipetakan.")
        return

    n_total = len(work)
    if n_total > MAX_MAP_POINTS:
        work = work.sample(MAX_MAP_POINTS, random_state=42)
        st.caption(f"⚠️ Menampilkan {MAX_MAP_POINTS:,} dari {n_total:,} titik (sampling).")
    else:
        st.caption(f"Menampilkan seluruh {n_total:,} titik.")

    # Agregasi per titik (agar warna = intensitas)
    df_agg = (
        work.groupby(["Latitude", "Longitude"], dropna=False)
        .agg(
            Total_Bungkus=("Jumlah_Bungkus", "sum"),
            Jumlah_Transaksi=("Nama_Konsumen", "count"),
            Warkop_Unik=("Warkop_LKK", "nunique"),
        )
        .reset_index()
    )

    try:
        import pydeck as pdk
    except Exception:
        st.error("PyDeck tidak terpasang. Jalankan: pip install pydeck")
        return

    max_bks = float(df_agg["Total_Bungkus"].max() or 1)
    df_agg["Radius"] = (df_agg["Total_Bungkus"] / max_bks * 200 + 50).round(0)

    layer = pdk.Layer(
        "ScatterplotLayer",
        data=df_agg,
        get_position=["Longitude", "Latitude"],
        get_radius="Radius",
        get_fill_color=[220, 38, 38, 160],
        pickable=True,
        auto_highlight=True,
    )
    view = pdk.ViewState(
        latitude=float(df_agg["Latitude"].mean()),
        longitude=float(df_agg["Longitude"].mean()),
        zoom=11,
        pitch=0,
    )
    st.pydeck_chart(pdk.Deck(
        layers=[layer], initial_view_state=view,
        tooltip={"text": "Total: {Total_Bungkus} bks\nTransaksi: {Jumlah_Transaksi}\nWarkop: {Warkop_Unik}"},
    ))

    st.markdown("#### 📍 Top 10 Titik dengan Penjualan Tertinggi")
    _render_toggle_table(
        df_agg.sort_values("Total_Bungkus", ascending=False).head(10),
        "eval_adv_tbl_heatmap_top",
        "Top 10 Titik", use_container_width=True, hide_index=True,
    )


# ---------------------------------------------------------------------------
# POIN 7 — PERBANDINGAN PERIODE & TREN
# ---------------------------------------------------------------------------
def build_trend_daily(df_sales: pd.DataFrame) -> pd.DataFrame:
    if df_sales is None or df_sales.empty:
        return pd.DataFrame()
    return (
        df_sales.groupby(["Tanggal_Date", "Promotor"], dropna=False)
        .agg(Total_Bungkus=("Jumlah_Bungkus", "sum"))
        .reset_index()
        .sort_values("Tanggal_Date")
    )


def build_period_comparison(df_sales: pd.DataFrame) -> pd.DataFrame:
    """Bandingkan periode ini vs periode sebelumnya (durasi sama)."""
    if df_sales is None or df_sales.empty:
        return pd.DataFrame()

    dates = sorted(df_sales["Tanggal_Date"].dropna().unique())
    if len(dates) < 2:
        return pd.DataFrame()

    # Bagi dua rentang
    mid = dates[len(dates) // 2]
    first = df_sales[df_sales["Tanggal_Date"] < mid]
    second = df_sales[df_sales["Tanggal_Date"] >= mid]

    rows = []
    for label, subset in [("Periode Awal", first), ("Periode Akhir", second)]:
        if subset.empty:
            continue
        rows.append({
            "Periode": label,
            "Total_Bungkus": int(subset["Jumlah_Bungkus"].sum()),
            "Total_Transaksi": len(subset),
            "SPG_Aktif": subset["Nama_SPG"].nunique(),
            "Hari": subset["Tanggal_Date"].nunique(),
        })
    df = pd.DataFrame(rows)
    if len(df) == 2:
        df.loc[2] = {
            "Periode": "Pertumbuhan",
            "Total_Bungkus": df.loc[1, "Total_Bungkus"] - df.loc[0, "Total_Bungkus"],
            "Total_Transaksi": df.loc[1, "Total_Transaksi"] - df.loc[0, "Total_Transaksi"],
            "SPG_Aktif": df.loc[1, "SPG_Aktif"] - df.loc[0, "SPG_Aktif"],
            "Hari": df.loc[1, "Hari"] - df.loc[0, "Hari"],
        }
    return df


def render_trend_comparison(df_sales: pd.DataFrame) -> None:
    st.markdown("### 📈 Perbandingan Periode & Tren")
    st.caption(
        "Tren harian per tim + perbandingan paruh awal vs paruh akhir periode "
        "untuk mendeteksi naik/turun performa."
    )

    df_trend = build_trend_daily(df_sales)
    if df_trend.empty:
        st.info("Tidak ada data tren.")
        return

    # Grafik garis
    st.markdown("#### 📊 Tren Harian per Tim")
    pivot = df_trend.pivot_table(
        index="Tanggal_Date", columns="Promotor",
        values="Total_Bungkus", aggfunc="sum", fill_value=0,
    )
    st.line_chart(pivot, use_container_width=True)

    # Moving average (3 hari)
    st.markdown("#### 〰️ Moving Average 3 Hari (semua tim)")
    ma = df_trend.groupby("Tanggal_Date")["Total_Bungkus"].sum().rolling(3).mean()
    st.line_chart(ma, use_container_width=True)

    # Perbandingan periode
    st.markdown("#### ⚖️ Perbandingan Periode Awal vs Akhir")
    df_cmp = build_period_comparison(df_sales)
    if df_cmp.empty:
        st.info("Periode terlalu pendek untuk perbandingan.")
    else:
        _render_toggle_table(
            df_cmp, "eval_adv_tbl_perbandingan",
            "Tabel Perbandingan Periode",
            use_container_width=True, hide_index=True,
        )


# ---------------------------------------------------------------------------
# POIN 8 — CROSS-TAB DEMOGRAFI × BRAND
# ---------------------------------------------------------------------------
def _find_col(df: pd.DataFrame, candidates: list[str]) -> str | None:
    cols_map = {str(c).strip().casefold(): c for c in df.columns}
    for cand in candidates:
        found = cols_map.get(cand.strip().casefold())
        if found is not None:
            return found
    return None


def build_demografi_crosstab(df_sales: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Kembalikan 3 cross-tab: Gender × Brand, Umur × Brand, Kota × Brand."""
    if df_sales is None or df_sales.empty:
        return pd.DataFrame(), pd.DataFrame(), pd.DataFrame()

    work = df_sales.copy()
    qty_col = _find_col(work, ["Jumlah_Bungkus", "Qty", "Jumlah"])
    if qty_col:
        work["Jumlah_Bungkus"] = pd.to_numeric(work[qty_col], errors="coerce").fillna(0)
    else:
        work["Jumlah_Bungkus"] = 1

    def _clean_col(series, fallback="(Tidak Diisi)"):
        s = series.astype(str).str.strip()
        mask = s.str.casefold().isin({"", "nan", "none", "-", "null", "<na>"})
        return s.mask(mask, fallback)

    col_map = {
        "Gender": _find_col(work, ["Gender", "Jenis_Kelamin", "JK"]),
        "Brand_Rokok": _find_col(work, ["Brand_Rokok", "Brand", "Merek"]),
        "Range_Umur": _find_col(work, ["Range_Umur", "Umur", "Kelompok_Umur", "Usia"]),
        "Kota_Kab": _find_col(work, ["Kota_Kab", "Kota", "Kabupaten", "Kab_Kota"]),
    }

    for target_col, src_col in col_map.items():
        if src_col:
            work[target_col] = _clean_col(work[src_col])
        else:
            work[target_col] = "(Tidak Diisi)"

    def _safe_crosstab(index_col: str, columns_col: str, values_col: str) -> pd.DataFrame:
        try:
            sub = work[[index_col, columns_col, values_col]].copy()
            sub[index_col] = sub[index_col].astype(str)
            sub[columns_col] = sub[columns_col].astype(str)
            sub[values_col] = pd.to_numeric(sub[values_col], errors="coerce").fillna(0)
            if sub.empty:
                return pd.DataFrame()
            return pd.pivot_table(
                sub,
                index=index_col,
                columns=columns_col,
                values=values_col,
                aggfunc="sum",
                fill_value=0,
            )
        except Exception:
            return pd.DataFrame()

    gender_brand = _safe_crosstab("Gender", "Brand_Rokok", "Jumlah_Bungkus")
    umur_brand = _safe_crosstab("Range_Umur", "Brand_Rokok", "Jumlah_Bungkus")
    kota_brand = _safe_crosstab("Kota_Kab", "Brand_Rokok", "Jumlah_Bungkus")

    return gender_brand, umur_brand, kota_brand


def render_demografi_crosstab(df_sales: pd.DataFrame) -> None:
    st.markdown("### 👥 Cross-Tab Demografi × Brand")
    st.caption(
        "Brand mana disukai pria/wanita? Brand mana untuk segmen umur tertentu? "
        "Brand mana kuat di wilayah mana?"
    )

    gender_brand, umur_brand, kota_brand = build_demografi_crosstab(df_sales)
    if gender_brand.empty and umur_brand.empty and kota_brand.empty:
        st.info("Tidak ada data demografi yang bisa di-cross-tab.")
        if df_sales is not None and not df_sales.empty:
            st.caption(
                f"Debug baris: {len(df_sales)} | Kolom: {', '.join(map(str, df_sales.columns))}"
            )
        return

    st.markdown("#### 👫 Gender × Brand (Jumlah Bungkus)")
    if not gender_brand.empty:
        st.dataframe(gender_brand, use_container_width=True)
        st.bar_chart(gender_brand.T, use_container_width=True)

    st.markdown("#### 🎂 Range Umur × Brand (Jumlah Bungkus)")
    if not umur_brand.empty:
        st.dataframe(umur_brand, use_container_width=True)
        st.bar_chart(umur_brand.T, use_container_width=True)

    st.markdown("#### 🏙️ Kota × Brand (Jumlah Bungkus)")
    if not kota_brand.empty:
        st.dataframe(kota_brand, use_container_width=True)
        st.bar_chart(kota_brand.T, use_container_width=True)


# ---------------------------------------------------------------------------
# POIN 9 — BRAND PERFORMANCE
# ---------------------------------------------------------------------------
def build_brand_performance(df_sales: pd.DataFrame) -> pd.DataFrame:
    if df_sales is None or df_sales.empty:
        return pd.DataFrame()

    grouped = (
        df_sales.groupby("Brand_Rokok", dropna=False)
        .agg(
            Total_Bungkus=("Jumlah_Bungkus", "sum"),
            Total_Transaksi=("Nama_Konsumen", "count"),
            SPG_Aktif=("Nama_SPG", "nunique"),
            Warkop_Unik=("Warkop_LKK", "nunique"),
            Hari_Aktif=("Tanggal_Date", "nunique"),
        )
        .reset_index()
    )
    total_bks = int(grouped["Total_Bungkus"].sum()) or 1
    grouped["Market_Share_%"] = (
        grouped["Total_Bungkus"] / total_bks * 100
    ).round(2)
    grouped["Rata2_Bungkus_per_Hari"] = (
        grouped["Total_Bungkus"] / grouped["Hari_Aktif"].replace(0, pd.NA)
    ).round(2)
    grouped = grouped.sort_values("Total_Bungkus", ascending=False)
    grouped["Peringkat"] = range(1, len(grouped) + 1)
    return grouped[[
        "Peringkat", "Brand_Rokok", "Total_Bungkus", "Market_Share_%",
        "Total_Transaksi", "SPG_Aktif", "Warkop_Unik",
        "Hari_Aktif", "Rata2_Bungkus_per_Hari",
    ]]


def build_bumo_analysis(df_sales: pd.DataFrame) -> pd.DataFrame:
    """Analisis Rokok_Asal_BUMO — insight kompetitif."""
    if df_sales is None or df_sales.empty or "Rokok_Asal_BUMO" not in df_sales.columns:
        return pd.DataFrame()
    work = df_sales.copy()
    work["Rokok_Asal_BUMO"] = work["Rokok_Asal_BUMO"].astype(str).str.strip()
    work = work[~work["Rokok_Asal_BUMO"].str.casefold().isin({"", "nan", "-", "none"})]
    if work.empty:
        return pd.DataFrame()
    grouped = (
        work.groupby(["Rokok_Asal_BUMO", "Brand_Rokok"], dropna=False)
        .agg(
            Total_Bungkus=("Jumlah_Bungkus", "sum"),
            Total_Transaksi=("Nama_Konsumen", "count"),
        )
        .reset_index()
        .sort_values("Total_Bungkus", ascending=False)
    )
    return grouped


def render_brand_performance(df_sales: pd.DataFrame) -> None:
    st.markdown("### 🚬 Brand Performance")
    st.caption(
        "Peringkat brand berdasarkan volume & market share internal, plus analisis "
        "`Rokok_Asal_BUMO` untuk insight kompetitif."
    )

    df_brand = build_brand_performance(df_sales)
    if df_brand.empty:
        st.info("Tidak ada data brand.")
        return

    st.markdown("#### 🏆 Peringkat Brand")
    _render_toggle_table(
        df_brand, "eval_adv_tbl_brand_perf",
        "Tabel Brand Performance",
        use_container_width=True, hide_index=True,
    )

    # Bar chart market share
    st.markdown("#### 📊 Market Share Internal (%)")
    chart_data = df_brand.set_index("Brand_Rokok")["Market_Share_%"]
    st.bar_chart(chart_data, use_container_width=True)

    # Dead stock
    st.markdown("#### 💀 Brand Tidak Pernah Terjual / Sangat Rendah")
    df_dead = df_brand[df_brand["Total_Bungkus"] <= 5]
    if df_dead.empty:
        st.success("✅ Semua brand terjual dalam jumlah wajar.")
    else:
        _render_toggle_table(
            df_dead, "eval_adv_tbl_dead_brand",
            "Tabel Brand Dead Stock",
            use_container_width=True, hide_index=True,
        )

    # BUMO analysis
    st.markdown("#### 🔄 Analisis Rokok Asal BUMO")
    df_bumo = build_bumo_analysis(df_sales)
    if df_bumo.empty:
        st.info("Kolom `Rokok_Asal_BUMO` kosong / tidak tersedia.")
    else:
        _render_toggle_table(
            df_bumo, "eval_adv_tbl_bumo",
            "Tabel Analisis BUMO",
            use_container_width=True, hide_index=True,
        )


# ---------------------------------------------------------------------------
# POIN 10 — EXPORT EXCEL MULTI-SHEET
# ---------------------------------------------------------------------------
@st.cache_data(show_spinner="Menyiapkan file Excel...")
def _build_excel_bytes(
    df_sales_signature: str,
    start_date_str: str,
    end_date_str: str,
) -> bytes:
    """Build Excel multi-sheet dari data. Cache by signature agar tidak rebuild tiap klik."""
    from reportspg import load_database

    df_raw = load_database()
    start = pd.to_datetime(start_date_str).date()
    end = pd.to_datetime(end_date_str).date()
    df_sales = _prepare_period(df_raw, start, end)

    if df_sales.empty:
        return b""

    sheets = {}
    # Sheet 1: Raw data
    sheets["Raw_Penjualan"] = df_sales.drop(
        columns=["Waktu_Dt", "Tanggal_Date"], errors="ignore",
    )
    # Sheet 2: Productivity
    df_prod = build_productivity_report(df_sales)
    if not df_prod.empty:
        sheets["Productivity"] = df_prod
    # Sheet 3: Target per SPG
    df_target = build_target_per_spg(df_sales, start, end)
    if not df_target.empty:
        sheets["Target_per_SPG"] = df_target
    # Sheet 4: Trend
    df_trend = build_trend_daily(df_sales)
    if not df_trend.empty:
        sheets["Trend_Harian"] = df_trend
    # Sheet 5: Brand performance
    df_brand = build_brand_performance(df_sales)
    if not df_brand.empty:
        sheets["Brand_Performance"] = df_brand
    # Sheet 6: BUMO
    df_bumo = build_bumo_analysis(df_sales)
    if not df_bumo.empty:
        sheets["Analisis_BUMO"] = df_bumo
    # Sheet 7-9: Cross-tab
    gb, ub, kb = build_demografi_crosstab(df_sales)
    if not gb.empty:
        sheets["Gender_x_Brand"] = gb.reset_index()
    if not ub.empty:
        sheets["Umur_x_Brand"] = ub.reset_index()
    if not kb.empty:
        sheets["Kota_x_Brand"] = kb.reset_index()

    buffer = BytesIO()
    with pd.ExcelWriter(buffer, engine="xlsxwriter") as writer:
        for name, df in sheets.items():
            df.to_excel(writer, sheet_name=name[:31], index=False)
    return buffer.getvalue()


def render_export_excel(df_sales: pd.DataFrame, start_date, end_date) -> None:
    st.markdown("### 📥 Export Excel Multi-Sheet")
    st.caption(
        "Unduh seluruh laporan evaluasi dalam satu file Excel dengan beberapa sheet: "
        "Raw, Productivity, Target, Trend, Brand, BUMO, dan Cross-tab demografi."
    )

    if df_sales is None or df_sales.empty:
        st.info("Tidak ada data untuk diexport pada rentang tanggal ini.")
        return

    # Signature untuk cache key (mtime + row count + range)
    try:
        from reportspg import DB_FILE
        import os
        mtime = os.stat(DB_FILE).st_mtime_ns if os.path.exists(DB_FILE) else 0
    except Exception:
        mtime = 0
    signature = f"{mtime}_{len(df_sales)}_{start_date}_{end_date}"

    if st.button("🛠️ Siapkan File Excel", key="btn_prepare_excel_adv"):
        with st.spinner("Membangun file Excel..."):
            excel_bytes = _build_excel_bytes(signature, str(start_date), str(end_date))
        if not excel_bytes:
            st.error("Gagal membangun Excel — data kosong.")
            return
        st.session_state["excel_adv_bytes"] = excel_bytes
        st.success(f"✅ File siap ({len(excel_bytes) / 1024:.1f} KB). Klik tombol download.")

    if st.session_state.get("excel_adv_bytes"):
        st.download_button(
            "⬇️ Download Excel Evaluasi Lengkap",
            data=st.session_state["excel_adv_bytes"],
            file_name=f"evaluasi_{start_date}_{end_date}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
            key="btn_download_excel_adv",
        )


# ---------------------------------------------------------------------------
# ENTRY POINT
# ---------------------------------------------------------------------------
def render_evaluation_advanced():
    st.markdown("## 📊 Evaluasi Lanjutan")
    st.caption(
        "Report lanjutan: Productivity, Target per SPG, Heatmap, Tren, "
        "Cross-tab Demografi, Brand Performance, dan Export Excel."
    )

    today = (datetime.utcnow() + WIB_OFFSET).date()
    st.session_state.setdefault("eval_adv_start", today - timedelta(days=29))
    st.session_state.setdefault("eval_adv_end", today)
    c1, c2 = st.columns(2)
    with c1:
        start_date = st.date_input("Dari", key="eval_adv_start")
    with c2:
        end_date = st.date_input("Sampai", key="eval_adv_end")

    if start_date > end_date:
        st.warning("Tanggal mulai harus ≤ tanggal akhir.")
        return

    try:
        from reportspg import load_database
        df_raw = load_database()
    except Exception as exc:
        st.error(f"Gagal memuat database: {exc}")
        return

    if df_raw is None or df_raw.empty:
        st.info("Belum ada data penjualan di database.")
        return

    df_sales = _prepare_period(df_raw, start_date, end_date)

    tab_prod, tab_target, tab_daily_team, tab_heatmap, tab_trend, tab_demo, tab_brand, tab_export = st.tabs([
        "⚡ Productivity",
        "🎯 Target per SPG",
        "📅 Target Harian per Team",
        "🗺️ Heatmap",
        "📈 Tren",
        "👥 Demografi × Brand",
        "🚬 Brand Performance",
        "📥 Export Excel",
    ])
    with tab_prod:
        render_productivity_report(df_sales)
    with tab_target:
        render_target_per_spg(df_sales, start_date, end_date)
    with tab_daily_team:
        render_daily_team_target_report(df_sales, start_date, end_date)
    with tab_heatmap:
        render_heatmap(df_sales)
    with tab_trend:
        render_trend_comparison(df_sales)
    with tab_demo:
        render_demografi_crosstab(df_sales)
    with tab_brand:
        render_brand_performance(df_sales)
    with tab_export:
        render_export_excel(df_sales, start_date, end_date)

    st.markdown("---")
    if st.button("⬅️ Kembali ke Dashboard", key="btn_back_eval_adv"):
        st.session_state["admin_view"] = "Dashboard"
        st.rerun()


if __name__ == "__main__":
    render_evaluation_advanced()
