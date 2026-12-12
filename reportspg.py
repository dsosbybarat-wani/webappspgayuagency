--- /mnt/user-data/uploads/reportspg.py	2026-12-12 12:08:12.849724917 +0700
+++ reportspg.py	2026-12-12 18:09:21.329304167 +0700
@@ -207,7 +207,7 @@
 
 KECAMATAN_BY_KOTA = {
     "Surabaya": [
-        "Asem Rowo", "Benowo", "Bubutan", "Dukuh Pakis", "Genteng",
+        "Asemrowo", "Benowo", "Bubutan", "Dukuh Pakis", "Genteng",
         "Karang Pilang", "Krembangan", "Lakarsantri", "Pabean Cantian",
         "Pakal", "Sambikerep", "Sawahan", "Sukomanunggal", "Tandes",
         "Tegalsari", "Wiyung",
@@ -227,7 +227,7 @@
 DEFAULT_TARGET_RULES = {
     "D.Super 12": {"target_spg": 40, "target_team": 80, "group": "D_Super"},
     "D.Super Kretek 12": {"target_spg": 40, "target_team": 80, "group": "D_Super"},
-    "MLD Fresh Cola 16": {"target_spg": 40, "target_team": 80, "group": "D_Super"},
+    "MLD Fresh Cola 16": {"target_spg": 40, "target_team": 80},
     "D.76 Apel Royal 12": {"target_spg": 50, "target_team": 100, "group": "D_76_Apel"},
     "D.76 Apel 12": {"target_spg": 50, "target_team": 100, "group": "D_76_Apel"},
     "Djarum 76 Aksara 12": {"target_spg": 50, "target_team": 100},
@@ -236,7 +236,7 @@
     "Black Matcha Kuro 16": {"target_spg": 40, "target_team": 80, "group": "Black_Matcha"},
     "Forte Fuji Apple 20": {"target_spg": 30, "target_team": 60, "group": "Forte"},
     "Forte Hokkaido Melon 20": {"target_spg": 30, "target_team": 60, "group": "Forte"},
-    "LA Lights 16": {"target_spg": 40, "target_team": 80, "group": "LA_Family"},
+    "LA Lights 16": {"target_spg": 40, "target_team": 80},
     "LA Ice 16": {"target_spg": 40, "target_team": 80, "group": "LA_Family"},
     "LA Ice Purple Boost 16": {"target_spg": 40, "target_team": 80, "group": "LA_Family"},
     "LA Ice Mangoboost 16": {"target_spg": 40, "target_team": 80, "group": "LA_Family"},
@@ -251,7 +251,7 @@
     "D_76_Apel": "D.76 Apel & Apel Royal (Gabungan)",
     "Black_Matcha": "Black Matcha (Gabungan)",
     "Forte": "Forte (Gabungan)",
-    "LA_Family": "LA (Gabungan)",
+    "LA_Family": "LA Ice (Gabungan)",
     "Bold_Family": "Bold (Gabungan)",
     "Venue_Shamrock": "Venue_Shamrock (Gabungan)",
 }
@@ -537,12 +537,18 @@
     return parsed.strftime("%Y-%m-%d")
 
 
+def _schedule_date_header(value) -> str:
+    # Format header kolom tanggal yang dipakai schedule_entry.date_column().
+    formatted = _format_schedule_date(value)
+    return f"{formatted} 00:00:00" if formatted else formatted
+
+
 def _normalize_schedule_date_header(value) -> str:
     if isinstance(value, (date, datetime, pd.Timestamp)):
-        return _format_schedule_date(value)
+        return _schedule_date_header(value)
     label = str(value).strip()
     if re.match(r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}(?:\b|[ T])", label):
-        return _format_schedule_date(label)
+        return _schedule_date_header(label)
     return label
 
 
@@ -1730,7 +1736,7 @@
     }
 
 
-def restore_supabase_backup(snapshot, include_warkop_data: bool = True):
+def restore_supabase_backup(snapshot, include_warkop_data: bool = True, skip_datasets=()):
     if not isinstance(snapshot, dict):
         raise RuntimeError("Format backup Supabase tidak valid.")
 
@@ -1788,6 +1794,8 @@
     file_contents = {}
 
     for dataset_name, (file_path, expected_columns, file_type) in dataset_specs.items():
+        if dataset_name in skip_datasets:
+            continue
         rows = datasets.get(dataset_name)
         if not isinstance(rows, list):
             raise RuntimeError(
@@ -1856,6 +1864,7 @@
 
         st.cache_data.clear()
         st.cache_resource.clear()
+        refresh_target_rules()
 
 
 @st.cache_resource(show_spinner=False)
@@ -1868,7 +1877,26 @@
             return {"status": "skipped", "message": "Format backup Supabase tidak valid."}
 
         snapshot = _merge_startup_spg_names(snapshot)
-        restore_supabase_backup(snapshot, include_warkop_data=False)
+
+        # Jangan timpa data transaksi lokal dengan snapshot yang lebih lama:
+        # lewati dataset rekap jika file lokal sudah punya baris >= backup.
+        skip = set()
+        for name, path in (
+            ("rekap_laporan", DB_FILE),
+            ("rekap_supervisi", DB_SUPERVISI_KONTAK_FILE),
+        ):
+            try:
+                backup_rows = max(len(snapshot["datasets"].get(name) or []) - 1, 0)
+                if os.path.exists(path):
+                    local_rows = len(pd.read_csv(path, dtype=str))
+                    if local_rows >= backup_rows:
+                        skip.add(name)
+            except Exception:
+                pass
+
+        restore_supabase_backup(
+            snapshot, include_warkop_data=False, skip_datasets=skip
+        )
         st.cache_data.clear()
 
         with open(RESTORE_BOOT_FLAG_FILE, "w", encoding="utf-8") as flag_file:
@@ -6778,14 +6806,12 @@
                 target_group = get_brand_target_rule(brand).get("group")
                 if target_group == "Black_Siro_Kuro":
                     target_group = "Black_Matcha"
-                if target_group == "D_76_Apel":
-                    target_label_key = f"BRD::{brand_key}"
-                else:
-                    target_label_key = (
-                        f"GRP::{target_group}"
-                        if target_group
-                        else f"BRD::{brand_key}"
-                    )
+                # Apel & Apel Royal digabung 1 grup (target 50 SPG/hari).
+                target_label_key = (
+                    f"GRP::{target_group}"
+                    if target_group
+                    else f"BRD::{brand_key}"
+                )
                 target_key = (spg_key, work_date, target_label_key)
                 try:
                     target_spg = max(
@@ -9351,6 +9377,7 @@
 
     st.cache_data.clear()
     st.cache_resource.clear()
+    refresh_target_rules()
 
 
 def render_google_sheet_backup_controls():
@@ -11140,8 +11167,8 @@
             filtered_warkop_list = []
             if not df_master_excel.empty and col_kec_excel and col_warkop_excel:
                 mask = (
-                    df_master_excel[col_kec_excel].astype(str).str.strip().str.lower()
-                    == str(kecamatan_pilihan).strip().lower()
+                    df_master_excel[col_kec_excel].astype(str).map(_normalize_district_key)
+                    == _normalize_district_key(kecamatan_pilihan)
                 )
                 filtered_df_warkop = df_master_excel[mask]
                 if filtered_df_warkop.empty:
@@ -11165,325 +11192,335 @@
                         continue
                     filtered_warkop_list.append(w_item)
 
+            # Inisialisasi awal: variabel ini dipakai setelah cabang if/else
+            # (mis. render_address_box) sehingga harus selalu terdefinisi.
+            is_manual_lkk = False
+            manual_lkk_nama = ""
+            manual_lkk_alamat = ""
+            manual_lkk_status = VISIT_STATUS_WAJIB
+            similar_lkk_matches = []
+            nearby_lkk_matches = []
+            exact_lkk_duplicate = None
+            manual_lkk_polygon_result = None
+            nama_warkop_efektif = ""
+
             if not filtered_warkop_list:
                 st.info(
                     f"ℹ️ Semua warkop pada kategori **{filter_kategori_w}** di **{kecamatan_pilihan}** "
                     "sudah disimpan kontaknya hari ini, sudah mencapai batas "
-                    f"{MAX_KUNJUNGAN_LKK_PER_MINGGU}x kunjungan minggu ini, atau belum ada titik tersisa."
+                    f"{MAX_KUNJUNGAN_LKK_PER_MINGGU}x kunjungan minggu ini, atau belum ada titik tersisa. "
+                    "Ubah filter kategori, atau pilih **Tambah LKK baru** di bawah."
                 )
 
-                nama_warkop_manual = ""
-                status_warkop_terpilih = "-"
-                alamat_warkop_terpilih = "-"
-            else:
-                default_w_idx = 0
-                if locked_point_today and locked_point_today.get("warkop") in filtered_warkop_list:
-                    default_w_idx = filtered_warkop_list.index(locked_point_today["warkop"])
-
-                opsi_warkop_dengan_manual = filtered_warkop_list + [MANUAL_LKK_SENTINEL] 
-                nama_warkop_manual = st.selectbox(
-                    f"Warkop / LKK di {kecamatan_pilihan}",
-                    options=opsi_warkop_dengan_manual,
-                    index=default_w_idx,
-                    format_func=lambda w_name: (
-                        MANUAL_LKK_SENTINEL
-                        if w_name == MANUAL_LKK_SENTINEL
-                        else f"[{'WAJIB' if get_warkop_visit_status(st.session_state['kota_kab'], kecamatan_pilihan, w_name, status_map_sup) == VISIT_STATUS_WAJIB else 'OPSI'}] {w_name}"
-                    ),
-                    help="Pilih warkop yang ada, atau tambah LKK baru jika belum terdaftar.",
-                )
+
+            default_w_idx = 0
+            if locked_point_today and locked_point_today.get("warkop") in filtered_warkop_list:
+                default_w_idx = filtered_warkop_list.index(locked_point_today["warkop"])
+
+            opsi_warkop_dengan_manual = filtered_warkop_list + [MANUAL_LKK_SENTINEL] 
+            nama_warkop_manual = st.selectbox(
+                f"Warkop / LKK di {kecamatan_pilihan}",
+                options=opsi_warkop_dengan_manual,
+                index=default_w_idx,
+                format_func=lambda w_name: (
+                    MANUAL_LKK_SENTINEL
+                    if w_name == MANUAL_LKK_SENTINEL
+                    else f"[{'WAJIB' if get_warkop_visit_status(st.session_state['kota_kab'], kecamatan_pilihan, w_name, status_map_sup) == VISIT_STATUS_WAJIB else 'OPSI'}] {w_name}"
+                ),
+                help="Pilih warkop yang ada, atau tambah LKK baru jika belum terdaftar.",
+            )
 
 
-                is_manual_lkk = (nama_warkop_manual == MANUAL_LKK_SENTINEL)
-                manual_lkk_nama = ""
-                manual_lkk_alamat = ""
-                manual_lkk_status = VISIT_STATUS_WAJIB
-                similar_lkk_matches = []
-                nearby_lkk_matches = []
-                exact_lkk_duplicate = None
-                manual_lkk_polygon_result = None
+            is_manual_lkk = (nama_warkop_manual == MANUAL_LKK_SENTINEL)
+            manual_lkk_nama = ""
+            manual_lkk_alamat = ""
+            manual_lkk_status = VISIT_STATUS_WAJIB
+            similar_lkk_matches = []
+            nearby_lkk_matches = []
+            exact_lkk_duplicate = None
+            manual_lkk_polygon_result = None
 
-                if is_manual_lkk:
-                    st.markdown("##### ➕ Input LKK Baru")
+            if is_manual_lkk:
+                st.markdown("##### ➕ Input LKK Baru")
+                st.caption(
+                    f"LKK baru akan ditambahkan ke Master Warkop pada kecamatan "
+                    f"**{kecamatan_pilihan}** ({st.session_state['kota_kab']}). "
+                    "Nama/alamat akan dicek dari master; GPS harus berada dalam poligon "
+                    "kecamatan. Titik dalam radius "
+                    f"{LKK_DUPLICATE_DISTANCE_WARNING_METERS} m dari master meminta konfirmasi."
+                )
+                manual_lkk_nama = st.text_input(
+                    "Nama Warkop / LKK Baru",
+                    placeholder="Contoh: Warkop Barokah Jaya",
+                    key="sup_manual_lkk_nama",
+                ).strip()
+                manual_lkk_alamat = st.text_input(
+                    "Alamat Warkop / LKK Baru",
+                    placeholder="Contoh: Jl. Ngagel Tirto No. 10",
+                    key="sup_manual_lkk_alamat",
+                ).strip()
+                manual_lkk_status = st.radio(
+                    "Status Kunjungan LKK Baru",
+                    options=VISIT_STATUS_OPTIONS,
+                    index=0,
+                    horizontal=True,
+                    key="sup_manual_lkk_status",
+                )
+                if gps_available:
                     st.caption(
-                        f"LKK baru akan ditambahkan ke Master Warkop pada kecamatan "
-                        f"**{kecamatan_pilihan}** ({st.session_state['kota_kab']}). "
-                        "Nama/alamat akan dicek dari master; GPS harus berada dalam poligon "
-                        "kecamatan. Titik dalam radius "
-                        f"{LKK_DUPLICATE_DISTANCE_WARNING_METERS} m dari master meminta konfirmasi."
-                    )
-                    manual_lkk_nama = st.text_input(
-                        "Nama Warkop / LKK Baru",
-                        placeholder="Contoh: Warkop Barokah Jaya",
-                        key="sup_manual_lkk_nama",
-                    ).strip()
-                    manual_lkk_alamat = st.text_input(
-                        "Alamat Warkop / LKK Baru",
-                        placeholder="Contoh: Jl. Ngagel Tirto No. 10",
-                        key="sup_manual_lkk_alamat",
-                    ).strip()
-                    manual_lkk_status = st.radio(
-                        "Status Kunjungan LKK Baru",
-                        options=VISIT_STATUS_OPTIONS,
-                        index=0,
-                        horizontal=True,
-                        key="sup_manual_lkk_status",
+                        "Koordinat GPS saat ini: "
+                        f"{user_lat:.6f}, {user_lon:.6f} "
+                        f"(akurasi ±{akurasi_meter:.1f} m)."
                     )
-                    if gps_available:
-                        st.caption(
-                            "Koordinat GPS saat ini: "
-                            f"{user_lat:.6f}, {user_lon:.6f} "
-                            f"(akurasi ±{akurasi_meter:.1f} m)."
+                    manual_lkk_polygon_result = is_point_within_kecamatan(
+                        str(kecamatan_pilihan),
+                        user_lat,
+                        user_lon,
+                    )
+                    if manual_lkk_polygon_result is True:
+                        st.success(
+                            f"✅ Koordinat berada di dalam poligon {kecamatan_pilihan}."
                         )
-                        manual_lkk_polygon_result = is_point_within_kecamatan(
-                            str(kecamatan_pilihan),
-                            user_lat,
-                            user_lon,
+                    elif manual_lkk_polygon_result is False:
+                        st.error(
+                            f"❌ Koordinat GPS berada di luar poligon {kecamatan_pilihan}. "
+                            "LKK baru tidak dapat disimpan untuk sektor ini."
                         )
-                        if manual_lkk_polygon_result is True:
-                            st.success(
-                                f"✅ Koordinat berada di dalam poligon {kecamatan_pilihan}."
-                            )
-                        elif manual_lkk_polygon_result is False:
-                            st.error(
-                                f"❌ Koordinat GPS berada di luar poligon {kecamatan_pilihan}. "
-                                "LKK baru tidak dapat disimpan untuk sektor ini."
-                            )
-                        else:
-                            st.error(
-                                f"❌ Poligon {kecamatan_pilihan} tidak tersedia untuk verifikasi. "
-                                "LKK baru tidak dapat disimpan."
-                            )
                     else:
-                        st.warning(
-                            "Aktifkan izin lokasi/GPS pada browser dan tunggu "
-                            "sampai lokasi tersedia sebelum menyimpan LKK baru."
-                        )
-                    if manual_lkk_nama:
-                        exact_lkk_duplicate = find_exact_lkk_master_duplicate(
-                            df_master_excel,
-                            st.session_state["kota_kab"],
-                            str(kecamatan_pilihan),
-                            manual_lkk_nama,
-                            manual_lkk_alamat,
-                        )
-                        similar_lkk_matches = find_similar_lkk_master_names(
-                            df_master_excel,
-                            manual_lkk_nama,
-                            st.session_state["kota_kab"],
-                            str(kecamatan_pilihan),
-                        )
-                        if gps_available:
-                            nearby_lkk_matches = find_nearby_lkk_master_points(
-                                df_master_excel,
-                                user_lat,
-                                user_lon,
-                            )
-                    if exact_lkk_duplicate:
                         st.error(
-                            f"❌ **{exact_lkk_duplicate[0]}** dengan alamat yang sama sudah "
-                            "terdaftar pada master untuk kecamatan ini. Gunakan titik yang "
-                            "sudah terdaftar, jangan tambahkan ulang."
-                        )
-                    if similar_lkk_matches:
-                        matched_names = ", ".join(
-                            f"**{name}** ({similarity:.0%})"
-                            for name, similarity in similar_lkk_matches[:5]
-                        )
-                        st.warning(
-                            f"Nama **{manual_lkk_nama}** sama atau mirip dengan nama di master "
-                            f"untuk kecamatan ini: {matched_names}. Simpan hanya jika titik ini "
-                            "memang lokasi yang berbeda."
-                        )
-                    if nearby_lkk_matches:
-                        nearby_names = "; ".join(
-                            f"**{name}** ({distance:.0f} m"
-                            + (f", {address}" if address else "")
-                            + ")"
-                            for name, address, distance in nearby_lkk_matches[:5]
-                        )
-                        st.warning(
-                            "Koordinat GPS berjarak kurang dari "
-                            f"{LKK_DUPLICATE_DISTANCE_WARNING_METERS} m dari titik master: "
-                            f"{nearby_names}. Pastikan lokasi ini bukan warkop/LKK yang sama "
-                            "sebelum melanjutkan."
+                            f"❌ Poligon {kecamatan_pilihan} tidak tersedia untuk verifikasi. "
+                            "LKK baru tidak dapat disimpan."
                         )
                 else:
-                    status_warkop_terpilih = get_warkop_visit_status(
-                        st.session_state["kota_kab"], kecamatan_pilihan, nama_warkop_manual, status_map_sup
+                    st.warning(
+                        "Aktifkan izin lokasi/GPS pada browser dan tunggu "
+                        "sampai lokasi tersedia sebelum menyimpan LKK baru."
                     )
-                    alamat_warkop_terpilih = "-"
-                    if not df_master_excel.empty and col_warkop_excel and col_alamat_excel:
-                        match_row = df_master_excel[
-                            df_master_excel[col_warkop_excel].astype(str).str.strip() == str(nama_warkop_manual).strip()
-                        ]
-                        if not match_row.empty:
-                            alamat_warkop_terpilih = str(match_row.iloc[0][col_alamat_excel])
-
-                if is_manual_lkk:
-                    status_warkop_terpilih = manual_lkk_status
-                    alamat_warkop_terpilih = manual_lkk_alamat or "-"
-                    nama_warkop_efektif = manual_lkk_nama
-                else:
-                    nama_warkop_efektif = nama_warkop_manual
-
-                _sisa_kuota = MAX_KUNJUNGAN_LKK_PER_MINGGU - week_visit_counts.get(
-                    (
-                        kota_cf_sup,
-                        str(kecamatan_pilihan).strip().casefold(),
-                        str(nama_warkop_efektif).strip().casefold(),
-                    ),
-                    0,
-                )
-                st.caption(
-                    f"ℹ️ Sisa kuota kunjungan minggu ini untuk titik ini: **{max(_sisa_kuota, 0)}x** "
-                    f"(batas {MAX_KUNJUNGAN_LKK_PER_MINGGU}x per minggu, lintas semua supervisi)."
-                )
-
-                confirmation_state_key = "pending_lkk_duplicate_confirmation"
-                similarity_signature = None
-                duplicate_warning_present = bool(
-                    similar_lkk_matches or nearby_lkk_matches
-                )
-                if duplicate_warning_present:
-                    similarity_signature = _build_lkk_duplicate_confirmation_signature(
+                if manual_lkk_nama:
+                    exact_lkk_duplicate = find_exact_lkk_master_duplicate(
+                        df_master_excel,
                         st.session_state["kota_kab"],
                         str(kecamatan_pilihan),
                         manual_lkk_nama,
                         manual_lkk_alamat,
-                        similar_lkk_matches,
-                        nearby_lkk_matches,
                     )
-                pending_similarity_signature = st.session_state.get(
-                    confirmation_state_key
+                    similar_lkk_matches = find_similar_lkk_master_names(
+                        df_master_excel,
+                        manual_lkk_nama,
+                        st.session_state["kota_kab"],
+                        str(kecamatan_pilihan),
+                    )
+                    if gps_available:
+                        nearby_lkk_matches = find_nearby_lkk_master_points(
+                            df_master_excel,
+                            user_lat,
+                            user_lon,
+                        )
+                if exact_lkk_duplicate:
+                    st.error(
+                        f"❌ **{exact_lkk_duplicate[0]}** dengan alamat yang sama sudah "
+                        "terdaftar pada master untuk kecamatan ini. Gunakan titik yang "
+                        "sudah terdaftar, jangan tambahkan ulang."
+                    )
+                if similar_lkk_matches:
+                    matched_names = ", ".join(
+                        f"**{name}** ({similarity:.0%})"
+                        for name, similarity in similar_lkk_matches[:5]
+                    )
+                    st.warning(
+                        f"Nama **{manual_lkk_nama}** sama atau mirip dengan nama di master "
+                        f"untuk kecamatan ini: {matched_names}. Simpan hanya jika titik ini "
+                        "memang lokasi yang berbeda."
+                    )
+                if nearby_lkk_matches:
+                    nearby_names = "; ".join(
+                        f"**{name}** ({distance:.0f} m"
+                        + (f", {address}" if address else "")
+                        + ")"
+                        for name, address, distance in nearby_lkk_matches[:5]
+                    )
+                    st.warning(
+                        "Koordinat GPS berjarak kurang dari "
+                        f"{LKK_DUPLICATE_DISTANCE_WARNING_METERS} m dari titik master: "
+                        f"{nearby_names}. Pastikan lokasi ini bukan warkop/LKK yang sama "
+                        "sebelum melanjutkan."
+                    )
+            else:
+                status_warkop_terpilih = get_warkop_visit_status(
+                    st.session_state["kota_kab"], kecamatan_pilihan, nama_warkop_manual, status_map_sup
                 )
-                if pending_similarity_signature and (
-                    pending_similarity_signature != similarity_signature
-                ):
-                    st.session_state.pop(confirmation_state_key, None)
-                    pending_similarity_signature = None
-                confirmation_pending = (
-                    duplicate_warning_present
-                    and pending_similarity_signature == similarity_signature
+                alamat_warkop_terpilih = "-"
+                if not df_master_excel.empty and col_warkop_excel and col_alamat_excel:
+                    match_row = df_master_excel[
+                        df_master_excel[col_warkop_excel].astype(str).str.strip() == str(nama_warkop_manual).strip()
+                    ]
+                    if not match_row.empty:
+                        alamat_warkop_terpilih = str(match_row.iloc[0][col_alamat_excel])
+
+            if is_manual_lkk:
+                status_warkop_terpilih = manual_lkk_status
+                alamat_warkop_terpilih = manual_lkk_alamat or "-"
+                nama_warkop_efektif = manual_lkk_nama
+            else:
+                nama_warkop_efektif = nama_warkop_manual
+
+            _sisa_kuota = MAX_KUNJUNGAN_LKK_PER_MINGGU - week_visit_counts.get(
+                (
+                    kota_cf_sup,
+                    str(kecamatan_pilihan).strip().casefold(),
+                    str(nama_warkop_efektif).strip().casefold(),
+                ),
+                0,
+            )
+            st.caption(
+                f"ℹ️ Sisa kuota kunjungan minggu ini untuk titik ini: **{max(_sisa_kuota, 0)}x** "
+                f"(batas {MAX_KUNJUNGAN_LKK_PER_MINGGU}x per minggu, lintas semua supervisi)."
+            )
+
+            confirmation_state_key = "pending_lkk_duplicate_confirmation"
+            similarity_signature = None
+            duplicate_warning_present = bool(
+                similar_lkk_matches or nearby_lkk_matches
+            )
+            if duplicate_warning_present:
+                similarity_signature = _build_lkk_duplicate_confirmation_signature(
+                    st.session_state["kota_kab"],
+                    str(kecamatan_pilihan),
+                    manual_lkk_nama,
+                    manual_lkk_alamat,
+                    similar_lkk_matches,
+                    nearby_lkk_matches,
                 )
+            pending_similarity_signature = st.session_state.get(
+                confirmation_state_key
+            )
+            if pending_similarity_signature and (
+                pending_similarity_signature != similarity_signature
+            ):
+                st.session_state.pop(confirmation_state_key, None)
+                pending_similarity_signature = None
+            confirmation_pending = (
+                duplicate_warning_present
+                and pending_similarity_signature == similarity_signature
+            )
 
-                if confirmation_pending:
-                    st.warning(
-                        "Ada indikasi nama mirip atau koordinat berdekatan dengan titik master. "
-                        "Pastikan lokasi ini memang berbeda sebelum melanjutkan."
-                    )
-                    confirm_col, cancel_col = st.columns(2)
-                    with confirm_col:
-                        save_requested = st.button(
-                            "✅ Ya, tetap tambahkan",
-                            type="primary",
-                            width="stretch",
-                            key="btn_confirm_similar_lkk",
-                        )
-                    with cancel_col:
-                        cancel_confirmation = st.button(
-                            "Batal",
-                            width="stretch",
-                            key="btn_cancel_similar_lkk",
-                        )
-                    if cancel_confirmation:
-                        st.session_state.pop(confirmation_state_key, None)
-                        st.rerun()
-                else:
+            if confirmation_pending:
+                st.warning(
+                    "Ada indikasi nama mirip atau koordinat berdekatan dengan titik master. "
+                    "Pastikan lokasi ini memang berbeda sebelum melanjutkan."
+                )
+                confirm_col, cancel_col = st.columns(2)
+                with confirm_col:
                     save_requested = st.button(
-                        "🔒 Save Titik LKK (Buka Akses Input SPG)",
+                        "✅ Ya, tetap tambahkan",
                         type="primary",
                         width="stretch",
-                        key="btn_save_lock_lkk",
+                        key="btn_confirm_similar_lkk",
+                    )
+                with cancel_col:
+                    cancel_confirmation = st.button(
+                        "Batal",
+                        width="stretch",
+                        key="btn_cancel_similar_lkk",
                     )
+                if cancel_confirmation:
+                    st.session_state.pop(confirmation_state_key, None)
+                    st.rerun()
+            else:
+                save_requested = st.button(
+                    "🔒 Save Titik LKK (Buka Akses Input SPG)",
+                    type="primary",
+                    width="stretch",
+                    key="btn_save_lock_lkk",
+                )
 
-                if save_requested:
-                    if nama_warkop_manual == MANUAL_LKK_SENTINEL and not manual_lkk_nama:
-                        st.error("❌ Nama LKK baru wajib diisi sebelum Save.")
-                    elif is_manual_lkk and not gps_available:
-                        st.error(
-                            "❌ Titik LKK baru belum disimpan karena lokasi GPS tidak tersedia. "
-                            "Izinkan akses lokasi lalu coba lagi."
-                        )
-                    elif is_manual_lkk and manual_lkk_polygon_result is not True:
-                        st.error(
-                            "❌ LKK baru hanya dapat disimpan jika koordinat GPS terverifikasi "
-                            f"di dalam poligon {kecamatan_pilihan}."
-                        )
-                    elif is_manual_lkk and exact_lkk_duplicate:
+            if save_requested:
+                if nama_warkop_manual == MANUAL_LKK_SENTINEL and not manual_lkk_nama:
+                    st.error("❌ Nama LKK baru wajib diisi sebelum Save.")
+                elif is_manual_lkk and not gps_available:
+                    st.error(
+                        "❌ Titik LKK baru belum disimpan karena lokasi GPS tidak tersedia. "
+                        "Izinkan akses lokasi lalu coba lagi."
+                    )
+                elif is_manual_lkk and manual_lkk_polygon_result is not True:
+                    st.error(
+                        "❌ LKK baru hanya dapat disimpan jika koordinat GPS terverifikasi "
+                        f"di dalam poligon {kecamatan_pilihan}."
+                    )
+                elif is_manual_lkk and exact_lkk_duplicate:
+                    st.error(
+                        "❌ LKK dengan nama dan alamat tersebut sudah terdaftar. "
+                        "Pilih titik master yang ada, jangan menambahkannya ulang."
+                    )
+                elif duplicate_warning_present and not confirmation_pending:
+                    st.session_state[confirmation_state_key] = similarity_signature
+                    st.rerun()
+                else:
+                    st.session_state.pop(confirmation_state_key, None)
+                    lock_key = (
+                        str(st.session_state.get("kota_kab", "")).strip().casefold(),
+                        str(kecamatan_pilihan).strip().casefold(),
+                        str(nama_warkop_efektif).strip().casefold(),
+                    )
+                    # Baca ulang CSV tepat sebelum save untuk memperkecil race condition antar-sesi
+                    fresh_counts = get_visit_count_warkop_in_week(
+                        target_date=(datetime.utcnow() + timedelta(hours=7)).date(),
+                    )
+                    if fresh_counts.get(lock_key, 0) >= MAX_KUNJUNGAN_LKK_PER_MINGGU:
                         st.error(
-                            "❌ LKK dengan nama dan alamat tersebut sudah terdaftar. "
-                            "Pilih titik master yang ada, jangan menambahkannya ulang."
+                            f"❌ Warkop **{str(nama_warkop_efektif).strip()}** sudah dikunjungi "
+                            f"**{MAX_KUNJUNGAN_LKK_PER_MINGGU}x** pada minggu ini. "
+                            "Pilih titik LKK lain atau tunggu minggu berikutnya."
                         )
-                    elif duplicate_warning_present and not confirmation_pending:
-                        st.session_state[confirmation_state_key] = similarity_signature
-                        st.rerun()
                     else:
-                        st.session_state.pop(confirmation_state_key, None)
-                        lock_key = (
-                            str(st.session_state.get("kota_kab", "")).strip().casefold(),
-                            str(kecamatan_pilihan).strip().casefold(),
-                            str(nama_warkop_efektif).strip().casefold(),
-                        )
-                        # Baca ulang CSV tepat sebelum save untuk memperkecil race condition antar-sesi
-                        fresh_counts = get_visit_count_warkop_in_week(
-                            target_date=(datetime.utcnow() + timedelta(hours=7)).date(),
-                        )
-                        if fresh_counts.get(lock_key, 0) >= MAX_KUNJUNGAN_LKK_PER_MINGGU:
-                            st.error(
-                                f"❌ Warkop **{str(nama_warkop_efektif).strip()}** sudah dikunjungi "
-                                f"**{MAX_KUNJUNGAN_LKK_PER_MINGGU}x** pada minggu ini. "
-                                "Pilih titik LKK lain atau tunggu minggu berikutnya."
+                        if is_manual_lkk:
+                            appended = append_new_lkk_to_master(
+                                kota=st.session_state["kota_kab"],
+                                kecamatan=str(kecamatan_pilihan).strip(),
+                                nama_warkop=manual_lkk_nama,
+                                alamat=manual_lkk_alamat,
+                                latitude=user_lat,
+                                longitude=user_lon,
+                                allow_duplicate=confirmation_pending,
                             )
-                        else:
+                            if not appended:
+                                st.error(
+                                    f"❌ Gagal menambahkan LKK baru. Kemungkinan nama "
+                                    f"**{manual_lkk_nama}**, GPS tidak valid, atau file "
+                                    "master tidak dapat disimpan."
+                                )
+                                st.stop()
+                        saved_lock = save_locked_lkk_point(
+                            team_name=st.session_state["user_spg"],
+                            point_info={
+                                "kota": st.session_state["kota_kab"],
+                                "kecamatan": str(kecamatan_pilihan).strip(),
+                                "warkop": str(nama_warkop_efektif).strip(),
+                                "alamat": alamat_warkop_terpilih,
+                                "status_kunjungan": status_warkop_terpilih,
+                                "nama_supervisi": st.session_state.get(
+                                    "nama_supervisi_aktif", ""
+                                ),
+                                "latitude": user_lat if gps_available else None,
+                                "longitude": user_lon if gps_available else None,
+                                "akurasi_meter": (
+                                    akurasi_meter if gps_available else None
+                                ),
+                            },
+                        )
+                        if saved_lock:
                             if is_manual_lkk:
-                                appended = append_new_lkk_to_master(
-                                    kota=st.session_state["kota_kab"],
-                                    kecamatan=str(kecamatan_pilihan).strip(),
-                                    nama_warkop=manual_lkk_nama,
-                                    alamat=manual_lkk_alamat,
-                                    latitude=user_lat,
-                                    longitude=user_lon,
-                                    allow_duplicate=confirmation_pending,
+                                st.success(
+                                    f"✅ LKK baru **{manual_lkk_nama}** ({kecamatan_pilihan}) "
+                                    f"berhasil ditambahkan ke Master Warkop & di-lock untuk SPG!"
                                 )
-                                if not appended:
-                                    st.error(
-                                        f"❌ Gagal menambahkan LKK baru. Kemungkinan nama "
-                                        f"**{manual_lkk_nama}**, GPS tidak valid, atau file "
-                                        "master tidak dapat disimpan."
-                                    )
-                                    st.stop()
-                            saved_lock = save_locked_lkk_point(
-                                team_name=st.session_state["user_spg"],
-                                point_info={
-                                    "kota": st.session_state["kota_kab"],
-                                    "kecamatan": str(kecamatan_pilihan).strip(),
-                                    "warkop": str(nama_warkop_efektif).strip(),
-                                    "alamat": alamat_warkop_terpilih,
-                                    "status_kunjungan": status_warkop_terpilih,
-                                    "nama_supervisi": st.session_state.get(
-                                        "nama_supervisi_aktif", ""
-                                    ),
-                                    "latitude": user_lat if gps_available else None,
-                                    "longitude": user_lon if gps_available else None,
-                                    "akurasi_meter": (
-                                        akurasi_meter if gps_available else None
-                                    ),
-                                },
-                            )
-                            if saved_lock:
-                                if is_manual_lkk:
-                                    st.success(
-                                        f"✅ LKK baru **{manual_lkk_nama}** ({kecamatan_pilihan}) "
-                                        f"berhasil ditambahkan ke Master Warkop & di-lock untuk SPG!"
-                                    )
-                                else:
-                                    st.success(
-                                        f"✅ Titik LKK **{str(nama_warkop_manual).strip()}** "
-                                        f"({kecamatan_pilihan} • **{status_warkop_terpilih}**) "
-                                        "berhasil di-save & di-lock!"
-                                    )
-                                st.rerun()
+                            else:
+                                st.success(
+                                    f"✅ Titik LKK **{str(nama_warkop_manual).strip()}** "
+                                    f"({kecamatan_pilihan} • **{status_warkop_terpilih}**) "
+                                    "berhasil di-save & di-lock!"
+                                )
+                            st.rerun()
 
             render_address_box(
                 kecamatan_pilihan,
@@ -12009,21 +12046,22 @@
                 help="Klik kotak ini lalu langsung ketik kata kunci merek rokok (misal: Surya, 76, Mild, Vape).",
             )
 
-            rokok_asal_bumo_manual = ""
-            if bumo_selected == BUMO_MANUAL_SENTINEL:
-                rokok_asal_bumo_manual = st.text_input(
-                    "✍️ Ketik Nama Rokok Asal (Jika tidak ada di daftar)",
-                    value=default_bumo_manual,
-                    placeholder="Contoh: Rokok Lokal / Merek Baru",
-                    key=f"spg_bumo_manual_{spg_nonce}",
-                )
-
-            rokok_asal_bumo = (
-                rokok_asal_bumo_manual.strip()
-                if bumo_selected == BUMO_MANUAL_SENTINEL
-                else str(bumo_selected or "").strip()
+            # Di dalam st.form widget tidak memicu rerun sebelum submit, sehingga
+            # input manual harus selalu tampil (bukan bergantung pada pilihan selectbox).
+            rokok_asal_bumo_manual = st.text_input(
+                "✍️ Rokok Asal tidak ada di daftar? Ketik manual di sini",
+                value=default_bumo_manual,
+                placeholder="Contoh: Rokok Lokal / Merek Baru (kosongkan jika memilih dari daftar)",
+                key=f"spg_bumo_manual_{spg_nonce}",
             )
 
+            if bumo_selected == BUMO_MANUAL_SENTINEL or (
+                not str(bumo_selected or "").strip() and rokok_asal_bumo_manual.strip()
+            ):
+                rokok_asal_bumo = rokok_asal_bumo_manual.strip()
+            else:
+                rokok_asal_bumo = str(bumo_selected or "").strip()
+
             col_btn1, col_btn2 = st.columns(2)
             with col_btn1:
                 btn_save_draft = st.form_submit_button(
--- /mnt/user-data/uploads/evaluation.py	2026-12-12 12:08:12.349724887 +0700
+++ evaluation.py	2026-12-12 17:55:21.294535468 +0700
@@ -41,7 +41,7 @@
         st.caption(f"📋 {title}")
     with col_btn:
         label = "🙈 Unview Tabel" if is_visible else "👁️ View Tabel"
-        if st.button(label, key=f"btn_toggle_{state_key}", use_container_width=True):
+        if st.button(label, key=f"btn_toggle_{state_key}", width="stretch"):
             st.session_state[state_key] = not is_visible
             st.rerun()
     if st.session_state.get(state_key, False):
@@ -341,7 +341,10 @@
     if df_supervisi is None or df_supervisi.empty:
         return pd.DataFrame()
     work = df_supervisi.copy()
-    work["Waktu_Dt"] = pd.to_datetime(work["Waktu"], errors="coerce")
+    work["Waktu_Dt"] = pd.to_datetime(
+        work["Waktu"].astype(str).str.replace(r"\s*\(WIB\)\s*$", "", regex=True),
+        errors="coerce",
+    )
     work["Warkop_LKK"] = work["Warkop_LKK"].fillna("").astype(str).str.strip()
     work = work[
         work["Waktu_Dt"].notna()
@@ -349,7 +352,15 @@
     ]
     if work.empty:
         return pd.DataFrame()
-    work["Minggu"] = work["Waktu_Dt"].dt.to_period("W").astype(str)
+    # Minggu Sabtu–Jumat, sama dengan _custom_week_ending() di reportspg.py
+    # (dasar kuota 2x kunjungan LKK per minggu).
+    week_end = work["Waktu_Dt"].dt.normalize() + pd.to_timedelta(
+        (4 - work["Waktu_Dt"].dt.weekday) % 7, unit="D"
+    )
+    week_start = week_end - pd.Timedelta(days=6)
+    work["Minggu"] = (
+        week_start.dt.strftime("%Y-%m-%d") + "/" + week_end.dt.strftime("%Y-%m-%d")
+    )
     grouped = (
         work.groupby(["Minggu", "Warkop_LKK"], dropna=False)
         .size().reset_index(name="Jumlah_Kunjungan")
@@ -390,6 +401,15 @@
         work["_city_key"] = work["Kota_Kab"].map(_normalize_name)
         work["_district_key"] = work["Kecamatan"].map(_normalize_name)
         work["_warkop_key"] = work["Warkop_LKK"].map(_normalize_name)
+        if "Tanggal_Date" in work.columns:
+            visit_dt = pd.to_datetime(work["Tanggal_Date"], errors="coerce")
+        else:
+            waktu = work.get("Waktu", pd.Series("", index=work.index))
+            visit_dt = pd.to_datetime(
+                waktu.astype(str).str.replace(r"\s*\(WIB\)\s*$", "", regex=True),
+                errors="coerce",
+            )
+        work["_visit_date"] = visit_dt.dt.date
         return work
 
     sales = prepare_source(df_sales)
@@ -445,7 +465,8 @@
     if sales_agg.empty and contacts_agg.empty:
         return pd.DataFrame(columns=display_columns + [
             "Transaksi_Pembelian", "Total_Bungkus", "Kontak_Konsumen",
-            "Success_Rate_Persen",
+            "Success_Rate_Persen", "Jumlah_Kunjungan",
+            "Rata2_Transaksi_per_Kunjungan",
         ])
 
     result = sales_agg.merge(
@@ -470,6 +491,34 @@
         .mul(100)
         .round(1)
     )
+    # Jumlah kunjungan = jumlah hari berbeda tim mengunjungi titik LKK tersebut
+    # (gabungan tanggal transaksi SPG dan tanggal kontak supervisi) pada rentang terpilih.
+    visit_frames = [
+        frame[key_columns + ["_visit_date"]]
+        for frame in (sales, contacts)
+        if not frame.empty
+    ]
+    if visit_frames:
+        visit_counts = (
+            pd.concat(visit_frames, ignore_index=True)
+            .dropna(subset=["_visit_date"])
+            .drop_duplicates()
+            .groupby(key_columns, dropna=False)
+            .size()
+            .rename("Jumlah_Kunjungan")
+            .reset_index()
+        )
+        result = result.merge(visit_counts, on=key_columns, how="left")
+    else:
+        result["Jumlah_Kunjungan"] = 0
+    result["Jumlah_Kunjungan"] = (
+        pd.to_numeric(result["Jumlah_Kunjungan"], errors="coerce").fillna(0).astype(int)
+    )
+    result["Rata2_Transaksi_per_Kunjungan"] = (
+        result["Transaksi_Pembelian"]
+        .div(result["Jumlah_Kunjungan"].where(result["Jumlah_Kunjungan"].ne(0)))
+        .round(1)
+    )
     return result[
         display_columns
         + [
@@ -477,6 +526,8 @@
             "Total_Bungkus",
             "Kontak_Konsumen",
             "Success_Rate_Persen",
+            "Jumlah_Kunjungan",
+            "Rata2_Transaksi_per_Kunjungan",
         ]
     ].sort_values(
         ["Total_Bungkus", "Transaksi_Pembelian"],
@@ -492,7 +543,9 @@
     st.markdown("### 🎯 Success Rate Penjualan vs Kontak Konsumen per Titik LKK")
     st.caption(
         "Dibandingkan per team dan titik LKK. Success rate = transaksi pembelian "
-        "dibagi jumlah kontak konsumen supervisi; total bungkus menggabungkan semua brand."
+        "dibagi jumlah kontak konsumen supervisi; total bungkus menggabungkan semua brand. "
+        "Jumlah Kunjungan = jumlah hari titik dikunjungi pada rentang terpilih; "
+        "Rata2 Transaksi / Kunjungan = transaksi pembelian dibagi jumlah kunjungan."
     )
 
     report = _build_lkk_success_rate(df_sales, df_supervisi)
@@ -545,6 +598,8 @@
             "Transaksi_Pembelian": "Transaksi Pembelian",
             "Total_Bungkus": "Total Bungkus (Semua Brand)",
             "Kontak_Konsumen": "Kontak Konsumen",
+            "Jumlah_Kunjungan": "Jumlah Kunjungan",
+            "Rata2_Transaksi_per_Kunjungan": "Rata2 Transaksi / Kunjungan",
         }
     )
     st.markdown("#### 🏆 Top 10 Titik LKK berdasarkan Total Penjualan")
@@ -559,9 +614,11 @@
                 "Total Bungkus (Semua Brand)",
                 "Kontak Konsumen",
                 "Success Rate",
+                "Jumlah Kunjungan",
+                "Rata2 Transaksi / Kunjungan",
             ]
         ],
-        use_container_width=True,
+        width="stretch",
         hide_index=True,
     )
 
@@ -574,6 +631,8 @@
             "Transaksi_Pembelian": "Transaksi Pembelian",
             "Total_Bungkus": "Total Bungkus (Semua Brand)",
             "Kontak_Konsumen": "Kontak Konsumen",
+            "Jumlah_Kunjungan": "Jumlah Kunjungan",
+            "Rata2_Transaksi_per_Kunjungan": "Rata2 Transaksi / Kunjungan",
         }
     )
     _render_toggle_table(
@@ -587,11 +646,13 @@
                 "Total Bungkus (Semua Brand)",
                 "Kontak Konsumen",
                 "Success Rate",
+                "Jumlah Kunjungan",
+                "Rata2 Transaksi / Kunjungan",
             ]
         ],
         "eval_tbl_lkk_success_rate",
         "Data Lengkap Success Rate per Titik LKK",
-        use_container_width=True,
+        width="stretch",
         hide_index=True,
     )
 # ---------------------------------------------------------------------------
@@ -873,7 +934,7 @@
                 st.bar_chart(
                     quarter_summary.set_index("Interval")["Total_Bungkus"],
                     color="#ad3540",
-                    use_container_width=True,
+                    width="stretch",
                 )
                 quarter_display = quarter_summary.copy()
                 quarter_display["Persentase_Kontribusi"] = (
@@ -889,12 +950,12 @@
     with tab2:
         st.bar_chart(
             _chart_jam_efektif(summary, "Jumlah_Transaksi"),
-            color="#547f91", use_container_width=True,
+            color="#547f91", width="stretch",
         )
     with tab3:
         st.line_chart(
             _chart_jam_efektif(summary, "Rata2_Bungkus_per_Transaksi"),
-            color="#16a34a", use_container_width=True,
+            color="#16a34a", width="stretch",
         )
 
     display = summary.copy()
@@ -905,7 +966,7 @@
         display,
         f"{state_prefix}_table_{selected}",
         "Tabel Ringkasan per Interval Jam",
-        use_container_width=True, hide_index=True,
+        width="stretch", hide_index=True,
     )
 
     st.markdown("**Insight cepat (3 jam teratas):**")
@@ -1047,7 +1108,7 @@
             _render_toggle_table(
                 df_hadir, "eval_tbl_kehadiran",
                 "Tabel Kehadiran vs Jadwal",
-                use_container_width=True, hide_index=True,
+                width="stretch", hide_index=True,
             )
     else:
         st.info("Tidak ada data jadwal pada rentang tanggal ini.")
@@ -1062,7 +1123,7 @@
         _render_toggle_table(
             df_jam, "eval_tbl_jam_kerja",
             "Tabel Jam Kerja SPG",
-            use_container_width=True, hide_index=True,
+            width="stretch", hide_index=True,
         )
 
     # 3. Durasi Kunjungan
@@ -1086,7 +1147,7 @@
         _render_toggle_table(
             df_durasi, "eval_tbl_durasi",
             "Tabel Durasi Kunjungan",
-            use_container_width=True, hide_index=True,
+            width="stretch", hide_index=True,
         )
 
     # 4. Batas Kunjungan LKK
@@ -1105,7 +1166,7 @@
         _render_toggle_table(
             df_lkk, "eval_tbl_lkk",
             "Tabel Batas Kunjungan LKK",
-            use_container_width=True, hide_index=True,
+            width="stretch", hide_index=True,
         )
 
 
@@ -1427,7 +1488,7 @@
         _render_toggle_table(
             df_gps, "eval_tbl_gps",
             "Tabel GPS Kosong",
-            use_container_width=True, hide_index=True,
+            width="stretch", hide_index=True,
         )
 
     # 2. Entry luar jam
@@ -1440,7 +1501,7 @@
         _render_toggle_table(
             df_jam, "eval_tbl_jam",
             "Tabel Entry Luar Jam",
-            use_container_width=True, hide_index=True,
+            width="stretch", hide_index=True,
         )
 
     # 3. Duplikat No HP
@@ -1453,7 +1514,7 @@
         _render_toggle_table(
             df_dup, "eval_tbl_dup",
             "Tabel Duplikat No HP",
-            use_container_width=True, hide_index=True,
+            width="stretch", hide_index=True,
         )
 
     # 4. No HP invalid
@@ -1466,7 +1527,7 @@
         _render_toggle_table(
             df_hp, "eval_tbl_hp",
             "Tabel No HP Tidak Wajar",
-            use_container_width=True, hide_index=True,
+            width="stretch", hide_index=True,
         )
 
     # 5. Entry bertumpuk
@@ -1479,7 +1540,7 @@
         _render_toggle_table(
             df_tumpuk, "eval_tbl_tumpuk",
             "Tabel Entry Bertumpuk",
-            use_container_width=True, hide_index=True,
+            width="stretch", hide_index=True,
         )
 
     # 6. Brand tidak terdaftar
@@ -1492,7 +1553,7 @@
         _render_toggle_table(
             df_brand, "eval_tbl_brand",
             "Tabel Brand Tidak Terdaftar",
-            use_container_width=True, hide_index=True,
+            width="stretch", hide_index=True,
         )
 
     # 7. Warkop tidak terdaftar
@@ -1516,7 +1577,7 @@
         _render_toggle_table(
             df_wrk, "eval_tbl_wrk",
             "Tabel Warkop Tidak Terdaftar",
-            use_container_width=True, hide_index=True,
+            width="stretch", hide_index=True,
         )
 
 
--- /mnt/user-data/uploads/evaluation_advanced.py	2026-12-12 12:08:12.365724888 +0700
+++ evaluation_advanced.py	2026-12-12 17:55:42.474009967 +0700
@@ -30,8 +30,7 @@
   },
   "MLD Fresh Cola 16": {
     "target_spg": 40,
-    "target_team": 80,
-    "group": "D_Super"
+    "target_team": 80
   },
   "D.76 Apel Royal 12": {
     "target_spg": 50,
@@ -74,8 +73,7 @@
   },
   "LA Lights 16": {
     "target_spg": 40,
-    "target_team": 80,
-    "group": "LA_Family"
+    "target_team": 80
   },
   "LA Ice 16": {
     "target_spg": 40,
@@ -133,7 +131,7 @@
         st.caption(f"📋 {title}")
     with col_btn:
         label = "🙈 Unview Tabel" if is_visible else "👁️ View Tabel"
-        if st.button(label, key=f"btn_toggle_{state_key}", use_container_width=True):
+        if st.button(label, key=f"btn_toggle_{state_key}", width="stretch"):
             st.session_state[state_key] = not is_visible
             st.rerun()
     if st.session_state.get(state_key, False):
@@ -774,6 +772,9 @@
     )
 
 
+FALLBACK_TARGET_SPG = 40
+
+
 def _try_import_reportspg():
     """Import fungsi dari reportspg secara aman (hindari circular import di top-level)."""
     try:
@@ -792,7 +793,16 @@
 
 
 def _load_master_target_brand() -> dict:
-    """Membaca master_target_brand.json jika ada, dengan fallback ke data master bawaan."""
+    """Membaca target master. Sumber utama: TARGET_RULES milik reportspg (yang
+    di-refresh setelah simpan/restore), agar angka sama dengan halaman lain.
+    Fallback: file master_target_brand.json, lalu data master bawaan."""
+    try:
+        import reportspg
+        live_rules = getattr(reportspg, "TARGET_RULES", None)
+        if isinstance(live_rules, dict) and live_rules:
+            return dict(live_rules)
+    except Exception:
+        pass
     candidate_paths = [
         Path("master_target_brand.json"),
         Path("data/master_target_brand.json"),
@@ -970,7 +980,7 @@
             "Skor_Efisiensi", "Rata2_Bungkus_per_Hari",
         ]],
         "eval_adv_tbl_top_efisiensi",
-        "Top 5 Efisiensi", use_container_width=True, hide_index=True,
+        "Top 5 Efisiensi", width="stretch", hide_index=True,
     )
 
     st.markdown("#### 🔻 Bottom 5 SPG (Perlu Coaching)")
@@ -980,14 +990,14 @@
             "Skor_Efisiensi", "Rata2_Bungkus_per_Hari",
         ]],
         "eval_adv_tbl_bottom_efisiensi",
-        "Bottom 5 Efisiensi", use_container_width=True, hide_index=True,
+        "Bottom 5 Efisiensi", width="stretch", hide_index=True,
     )
 
     st.markdown("#### 📊 Tabel Lengkap Produktivitas")
     _render_toggle_table(
         df_prod, "eval_adv_tbl_produktivitas",
         "Tabel Productivity per SPG",
-        use_container_width=True, hide_index=True,
+        width="stretch", hide_index=True,
     )
 
 
