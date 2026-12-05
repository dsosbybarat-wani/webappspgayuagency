# Laporan SPG

Dokumentasi arsitektur sistem monitoring, jadwal, dan pelaporan SPG.

## Gambaran Sistem

Laporan SPG adalah aplikasi berbasis Streamlit yang dijalankan sebagai satu proses
web aplikasi. Sistem memiliki tiga peran utama:

- **SPG**: memilih lokasi berdasarkan jadwal, mengisi laporan konsumen, dan melihat
  rekap evaluasi.
- **Supervisi**: mencatat jumlah kontak manual serta memantau konsumen dan omset
  per titik Warkop/LKK.
- **Admin**: mengelola master team, SPG, kendaraan, merek, lokasi, jadwal, analitik,
  peta rute, dan backup data.

## Diagram Arsitektur

```mermaid
flowchart TB
    SPG["Pengguna SPG\nBrowser Mobile/Desktop"]
    SUP["Supervisor Lapangan\nBrowser Mobile/Desktop"]
    ADM["Admin\nBrowser"]
    GPS["Browser Geolocation API"]
    ST["Streamlit Application\nreportspg.py"]
    GEO["GeoJSON Wilayah\nSurabaya Barat / Gresik"]
    LOCAL["Penyimpanan Lokal\nCSV, Excel, dan JSON"]
    SHEET["Google Spreadsheet"]
    GAS["Google Apps Script\nWeb App"]
    SUPABASE["Supabase\nPostgreSQL JSONB"]

    SPG --> ST
    SUP --> ST
    ADM --> ST
    SPG --> GPS
    SUP --> GPS
    GPS --> ST
    ST --> GEO
    ST <--> LOCAL
    ST --> GAS
    GAS <--> SHEET
    ST --> SUPABASE
```

## Komponen Utama

| Komponen | Lokasi | Tanggung Jawab |
|---|---|---|
| Entry point | `reportspg.py` | Mengatur konfigurasi Streamlit lalu memanggil aplikasi |
| Aplikasi, komponen UI, halaman admin, autentikasi, penyimpanan, backup, geografi, dan aturan domain | `reportspg.py` | Seluruh alur aplikasi utama dan halaman admin dalam satu file |
| Form dan master jadwal | `schedule_entry.py` | Entry jadwal, alokasi kendaraan/merek, dan detail penugasan beserta helper yang dibutuhkan |
| Sinkronisasi team dan brand | `team_brand_sync.py` | Pencocokan brand dan sinkronisasi master team |
| Filter Dashboard Utama | Admin → Dashboard | Rentang tanggal dan dropdown brand dengan Pilih Semua untuk ringkasan, tabel penjualan, dan grafik batang |
| Pengaturan geotag | Admin → Pengaturan Geotag | Mengatur apakah laporan penjualan SPG wajib berada di dalam poligon |
| Jadwal hari ini | Admin → Hari Ini | Menambah jadwal mendadak untuk sektor yang belum terisi serta mengedit team, personel, supervisi, dan brand |
| Leaderboard SPG | Admin → Leaderboard SPG | Filter rentang tanggal dan dropdown Nama SPG dengan Pilih Semua; kartu capaian diikuti daftar lengkap penilaian, dengan pencapaian berdasarkan target SPG untuk brand yang terjual serta total omset dan konsumen sesuai rentang tanggal |
| Penyimpanan operasional | `*.csv`, `*.xlsx`, `*.json` | Menyimpan rekap laporan, kontak supervisi, jadwal, master data, dan detail penugasan |
| Batas geografis | `Surabaya Barat.geojson`, `Gresik.geojson` | Memvalidasi posisi pengguna terhadap wilayah kerja |
| Sinkronisasi awan | Google Apps Script + Google Spreadsheet; Supabase REST API | Backup dan pemuatan data melalui Google Sheets, serta snapshot backup ke Supabase |

Alur SPG dan supervisi, rekap laporan, serta seluruh halaman admin berada di
`reportspg.py`. File aplikasi utama hanya bergantung pada dua modul Python lain:
`schedule_entry.py` dan `team_brand_sync.py`.

## Alur Data

### Login dan Penentuan Jadwal

1. Pengguna memilih mode SPG atau Supervisi.
2. Sistem memilih nama team dari master nama team.
3. Sistem membaca jadwal harian untuk mendapatkan kota, kecamatan, kendaraan, dan
   penugasan team.
4. Login hanya dilanjutkan jika team memiliki jadwal pada hari berjalan. Mode
   Supervisi memerlukan satu plat kendaraan yang konsisten pada jadwal.

### Pelaporan SPG

1. Browser mengambil koordinat melalui `streamlit-js-eval`.
2. Koordinat dicek terhadap GeoJSON wilayah kota.
3. SPG memilih kecamatan, warkop/LKK, nama SPG, dan data konsumen.
4. Data laporan disimpan ke `rekap_laporan_spg.csv`.
5. Rekap per tim, merek, periode, dan lokasi dihitung dari DataFrame Pandas.

