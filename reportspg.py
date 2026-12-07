def render_admin_map():
    import pydeck as pdk

    st.markdown("## 🗺️ Visualisasi Peta Rute & Poligon Kecamatan")
    st.caption(
        "Pantau urutan kunjungan, jam, rute perjalanan, dan batas wilayah poligon kecamatan "
        "berdasarkan filter Team SPG, Nama SPG, dan Tanggal."
    )

    df_peta_all = load_admin_dashboard_sales()
    layers_list = []
    view_state = None
    df_filtered_map = pd.DataFrame()
    mode_warna_titik = "Per Tanggal"
    tampilkan_label = False

    # ============================================================
    # FILTER (hanya jika ada data penjualan)
    # ============================================================
    if (
        not df_peta_all.empty
        and "Latitude" in df_peta_all.columns
        and "Longitude" in df_peta_all.columns
    ):
        df_peta_all = df_peta_all.copy()
        if "_Latitude_Num" in df_peta_all.columns:
            df_peta_all["Latitude"] = df_peta_all["_Latitude_Num"]
        else:
            df_peta_all["Latitude"] = pd.to_numeric(
                df_peta_all["Latitude"], errors="coerce"
            )

        if "_Longitude_Num" in df_peta_all.columns:
            df_peta_all["Longitude"] = df_peta_all["_Longitude_Num"]
        else:
            df_peta_all["Longitude"] = pd.to_numeric(
                df_peta_all["Longitude"], errors="coerce"
            )

        df_peta_all["Latitude"] = df_peta_all["Latitude"].map(
            lambda value: _normalize_map_coordinate(value, "latitude")
        )
        df_peta_all["Longitude"] = df_peta_all["Longitude"].map(
            lambda value: _normalize_map_coordinate(value, "longitude")
        )
        df_peta_all = df_peta_all.dropna(subset=["Latitude", "Longitude"])

        col_p1, col_p2, col_p3 = st.columns(3)
        with col_p1:
            list_team_filter = ["Semua Team"] + sorted(
                df_peta_all["Promotor"].dropna().astype(str).unique().tolist()
            )
            pilih_team = st.selectbox(
                "Filter Team SPG", list_team_filter, key="peta_filter_team"
            )
        with col_p2:
            list_spg_filter = ["Semua SPG"] + sorted(
                df_peta_all["Nama_SPG"].dropna().astype(str).unique().tolist()
            )
            pilih_spg = st.selectbox(
                "Filter Nama SPG", list_spg_filter, key="peta_filter_spg"
            )
        with col_p3:
            list_tgl_filter = ["Semua Tanggal"] + sorted(
                df_peta_all["Tanggal"].dropna().astype(str).unique().tolist(),
                reverse=True,
            )
            pilih_tgl = st.selectbox(
                "Filter Tanggal", list_tgl_filter, key="peta_filter_tgl"
            )

        df_filtered_map = df_peta_all.copy()
        if pilih_team != "Semua Team":
            df_filtered_map = df_filtered_map[
                df_filtered_map["Promotor"].astype(str) == pilih_team
            ]
        if pilih_spg != "Semua SPG":
            df_filtered_map = df_filtered_map[
                df_filtered_map["Nama_SPG"].astype(str) == pilih_spg
            ]
        if pilih_tgl != "Semua Tanggal":
            df_filtered_map = df_filtered_map[
                df_filtered_map["Tanggal"].astype(str) == pilih_tgl
            ]

        if "peta_toggle_label" not in st.session_state:
            st.session_state["peta_toggle_label"] = len(df_filtered_map) <= 100

        col_opt1, col_opt2 = st.columns([0.65, 0.35])
        with col_opt1:
            mode_warna_titik = st.selectbox(
                "Warna Titik Kunjungan",
                options=["Per Tanggal", "Per Nama SPG", "Seragam (Oranye)"],
                key="peta_warna_titik",
            )
        with col_opt2:
            st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
            tampilkan_label = st.checkbox(
                "Tampilkan label urutan & jam",
                key="peta_toggle_label",
            )

        relevant_kotas = []
        if not df_filtered_map.empty and "Kota_Kab" in df_filtered_map.columns:
            seen_kota = set()
            for raw_kota in df_filtered_map["Kota_Kab"].dropna().astype(str):
                cleaned_kota = raw_kota.strip()
                k_key = cleaned_kota.casefold()
                if cleaned_kota and k_key not in seen_kota:
                    seen_kota.add(k_key)
                    relevant_kotas.append(cleaned_kota)
        if not relevant_kotas:
            relevant_kotas = ["Surabaya", "Gresik"]

        kecamatan_dari_data = []
        if not df_filtered_map.empty and "Kecamatan" in df_filtered_map.columns:
            seen_kec = set()
            for raw_kec in df_filtered_map["Kecamatan"].dropna().astype(str):
                kc_clean = raw_kec.strip()
                if kc_clean and kc_clean != "-" and kc_clean.casefold() not in seen_kec:
                    seen_kec.add(kc_clean.casefold())
                    kecamatan_dari_data.append(kc_clean)

        opsi_kec_peta = []
        seen_opsi = set()
        for kota_name in relevant_kotas:
            for kc_item in get_geo_districts(kota_name):
                if kc_item.casefold() not in seen_opsi:
                    seen_opsi.add(kc_item.casefold())
                    opsi_kec_peta.append(kc_item)
        for kc_item in kecamatan_dari_data:
            if kc_item.casefold() not in seen_opsi:
                seen_opsi.add(kc_item.casefold())
                opsi_kec_peta.append(kc_item)

        default_kec_peta = [
            kc
            for kc in kecamatan_dari_data
            if any(kc.casefold() == op.casefold() for op in opsi_kec_peta)
        ]
        if not default_kec_peta and opsi_kec_peta:
            default_kec_peta = opsi_kec_peta[:3]

        if "peta_filter_kecamatan_geojson_pending" in st.session_state:
            st.session_state["peta_filter_kecamatan_geojson"] = [
                x
                for x in st.session_state.pop("peta_filter_kecamatan_geojson_pending")
                if x in opsi_kec_peta
            ]

        if "peta_filter_kecamatan_geojson" not in st.session_state:
            st.session_state["peta_filter_kecamatan_geojson"] = default_kec_peta
        else:
            st.session_state["peta_filter_kecamatan_geojson"] = [
                x
                for x in st.session_state["peta_filter_kecamatan_geojson"]
                if x in opsi_kec_peta
            ]

        col_poly_sel, col_poly_reset = st.columns([0.78, 0.22])
        with col_poly_sel:
            kecamatan_peta_terpilih = st.multiselect(
                "Poligon Kecamatan Ditampilkan (On-Demand)",
                options=opsi_kec_peta,
                key="peta_filter_kecamatan_geojson",
                help=(
                    "Pilih kecamatan yang ingin ditampilkan poligonnya. "
                    "Semakin banyak dipilih, semakin berat proses render."
                ),
            )
        with col_poly_reset:
            st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
            if st.button(
                "🔄 Reset Poligon",
                key="btn_reset_peta_polygon",
                use_container_width=True,
            ):
                st.session_state["peta_filter_kecamatan_geojson_pending"] = list(
                    default_kec_peta
                )
                st.rerun()

        if not kecamatan_peta_terpilih:
            st.caption(
                "ℹ️ Tidak ada kecamatan yang dipilih pada filter poligon—"
                "poligon tidak digambar (titik & rute tetap tampil)."
            )

        if len(kecamatan_peta_terpilih) > 8:
            st.warning(
                "⚠️ Anda memilih lebih dari 8 kecamatan. Render poligon mungkin lebih lambat."
            )
    else:
        st.info(
            "Belum ada data koordinat GPS yang terekam. Peta tetap menampilkan titik warkop."
        )
        relevant_kotas = ["Surabaya", "Gresik"]
        opsi_kec_peta = []
        seen_opsi = set()
        for kota_name in relevant_kotas:
            for kc_item in get_geo_districts(kota_name):
                if kc_item.casefold() not in seen_opsi:
                    seen_opsi.add(kc_item.casefold())
                    opsi_kec_peta.append(kc_item)

        if "peta_filter_kecamatan_geojson" not in st.session_state:
            st.session_state["peta_filter_kecamatan_geojson"] = opsi_kec_peta[:3]
        else:
            st.session_state["peta_filter_kecamatan_geojson"] = [
                x
                for x in st.session_state["peta_filter_kecamatan_geojson"]
                if x in opsi_kec_peta
            ]

        kecamatan_peta_terpilih = st.multiselect(
            "Poligon Kecamatan Ditampilkan (On-Demand)",
            options=opsi_kec_peta,
            key="peta_filter_kecamatan_geojson",
            help="Pilih kecamatan yang ingin ditampilkan poligonnya.",
        )

    # ============================================================
    # LAYER POLIGON
    # ============================================================
    polygon_kecamatan = tuple(kecamatan_peta_terpilih)
    polygon_signature = tuple(
        (
            name,
            (filepath := _resolve_kecamatan_filepath(name)),
            _file_mtime(filepath) if filepath else 0,
        )
        for name in polygon_kecamatan
    )
    features_gabungan = build_polygon_features(
        polygon_kecamatan,
        polygon_signature,
    )
    if features_gabungan:
        layers_list.append(
            pdk.Layer(
                "GeoJsonLayer",
                id="layer_poligon_kecamatan",
                data={"type": "FeatureCollection", "features": features_gabungan},
                stroked=True,
                filled=True,
                get_fill_color="properties.fill_color",
                get_line_color="properties.line_color",
                get_line_width=3,
                line_width_min_pixels=2,
                pickable=True,
                auto_highlight=True,
            )
        )
    elif kecamatan_peta_terpilih:
        st.warning(
            "⚠️ File GeoJSON untuk kecamatan terpilih tidak ditemukan atau kosong di folder `geojson_by_kecamatan/`."
        )

    # ============================================================
    # LAYER TITIK WARKOP PUTIH (data disiapkan di sini,
    # layer-nya ditambahkan PALING AKHIR agar di atas orange)
    # ============================================================
    df_warkop_titik = _load_warkop_titik_cached(
        WARKOP_GEOJSON_FILE,
        _file_mtime(WARKOP_GEOJSON_FILE),
    )

    tampilkan_semua_warkop = st.checkbox(
        "Tampilkan semua titik warkop (abaikan filter kecamatan)",
        value=not bool(kecamatan_peta_terpilih),
        key="chk_semua_warkop_peta",
    )

    if (
        not tampilkan_semua_warkop
        and kecamatan_peta_terpilih
        and not df_warkop_titik.empty
    ):
        sektor_set = {str(s).strip().casefold() for s in kecamatan_peta_terpilih}
        df_warkop_titik = df_warkop_titik[
            df_warkop_titik["Sektor"].str.strip().str.casefold().isin(sektor_set)
        ].copy()
    elif not df_warkop_titik.empty:
        df_warkop_titik = df_warkop_titik.copy()

    if not df_warkop_titik.empty:
        _wk_lat = pd.to_numeric(df_warkop_titik["Latitude"], errors="coerce")
        _wk_lon = pd.to_numeric(df_warkop_titik["Longitude"], errors="coerce")
        df_warkop_titik["Latitude"] = _wk_lat.map(
            lambda v: _normalize_map_coordinate(v, "latitude")
        )
        df_warkop_titik["Longitude"] = _wk_lon.map(
            lambda v: _normalize_map_coordinate(v, "longitude")
        )
        df_warkop_titik = df_warkop_titik.dropna(
            subset=["Latitude", "Longitude"]
        ).copy()

        if not df_warkop_titik.empty:
            _wk_lat_str = df_warkop_titik["Latitude"].map(lambda x: f"{x:.6f}")
            _wk_lon_str = df_warkop_titik["Longitude"].map(lambda x: f"{x:.6f}")
            df_warkop_titik["Koordinat_Str"] = _wk_lat_str + ", " + _wk_lon_str
            df_warkop_titik["Link_Google_Maps"] = (
                "https://www.google.com/maps/search/?api=1&query="
                + _wk_lat_str
                + ","
                + _wk_lon_str
            )
            nama_col = (
                "Nama"
                if "Nama" in df_warkop_titik.columns
                else df_warkop_titik.columns[0]
            )
            sektor_series = (
                df_warkop_titik["Sektor"].fillna("-")
                if "Sektor" in df_warkop_titik.columns
                else "-"
            )
            df_warkop_titik["Label_Titik"] = (
                "Warkop: " + df_warkop_titik[nama_col].fillna("-").astype(str)
            )
            df_warkop_titik["Tooltip_Text"] = (
                "🏪 Warkop / LKK: "
                + df_warkop_titik[nama_col].fillna("-").astype(str)
                + "\n📍 Sektor: "
                + sektor_series.astype(str)
                + "\n🧭 Koordinat: "
                + df_warkop_titik["Koordinat_Str"]
                + "\n💡 Klik titik untuk membuka tombol Google Maps"
            )

    if not df_warkop_titik.empty:
        st.caption(
            f"⚪ Menampilkan {len(df_warkop_titik)} titik warkop sesuai polygon sektor / kecamatan."
        )
    else:
        st.caption(
            "ℹ️ Tidak ada titik warkop yang bisa ditampilkan (cek file Excel / filter kecamatan)."
        )

    # ============================================================
    # LAYER RUTE & TITIK PENJUALAN (hanya jika ada data)
    # ============================================================
    if not df_filtered_map.empty:
        df_filtered_map = df_filtered_map.sort_values(
            by=["Waktu_Dt", "Waktu"], ascending=[True, True], na_position="last"
        ).reset_index(drop=True)

        df_filtered_map["Urutan"] = (
            df_filtered_map.groupby(
                ["Tanggal", "Promotor"], dropna=False, sort=False
            ).cumcount()
            + 1
        )

        df_filtered_map["Jam_Label"] = (
            df_filtered_map["Waktu_Dt"].dt.strftime("%H:%M").fillna("-")
        )
        df_filtered_map["Warkop_Label"] = (
            df_filtered_map["Warkop_LKK"].fillna("-").astype(str)
        )
        df_filtered_map["Indikator_Titik"] = (
            "#"
            + df_filtered_map["Urutan"].astype(str)
            + " ("
            + df_filtered_map["Jam_Label"]
            + ") - "
            + df_filtered_map["Warkop_Label"]
        )
        df_filtered_map["Label_Titik"] = df_filtered_map["Indikator_Titik"]
        _lat_str = df_filtered_map["Latitude"].map(lambda x: f"{x:.6f}")
        _lon_str = df_filtered_map["Longitude"].map(lambda x: f"{x:.6f}")
        df_filtered_map["Koordinat_Str"] = _lat_str + ", " + _lon_str
        df_filtered_map["Link_Google_Maps"] = (
            "https://www.google.com/maps/search/?api=1&query="
            + _lat_str
            + ","
            + _lon_str
        )
        df_filtered_map["Tooltip_Text"] = (
            _build_filtered_sales_tooltip(df_filtered_map)
            + "\n💡 Klik titik untuk membuka tombol Google Maps"
        )

        point_palette_rgba = [
            [234, 88, 12, 235],
            [37, 99, 235, 235],
            [22, 163, 74, 235],
            [147, 51, 234, 235],
            [219, 39, 119, 235],
            [13, 148, 136, 235],
            [202, 138, 4, 235],
            [71, 85, 105, 235],
        ]

        if mode_warna_titik == "Per Tanggal":
            categories = sorted(
                df_filtered_map["Tanggal"].fillna("-").astype(str).unique().tolist()
            )
            cat_to_idx = {
                cat: idx % len(point_palette_rgba) for idx, cat in enumerate(categories)
            }
            df_filtered_map["_color_idx"] = (
                df_filtered_map["Tanggal"].fillna("-").astype(str).map(cat_to_idx)
            )
            df_filtered_map["Titik_Color"] = df_filtered_map["_color_idx"].apply(
                lambda i: point_palette_rgba[i]
            )
        elif mode_warna_titik == "Per Nama SPG":
            categories = sorted(
                df_filtered_map["Nama_SPG"].fillna("-").astype(str).unique().tolist()
            )
            cat_to_idx = {
                cat: idx % len(point_palette_rgba) for idx, cat in enumerate(categories)
            }
            df_filtered_map["_color_idx"] = (
                df_filtered_map["Nama_SPG"].fillna("-").astype(str).map(cat_to_idx)
            )
            df_filtered_map["Titik_Color"] = df_filtered_map["_color_idx"].apply(
                lambda i: point_palette_rgba[i]
            )
        else:
            df_filtered_map["_color_idx"] = 0
            df_filtered_map["Titik_Color"] = [point_palette_rgba[0]] * len(
                df_filtered_map
            )

        map_point_records = _build_pydeck_point_records(df_filtered_map)
        center_lat = float(df_filtered_map["Latitude"].mean())
        center_lon = float(df_filtered_map["Longitude"].mean())

        team_categories = sorted(
            df_filtered_map["Promotor"].fillna("-").astype(str).str.strip().unique()
        )
        team_color_map = {
            team: point_palette_rgba[index % len(point_palette_rgba)]
            for index, team in enumerate(team_categories)
        }
        route_records = _build_team_route_records(
            df_filtered_map,
            team_color_map,
        )
        if route_records:
            layers_list.append(
                pdk.Layer(
                    "PathLayer",
                    id="layer_rute_spg",
                    data=route_records,
                    get_path="path",
                    get_color="Rute_Color",
                    get_width=6,
                    pickable=True,
                )
            )

        layers_list.append(
            pdk.Layer(
                "ScatterplotLayer",
                id="layer_titik_spg",
                data=map_point_records,
                get_position=["Longitude", "Latitude"],
                get_fill_color="Titik_Color",
                get_line_color=[255, 255, 255, 240],
                line_width_min_pixels=2,
                get_radius=25,
                radius_min_pixels=6,
                radius_max_pixels=12,
                pickable=True,
                auto_highlight=True,
            )
        )

        if tampilkan_label:
            layers_list.append(
                pdk.Layer(
                    "TextLayer",
                    id="layer_label_spg",
                    data=map_point_records,
                    get_position=["Longitude", "Latitude"],
                    get_text="Indikator_Titik",
                    get_size=12,
                    get_color=[15, 23, 42, 255],
                    get_background_color=[255, 255, 255, 225],
                    get_background_padding=[4, 2, 4, 2],
                    get_pixel_offset=[0, -18],
                    pickable=False,
                )
            )

        # --- Layer warkop putih DITAMBAHKAN PALING AKHIR agar di atas orange ---
        if not df_warkop_titik.empty:
            layers_list.append(
                pdk.Layer(
                    "ScatterplotLayer",
                    id="layer_titik_warkop",
                    data=df_warkop_titik.to_dict(orient="records"),
                    get_position=["Longitude", "Latitude"],
                    get_fill_color=[255, 255, 255, 255],
                    get_line_color=[30, 30, 30, 255],
                    stroked=True,
                    filled=True,
                    line_width_min_pixels=1,
                    get_radius=30,
                    radius_min_pixels=6,
                    radius_max_pixels=14,
                    pickable=True,
                    auto_highlight=True,
                )
            )

        view_state = pdk.ViewState(
            latitude=center_lat, longitude=center_lon, zoom=12, pitch=30
        )

        st.markdown("#### 🔗 Buka Titik di Google Maps")
        option_map = {
            f"#{row['Urutan']} | {row['Tanggal']} {row['Jam_Label']} | {row['Warkop_LKK']} ({row['Koordinat_Str']})": row[
                "Link_Google_Maps"
            ]
            for _, row in df_filtered_map.iterrows()
        }
        col_pick_gmap, col_btn_gmap = st.columns([0.65, 0.35])
        with col_pick_gmap:
            selected_point_label = st.selectbox(
                "Pilih titik kunjungan",
                options=list(option_map.keys()),
                key="peta_pilih_titik_gmap",
            )
        with col_btn_gmap:
            st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
            st.link_button(
                "📍 Buka Google Maps",
                url=option_map[selected_point_label],
                use_container_width=True,
            )

        st.markdown("#### 🧭 Urutan Titik Kunjungan Terfilter")
        df_urutan_view = df_filtered_map[
            [
                "Urutan",
                "Tanggal",
                "Jam_Label",
                "Promotor",
                "Nama_SPG",
                "Kota_Kab",
                "Kecamatan",
                "Warkop_LKK",
                "Brand_Rokok",
                "Jumlah_Bungkus",
                "Koordinat_Str",
                "Link_Google_Maps",
            ]
        ].rename(columns={"Jam_Label": "Jam", "Koordinat_Str": "Koordinat"})
        render_toggleable_dataframe(
            format_sales_table(df_urutan_view),
            state_key="view_tbl_map_urutan_kunjungan",
            title="Tabel Urutan Kunjungan & Koordinat",
            use_container_width=True,
            hide_index=True,
            column_config={
                "Link_Google_Maps": st.column_config.LinkColumn(
                    "Google Maps",
                    display_text="Buka Maps 📍",
                )
            },
        )
    elif not df_warkop_titik.empty:
        center_lat = float(df_warkop_titik["Latitude"].mean())
        center_lon = float(df_warkop_titik["Longitude"].mean())
        view_state = pdk.ViewState(
            latitude=center_lat, longitude=center_lon, zoom=11, pitch=0
        )
        st.info(
            "Belum ada data kunjungan pada filter ini. Peta menampilkan titik warkop saja."
        )

        # --- Layer warkop putih untuk mode tanpa data penjualan ---
        layers_list.append(
            pdk.Layer(
                "ScatterplotLayer",
                id="layer_titik_warkop",
                data=df_warkop_titik.to_dict(orient="records"),
                get_position=["Longitude", "Latitude"],
                get_fill_color=[255, 255, 255, 255],
                get_line_color=[30, 30, 30, 255],
                stroked=True,
                filled=True,
                line_width_min_pixels=1,
                get_radius=30,
                radius_min_pixels=4,
                radius_max_pixels=14,
                pickable=True,
                auto_highlight=True,
            )
        )

    # ============================================================
    # RENDER PETA — MODE: KUNJUNGAN / WARKOP / GABUNGAN
    # ============================================================
    if layers_list and (view_state is not None or features_gabungan):
        mode_tampilan = st.radio(
            "Tampilan peta",
            options=["Gabungan", "Kunjungan SPG", "Titik Warkop"],
            index=0,
            horizontal=True,
            key="peta_mode_tampilan",
        )

        def _layer_punya_field(layer, field):
            data = getattr(layer, "data", None)
            return (
                isinstance(layer, pdk.Layer)
                and isinstance(data, list)
                and data
                and isinstance(data[0], dict)
                and field in data[0]
            )

        layers_poligon = [
            lyr
            for lyr in layers_list
            if isinstance(getattr(lyr, "data", None), dict)
            and getattr(lyr, "data", {}).get("type") == "FeatureCollection"
        ]
        layers_kunjungan = layers_poligon + [
            lyr for lyr in layers_list if _layer_punya_field(lyr, "Urutan")
        ]
        layers_warkop = layers_poligon + [
            lyr for lyr in layers_list if _layer_punya_field(lyr, "Nama")
        ]
        layers_gabungan = layers_list

        deck_tooltip = {
            "text": "{Tooltip_Text}",
            "style": {
                "backgroundColor": "#0F172A",
                "color": "white",
                "whiteSpace": "pre-line",
                "maxWidth": "340px",
                "lineHeight": "1.45",
                "padding": "10px 12px",
            },
        }

        if mode_tampilan == "Kunjungan SPG":
            deck_layers = layers_kunjungan
        elif mode_tampilan == "Titik Warkop":
            deck_layers = layers_warkop
        else:
            deck_layers = layers_gabungan

        if deck_layers:
            if mode_tampilan == "Kunjungan SPG":
                view_dataframes = [df_filtered_map]
                pitch = 30
            elif mode_tampilan == "Titik Warkop":
                view_dataframes = [df_warkop_titik]
                pitch = 0
            else:
                view_dataframes = [df_filtered_map, df_warkop_titik]
                pitch = 20

            map_view = _calculate_map_view(view_dataframes, features_gabungan)
            if map_view is not None:
                center_lat, center_lon, zoom = map_view
                view_state = pdk.ViewState(
                    latitude=center_lat,
                    longitude=center_lon,
                    zoom=zoom,
                    pitch=pitch,
                )

            deck_map = pdk.Deck(
                layers=deck_layers,
                initial_view_state=view_state,
                tooltip=deck_tooltip,
            )
            chart_event = st.pydeck_chart(
                deck_map,
                on_select="rerun",
                selection_mode="single-object",
                key="admin_peta_interaktif",
            )

            selected_obj = None
            if chart_event and getattr(chart_event, "selection", None):
                objects_dict = chart_event.selection.get("objects", {})
                for layer_objs in objects_dict.values():
                    if layer_objs:
                        selected_obj = layer_objs[0]
                        break

            if isinstance(selected_obj, dict) and selected_obj.get("Link_Google_Maps"):
                gmaps_url = selected_obj["Link_Google_Maps"]
                judul_titik = (
                    selected_obj.get("Label_Titik")
                    or selected_obj.get("Indikator_Titik")
                    or selected_obj.get("Nama")
                    or selected_obj.get("Warkop_LKK")
                    or "Titik Terpilih"
                )
                koordinat_titik = selected_obj.get("Koordinat_Str", "-")
                col_sel_info, col_sel_btn = st.columns([0.68, 0.32])
                with col_sel_info:
                    st.success(
                        f"📍 **Titik Dipilih:** {judul_titik} (`{koordinat_titik}`)"
                    )
                with col_sel_btn:
                    st.link_button(
                        "🗺️ Buka di Google Maps",
                        url=gmaps_url,
                        use_container_width=True,
                    )
            else:
                st.caption(
                    "💡 Arahkan kursor (*hover*) untuk melihat detail, lalu **klik titik di peta** "
                    "untuk memunculkan tombol **Buka di Google Maps**."
                )
        else:
            st.info("Tidak ada layer untuk mode tampilan ini.")
    else:
        st.warning("Tidak ada layer yang bisa ditampilkan pada peta.")

    st.markdown("---")
    if st.button("⬅️ Kembali ke Dashboard"):
        st.session_state["admin_view"] = "Dashboard"
        st.rerun()
    st.stop()