@@ -1040,6 +1050,69 @@
     )
 
 
+def build_target_per_spg_murni(df_sales: pd.DataFrame, start_date, end_date) -> pd.DataFrame:
+    """Target vs realisasi murni per SPG (tanpa kolom team & brand).
+
+    Target per hari = jumlah target_spg dari brand/grup unik yang dijual SPG
+    hari itu (brand satu grup dihitung sekali); target periode = jumlah target
+    harian pada hari SPG berjualan. Berbasis penjualan, bukan jadwal.
+    """
+    if df_sales is None or df_sales.empty:
+        return pd.DataFrame()
+
+    master_data = _load_master_target_brand()
+
+    work = df_sales.dropna(subset=["Tanggal_Date", "Nama_SPG"]).copy()
+    if work.empty:
+        return pd.DataFrame()
+    work["Jumlah_Bungkus"] = pd.to_numeric(work["Jumlah_Bungkus"], errors="coerce").fillna(0)
+
+    def _group_and_target(brand: str) -> tuple[str, int]:
+        entry = _get_brand_target_entry(master_data, str(brand)) or {}
+        group = str(entry.get("group") or "").strip()
+        if group == "Black_Siro_Kuro":
+            group = "Black_Matcha"
+        key = f"GRP::{group}" if group else f"BRD::{str(brand).strip().casefold()}"
+        target = entry.get("target_spg")
+        return key, int(target) if target is not None else FALLBACK_TARGET_SPG
+
+    brands = work["Brand_Rokok"].dropna().astype(str).str.strip().unique()
+    lookup = {b: _group_and_target(b) for b in brands}
+    work = work[work["Brand_Rokok"].astype(str).str.strip().isin(lookup)].copy()
+    work["_gkey"] = work["Brand_Rokok"].astype(str).str.strip().map(lambda b: lookup[b][0])
+    work["_gtarget"] = work["Brand_Rokok"].astype(str).str.strip().map(lambda b: lookup[b][1])
+
+    # Target per SPG per hari = jumlah target dari grup/brand unik yang dijual hari itu
+    # (brand satu grup dihitung sekali; bila target anggota grup berbeda, dipakai yang tertinggi).
+    per_day = (
+        work.groupby(["Nama_SPG", "Tanggal_Date", "_gkey"], dropna=False)["_gtarget"]
+        .max().reset_index()
+    )
+    target_by_day = per_day.groupby(["Nama_SPG", "Tanggal_Date"], as_index=False)["_gtarget"].sum()
+    target_by_day = target_by_day.rename(columns={"_gtarget": "Target_Harian"})
+
+    grouped = (
+        work.groupby("Nama_SPG", dropna=False)
+        .agg(
+            Realisasi_Bungkus=("Jumlah_Bungkus", "sum"),
+            Hari_Aktif=("Tanggal_Date", "nunique"),
+        )
+        .reset_index()
+    )
+    target_total = target_by_day.groupby("Nama_SPG", as_index=False)["Target_Harian"].sum().rename(
+        columns={"Target_Harian": "Target_Periode"}
+    )
+    grouped = grouped.merge(target_total, on="Nama_SPG", how="left")
+    grouped["Target_Periode"] = grouped["Target_Periode"].fillna(0).astype(int)
+    grouped["Pencapaian_%"] = (
+        grouped["Realisasi_Bungkus"] / grouped["Target_Periode"].replace(0, pd.NA) * 100
+    ).round(1)
+    grouped["Status"] = grouped["Pencapaian_%"].apply(
+        lambda v: "✅ Achieved" if pd.notna(v) and v >= 100 else "❌ Not Achieved"
+    )
+    return grouped.sort_values(["Pencapaian_%", "Realisasi_Bungkus"], ascending=[False, False])
+
+
 def render_target_per_spg(df_sales, start_date, end_date) -> None:
     st.markdown("### 🎯 Target vs Realisasi per SPG")
     st.caption(
@@ -1059,13 +1132,28 @@
     c2.metric("✅ Achieved", n_achieved)
     c3.metric("❌ Not Achieved", n_total - n_achieved)
 
-    st.markdown("#### 📊 Tabel Target vs Realisasi")
+    st.markdown("#### 📊 Tabel Target vs Realisasi (detail Team)")
     _render_toggle_table(
         df_target, "eval_adv_tbl_target_spg",
-        "Tabel Target per SPG",
-        use_container_width=True, hide_index=True,
+        "Tabel Target vs Realisasi (detail Team)",
+        width="stretch", hide_index=True,
     )
 
+    st.markdown("#### 👤 Tabel Target vs Realisasi Per SPG")
+    st.caption(
+        "Murni per SPG: semua team dan brand yang dijual digabung. Target = jumlah target "
+        "harian (brand satu grup dihitung sekali per hari) pada hari SPG berjualan."
+    )
+    df_target_spg = build_target_per_spg_murni(df_sales, start_date, end_date)
+    if df_target_spg.empty:
+        st.info("Belum ada data untuk tabel Target vs Realisasi per SPG.")
+    else:
+        _render_toggle_table(
+            df_target_spg, "eval_adv_tbl_target_spg_murni",
+            "Tabel Target vs Realisasi Per SPG",
+            width="stretch", hide_index=True,
+        )
+
     st.markdown("#### ⚠️ SPG yang Belum Mencapai Target")
     df_below = df_target[df_target["Status"].str.startswith("❌")]
     if df_below.empty:
@@ -1074,7 +1162,7 @@
         _render_toggle_table(
             df_below, "eval_adv_tbl_target_below",
             "Tabel SPG Belum Achieved",
-            use_container_width=True, hide_index=True,
+            width="stretch", hide_index=True,
         )
 
 
@@ -1595,14 +1683,14 @@
                 st.image(
                     png_bytes,
                     caption=f"Preview Tagihan • {selected_team} ({selected_week})",
-                    use_container_width=True,
+                    width="stretch",
                 )
                 st.download_button(
                     label="🖼️ Simpan Gambar Preview (.png)",
                     data=png_bytes,
                     file_name=f"preview_tagihan_{safe_team_tag}_{safe_week_tag}.png",
                     mime="image/png",
-                    use_container_width=True,
+                    width="stretch",
                     key="eval_adv_btn_dl_png_modal",
                 )
             else:
@@ -1611,7 +1699,7 @@
 
                 st.dataframe(
                     format_dataframe_dates_for_display(df_bill),
-                    use_container_width=True,
+                    width="stretch",
                     hide_index=True,
                 )
 
@@ -1622,14 +1710,14 @@
             st.image(
                 png_bytes,
                 caption=f"Preview Tagihan • {selected_team} ({selected_week})",
-                use_container_width=True,
+                width="stretch",
             )
             st.download_button(
                 label="🖼️ Simpan Gambar Preview (.png)",
                 data=png_bytes,
                 file_name=f"preview_tagihan_{safe_team_tag}_{safe_week_tag}.png",
                 mime="image/png",
-                use_container_width=True,
+                width="stretch",
                 key="eval_adv_btn_dl_png_fallback",
             )
 
@@ -1840,7 +1928,7 @@
         harian_filt,
         "eval_adv_tbl_harian_per_team",
         "Tabel Pencapaian Target Harian per Team",
-        use_container_width=True,
+        width="stretch",
         hide_index=True,
     )
 