### Pelaporan Supervisi

1. Supervisor memilih lokasi dari penugasan jadwal.
2. Sistem mencatat jumlah kontak manual ke
   `rekap_kontak_supervisi.csv`.
3. Dashboard menggabungkan data supervisi dengan laporan SPG berdasarkan
   kecamatan dan warkop/LKK.
4. Rekap menampilkan jumlah kontak, konsumen beli, jumlah SPG, dan total bungkus.

### Template Jadwal SPG

1. Pada tab **Download / Upload Excel**, pilih tanggal acuan untuk minggu template
   lalu unduh file Excel.
2. Template berisi daftar kecamatan Surabaya dan Gresik, kolom Nama Team serta
   Kendaraan/Plat Nomor untuk Senin–Jumat, dan pilihan team/plat dari master data.
3. Isi jadwal pada file tersebut lalu unggah melalui menu yang sama. Format header
   template sudah sesuai dengan validator upload jadwal.

### Sinkronisasi Google Sheets

1. Tombol **Backup ke Sheet** mengirim snapshot versi 1: empat dataset (rekap
   laporan, rekap supervisi, jadwal, dan master warkop) serta 12 master data.
   Snapshot tersebut menulis 16 tab utama dan menyamakan empat tab persistensi
   jadwal lama sebagai mirror, sehingga seluruh 20 tab tetap tersinkron.
   Setiap master disimpan sebagai JSON di tab tersendiri, termasuk
   `Master_Nama_SPG`, `Master_Nama_Supervisi`, `Master_Nama_Team`,
   `Master_Team_Brand`, `Master_Brand_Rokok`, `Master_Target_Brand`,
   `Master_Harga_Konsumen`, `Master_Plat_Kendaraan`, `Jadwal_Detail`,
   `Master_Akses_User`, `Status_Warkop`, dan `Pengaturan_Geotag`.
2. **Load dari Sheet** dan **Load dari Supabase** menggunakan format snapshot dan
   proses pemulihan yang sama. Bagian yang belum ada di Sheet akan dipertahankan
   dari data lokal; tab dataset yang hanya berisi header akan mengosongkan dataset.
   Setelah memperbarui Apps Script, deploy ulang lalu lakukan **Backup ke Sheet**
   satu kali untuk mengisi tab master sebelum memakai **Load dari Sheet**.
3. Simpan otomatis jadwal aktif dan tombol Backup menulis sumber utama yang sama:
   `Jadwal_SPG`, `Jadwal_Detail`, `Master_Nama_SPG`, serta
   `Master_Nama_Supervisi`. Keempat tab persistensi lama
   (`Jadwal_Aktif_Persisten`, `Jadwal_Detail_Persisten`,
   `Master_Nama_Supervisi_Persisten`, dan `Master_Nama_SPG_Persisten`) disamakan
   sebagai mirror. Load membaca sumber utama dan menyelaraskan kembali mirror;
   jika tab utama belum ada, tab lama dipakai untuk migrasi.
4. Saat aplikasi mulai, jadwal aktif, detail personel, dan master SPG/Supervisi
   dimuat dari backup Supabase terbaru, bukan dari Google Sheets. Setiap perubahan
   jadwal membuat backup Supabase baru dengan data jadwal terbaru dan tetap
   memperbarui Google Sheets sebagai mirror. Siapkan minimal satu backup lengkap
   di Supabase terlebih dahulu. Jika sinkronisasi gagal, aplikasi mempertahankan
   data lokal dan mencoba ulang melalui antrean sinkronisasi.
5. Tempel `google_apps_script_schedule_persistence.gs` ke Apps Script, isi
   `SPREADSHEET_ID`, deploy sebagai Web App, dan simpan token yang sama sebagai
   `BACKUP_TOKEN` pada Script Properties serta `GOOGLE_SHEET_BACKUP_TOKEN` di
   Streamlit secrets. Deploy ulang Apps Script dan aplikasi Streamlit agar semua
   jalur mulai memakai tab utama yang sama.
6. Team Event/Venue memakai pilihan brand yang disimpan di **Master Data → Team &
   Alokasi Brand**, sama seperti team lainnya; alokasi kosong berarti tidak ada
   brand yang dapat dipilih.

### Password Admin

Atur `ADMIN_PASSWORD` pada Streamlit secrets atau environment sebelum menjalankan
aplikasi. Password admin bawaan tidak digunakan.

```toml
ADMIN_PASSWORD = "<strong-random-password>"
```

### Backup Supabase

1. Tombol **Backup ke Supabase** menyimpan snapshot ke tabel
   `public.app_backups` melalui Supabase REST API. Snapshot mencakup rekap laporan,
   rekap supervisi, jadwal, master warkop, dan file master JSON.
2. Buat tabel berikut di SQL Editor Supabase:

   ```sql
   create table if not exists public.app_backups (
       id bigint generated always as identity primary key,
       created_at timestamptz not null default now(),
       data jsonb not null
   );

   alter table public.app_backups enable row level security;
   ```

