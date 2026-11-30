import hashlib
import hmac
import json
import math
import numbers
import os
import re
import sys
import tempfile
import threading
import uuid
from datetime import date, datetime, timedelta
from functools import lru_cache
from html import escape
from io import BytesIO
from pathlib import Path
from textwrap import dedent

import geopandas as gpd
import pandas as pd
import pydeck as pdk
import requests
import sqlparse
import streamlit as st
from shapely.geometry import Point
from sqlparse.tokens import Comment
from streamlit_js_eval import get_geolocation

st.set_page_config(
    page_title="Ayu Agency | Laporan & Monitoring SPG",
    page_icon="📝",
    layout="wide",
    initial_sidebar_state="expanded",
)

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

# Source: config/constants.py
WEB_APP_URL = "https://script.google.com/macros/s/AKfycbzk6tqiNonaArNjJt7X0IIhja_D7elgGLkNPE90xmDtvdHwNeq4VhZJQfUU2OE_jiA/exec"

DB_FILE = "rekap_laporan_spg.csv"
DB_SUPERVISI_KONTAK_FILE = "rekap_kontak_supervisi.csv"
SUPABASE_ENTRY_QUEUE_FILE = "supabase_entry_sync_queue.json"
MASTER_BRAND_FILE = "master_brand_rokok.json"
MASTER_TARGET_FILE = "master_target_brand.json"
MASTER_HARGA_FILE = "master_harga_konsumen.json"
STOK_SUPERVISI_FILE = "stok_rokok_supervisi.json"
MASTER_AKSES_FILE = "master_akses_user.json"
MASTER_LOKASI_FILE = "Master WarkopLKK.xlsx"
MASTER_SPG_FILE = "master_nama_spg.json"
MASTER_TEAM_BRAND_FILE = "master_team_brand.json"
MASTER_PLAT_FILE = "master_plat_kendaraan.json"
MASTER_TEAM_NAME_FILE = "master_nama_team.json"
JADWAL_SPG_FILE = "Jadwal SPG 1.1.xlsx"
LOCKED_LKK_POINT_FILE = "titik_lkk_aktif_team.json"
WARKOP_VISIT_STATUS_FILE = "status_warkop_kunjungan.json"
GEO_TAG_SETTINGS_FILE = "pengaturan_geotag.json"
GEOJSON_INDEX_FILE = os.path.join("geojson_by_kecamatan", "_index.json")
GEO_TAG_REQUIRE_POLYGON = "require_polygon"
GEO_TAG_ALLOW_OUTSIDE = "allow_outside"

try:
    from schedule_entry import (
        SCHEDULE_DETAIL_FILE,
        brands_for_team,
        get_scheduled_personnel_for_team,
        get_scheduled_spg_names,
        get_scheduled_vehicles,
        load_details,
        render_today_schedule_editor,
        render_schedule_entry,
    )
except ImportError as exc:
    st.error(f"Gagal memuat modul `schedule_entry`: {exc}")
    st.stop()

try:
    from team_brand_sync import (
        is_event_team,
        match_brands_by_team_name,
        resolve_team_allowed_brands,
    )
except ImportError as exc:
    st.error(
        f"Gagal memuat modul `team_brand_sync` (`is_event_team`, `match_brands_by_team_name`, `resolve_team_allowed_brands`): {exc}. "
        f"Pastikan file `team_brand_sync.py` berada di `{BASE_DIR}` dan sudah di-push ke repository."
    )
    st.stop()