@@ -1862,7 +1950,7 @@
         clicked_preview = st.button(
             "🧾 Preview Tagihan",
             key="eval_adv_btn_preview_tagihan",
-            use_container_width=True,
+            width="stretch",
         )
     with col_dl:
         st.download_button(
@@ -1870,7 +1958,7 @@
             data=billing_bytes,
             file_name=f"tagihan_harian_{safe_team_tag}_{safe_week_tag}.xlsx",
             mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
-            use_container_width=True,
+            width="stretch",
             key="eval_adv_btn_download_tagihan_harian_team",
         )
 
@@ -1966,7 +2054,7 @@
     _render_toggle_table(
         df_agg.sort_values("Total_Bungkus", ascending=False).head(10),
         "eval_adv_tbl_heatmap_top",
-        "Top 10 Titik", use_container_width=True, hide_index=True,
+        "Top 10 Titik", width="stretch", hide_index=True,
     )
 
 
@@ -2037,11 +2125,11 @@
         index="Tanggal_Date", columns="Promotor",
         values="Total_Bungkus", aggfunc="sum", fill_value=0,
     )
-    st.line_chart(pivot, use_container_width=True)
+    st.line_chart(pivot, width="stretch")
 
     st.markdown("#### 〰️ Moving Average 3 Hari (semua tim)")
     ma = df_trend.groupby("Tanggal_Date")["Total_Bungkus"].sum().rolling(3).mean()