3. Atur `SUPABASE_URL` dan `SUPABASE_KEY` pada Streamlit secrets atau environment.
   `SUPABASE_KEY` harus berupa service-role key karena tabel tidak membuka akses
   insert publik; simpan hanya di server dan jangan masukkan ke source code.

   Contoh `.streamlit/secrets.toml`:

   ```toml
   SUPABASE_URL = "https://<project-ref>.supabase.co"
   SUPABASE_KEY = "<service-role-key>"
   ```

4. Backup disimpan sebagai satu baris per operasi. Tombol **Load dari Supabase**
   mengambil backup terbaru lalu mengganti seluruh data lokal yang tercakup dalam
   snapshot, termasuk CSV, Excel, dan master JSON. Pemuatan Google Sheets tetap
   tersedia secara terpisah.

### Sinkronisasi Entry SPG dan Supervisi

Entry baru penjualan SPG dan laporan Supervisi dikirim satu per satu ke
`public.app_entries`; entry lama tidak ditulis ulang. Buat tabel ini di Supabase
SQL Editor satu kali:

```sql
create table if not exists public.app_entries (
    id uuid primary key,
    entry_type text not null check (entry_type in ('spg_sale', 'supervisor_report')),
    created_at timestamptz not null default now(),
    data jsonb not null
);

alter table public.app_entries enable row level security;
```

Sinkronisasi menggunakan `SUPABASE_URL` dan `SUPABASE_KEY` yang sama dengan
snapshot backup. Kunci service-role tetap hanya disimpan di Streamlit secrets atau
environment. Jika Supabase tidak tersedia, entry tetap tersimpan lokal dan menunggu
pengiriman ulang; ID unik mencegah duplikasi saat pengiriman dicoba kembali.

## Penyimpanan dan Entitas

| Entitas | Sumber Penyimpanan |
|---|---|
| Rekap laporan konsumen | `rekap_laporan_spg.csv` |
| Rekap kontak supervisi | `rekap_kontak_supervisi.csv` |
| Jadwal SPG | `Jadwal SPG 1.1.xlsx` |
| Detail penugasan jadwal | `jadwal_spg_detail.json` |
| Nama team | `master_nama_team.json` |
| Nama Supervisi | `master_nama_supervisi.json` |
| Alokasi team dan merek | `master_team_brand.json` |
| Master merek | `master_brand_rokok.json` |
| Master target merek | `master_target_brand.json` |
| Master kendaraan | `master_plat_kendaraan.json` |
| Master Warkop/LKK | `Master WarkopLKK.xlsx` |

Laporan konsumen memiliki data waktu, promotor/team, plat kendaraan, nama SPG,
wilayah, kecamatan, warkop/LKK, konsumen, demografi, merek, jumlah bungkus,
produktivitas, serta koordinat GPS.

## Lapisan Arsitektur

```text
Browser
  |
  v
Streamlit UI & Session State
  |
  v
Layanan Aplikasi/Pandas
  - validasi jadwal
  - geofencing
  - agregasi rekap
  - analitik dan peta
  |
  v
File-based Data Store
  - CSV
  - XLSX
  - JSON
  | \
  |  +--> Google Apps Script / Google Sheets (sinkronisasi opsional)
  +-----> Supabase PostgreSQL (snapshot backup opsional)
```

## Keamanan dan Operasional

Implementasi saat ini menyimpan status login pada Streamlit session state dan
mengambil password admin dari `ADMIN_PASSWORD` di secrets atau environment. Untuk
deployment produksi, rekomendasi minimum:

- Pindahkan autentikasi ke penyedia identity atau database akun dengan pembatasan
  per role.
- Jangan menyimpan password atau secrets langsung pada source code.
- Gunakan Google Secret Manager, environment variables, atau secret manager platform
  Streamlit.
- Tambahkan database relasional yang mendukung concurrent write dan audit trail.
- Batasi akses Sheet dan Web App Google Apps Script.
- Enkripsi backup dan koneksi; jangan menyimpan data pribadi berlebihan tanpa
  kebijakan retention.
- Tambahkan validasi server-side untuk GPS, jadwal, dan role meskipun lokasi sudah
  dipilih melalui UI.

## Arsitektur Target

Untuk skala lapangan yang lebih besar, batas yang disarankan adalah:

```mermaid
flowchart LR
    UI["Streamlit / Web Mobile"]
    API["REST API / FastAPI"]
    AUTH["Identity & RBAC"]
    APP["Business Services"]
    DB["PostgreSQL"]
    STORE["Object Storage"]
    GEO["Spatial Queries / PostGIS"]
    BI["Analytics / Export"]

    UI --> AUTH
    UI --> API
    API --> APP
    APP --> DB
    APP --> GEO
    APP --> STORE
    DB --> BI
```

Arsitektur target memisahkan presentation, authorization, business logic, dan data
store. PostgreSQL/PostGIS dapat menggantikan file lokal sebagai sumber kebenaran
utama, sementara Google Sheets dipertahankan sebagai saluran integrasi atau
backup, bukan database operasional utama.