-    st.line_chart(ma, use_container_width=True)
+    st.line_chart(ma, width="stretch")
 
     st.markdown("#### ⚖️ Perbandingan Periode Awal vs Akhir")
     df_cmp = build_period_comparison(df_sales)
@@ -2051,7 +2139,7 @@
         _render_toggle_table(
             df_cmp, "eval_adv_tbl_perbandingan",
             "Tabel Perbandingan Periode",
-            use_container_width=True, hide_index=True,
+            width="stretch", hide_index=True,
         )
 
 
@@ -2141,18 +2229,18 @@
 
     st.markdown("#### 👫 Gender × Brand (Jumlah Bungkus)")
     if not gender_brand.empty:
-        st.dataframe(gender_brand, use_container_width=True)
-        st.bar_chart(gender_brand.T, use_container_width=True)
+        st.dataframe(gender_brand, width="stretch")
+        st.bar_chart(gender_brand.T, width="stretch")
 
     st.markdown("#### 🎂 Range Umur × Brand (Jumlah Bungkus)")
     if not umur_brand.empty:
-        st.dataframe(umur_brand, use_container_width=True)
-        st.bar_chart(umur_brand.T, use_container_width=True)
+        st.dataframe(umur_brand, width="stretch")
+        st.bar_chart(umur_brand.T, width="stretch")
 
     st.markdown("#### 🏙️ Kota × Brand (Jumlah Bungkus)")
     if not kota_brand.empty:
-        st.dataframe(kota_brand, use_container_width=True)
-        st.bar_chart(kota_brand.T, use_container_width=True)
+        st.dataframe(kota_brand, width="stretch")
+        st.bar_chart(kota_brand.T, width="stretch")
 
 
 # ---------------------------------------------------------------------------
@@ -2226,12 +2314,12 @@
     _render_toggle_table(
         df_brand, "eval_adv_tbl_brand_perf",
         "Tabel Brand Performance",
-        use_container_width=True, hide_index=True,
+        width="stretch", hide_index=True,
     )
 
     st.markdown("#### 📊 Market Share Internal (%)")
     chart_data = df_brand.set_index("Brand_Rokok")["Market_Share_%"]
-    st.bar_chart(chart_data, use_container_width=True)
+    st.bar_chart(chart_data, width="stretch")
 
     st.markdown("#### 💀 Brand Tidak Pernah Terjual / Sangat Rendah")
     df_dead = df_brand[df_brand["Total_Bungkus"] <= 5]
@@ -2241,7 +2329,7 @@
         _render_toggle_table(
             df_dead, "eval_adv_tbl_dead_brand",
             "Tabel Brand Dead Stock",
-            use_container_width=True, hide_index=True,
+            width="stretch", hide_index=True,
         )
 
     st.markdown("#### 🔄 Analisis Rokok Asal BUMO")
@@ -2252,7 +2340,7 @@
         _render_toggle_table(
             df_bumo, "eval_adv_tbl_bumo",
             "Tabel Analisis BUMO",
-            use_container_width=True, hide_index=True,
+            width="stretch", hide_index=True,
         )
 
 
@@ -2366,7 +2454,7 @@
             data=st.session_state["excel_adv_bytes"],
             file_name=f"evaluasi_{start_date}_{end_date}.xlsx",
             mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
-            use_container_width=True,
+            width="stretch",
             key="btn_download_excel_adv",
         )
 
--- /mnt/user-data/uploads/schedule_entry.py	2026-12-12 12:08:12.865724918 +0700
+++ schedule_entry.py	2026-12-12 17:25:39.915882116 +0700
@@ -134,7 +134,7 @@
 DEFAULT_TARGET_RULES = {
     "D.Super 12": {"target_spg": 40, "target_team": 80, "group": "D_Super"},
     "D.Super Kretek 12": {"target_spg": 40, "target_team": 80, "group": "D_Super"},
-    "MLD Fresh Cola 16": {"target_spg": 40, "target_team": 80, "group": "D_Super"},
+    "MLD Fresh Cola 16": {"target_spg": 40, "target_team": 80},
     "D.76 Apel Royal 12": {"target_spg": 50, "target_team": 100, "group": "D_76_Apel"},
     "D.76 Apel 12": {"target_spg": 50, "target_team": 100, "group": "D_76_Apel"},
     "Djarum 76 Aksara 12": {"target_spg": 50, "target_team": 100},
@@ -143,7 +143,7 @@
     "Black Matcha Kuro 16": {"target_spg": 40, "target_team": 80, "group": "Black_Matcha"},
     "Forte Fuji Apple 20": {"target_spg": 30, "target_team": 60, "group": "Forte"},
     "Forte Hokkaido Melon 20": {"target_spg": 30, "target_team": 60, "group": "Forte"},
-    "LA Lights 16": {"target_spg": 40, "target_team": 80, "group": "LA_Family"},
+    "LA Lights 16": {"target_spg": 40, "target_team": 80},
     "LA Ice 16": {"target_spg": 40, "target_team": 80, "group": "LA_Family"},
     "LA Ice Purple Boost 16": {"target_spg": 40, "target_team": 80, "group": "LA_Family"},
     "LA Ice Mangoboost 16": {"target_spg": 40, "target_team": 80, "group": "LA_Family"},
@@ -161,7 +161,7 @@
     "D_76_Apel": "D.76 Apel & Apel Royal (Gabungan)",
     "Black_Matcha": "Black Matcha (Gabungan)",
     "Forte": "Forte (Gabungan)",
-    "LA_Family": "LA (Gabungan)",
+    "LA_Family": "LA Ice (Gabungan)",
     "Bold_Family": "Bold (Gabungan)",
     "Venue_Shamrock": "Venue_Shamrock (Gabungan)",
     
@@ -1844,7 +1844,7 @@
         submit = st.form_submit_button(
             "💾 Simpan Jadwal Mendadak",
             type="primary",
-            use_container_width=True,
+            width="stretch",
         )
 
     if not submit:
@@ -2004,7 +2004,7 @@
                 save_clicked = st.form_submit_button(
                     "💾 Simpan Perubahan",
                     type="primary",
-                    use_container_width=True,
+                    width="stretch",
                 )
 
             if save_clicked:
@@ -2291,9 +2291,9 @@
                             )
                         save_col, delete_col = st.columns(2)
                         with save_col:
-                            save_clicked = st.form_submit_button("💾 Simpan Perubahan", type="primary", use_container_width=True)
+                            save_clicked = st.form_submit_button("💾 Simpan Perubahan", type="primary", width="stretch")
                         with delete_col:
-                            delete_clicked = st.form_submit_button("🗑️ Hapus Jadwal Ini", use_container_width=True)
+                            delete_clicked = st.form_submit_button("🗑️ Hapus Jadwal Ini", width="stretch")
 
                     if save_clicked:
                         if not str(edited_district).strip():
@@ -2375,7 +2375,7 @@
             data=build_schedule_template_excel(template_anchor),
             file_name="Template Jadwal SPG.xlsx",
             mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
-            use_container_width=True,
+            width="stretch",
             key="download_schedule_template",
         )
 
@@ -2384,7 +2384,7 @@
             data=build_schedule_excel(schedule, details, city_col, district_col),
             file_name="Jadwal SPG.xlsx",
             mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
-            use_container_width=True,
+            width="stretch",
             key="download_current_schedule",
         )
 
@@ -2417,7 +2417,7 @@
                         uploaded_vehicles,
                         extra_payload=extra_payload,
                     ),
-                    use_container_width=True,
+                    width="stretch",
                     hide_index=True,
                 )
                 st.warning("Tindakan ini mengganti seluruh jadwal aktif dengan isi file di atas.")
