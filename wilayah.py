import requests
import json
import pandas as pd
import time
from datetime import datetime


class WilayahScraper:
    def __init__(self):
        self.base_url = "https://sikumbang.tapera.go.id/ajax/wilayah"
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "application/json, text/plain, */*",
            "Referer": "https://sikumbang.tapera.go.id/",
            "X-Requested-With": "XMLHttpRequest",
        }
        self.session = requests.Session()
        self.session.headers.update(self.headers)

        # Data storage
        self.all_kabupaten = []  # Menyimpan semua kabupaten/kota

    def get_provinsi(self):
        """Ambil semua daftar provinsi"""
        url = f"{self.base_url}/get-provinsi"
        try:
            response = self.session.get(url, timeout=10)
            if response.status_code == 200:
                return response.json()
            else:
                print(f"❌ Gagal ambil provinsi: {response.status_code}")
                return []
        except Exception as e:
            print(f"❌ Error get provinsi: {e}")
            return []

    def get_kabupaten(self, kode_provinsi):
        """Ambil kabupaten/kota berdasarkan kode provinsi"""
        url = f"{self.base_url}/get-kabupaten/{kode_provinsi}"
        try:
            response = self.session.get(url, timeout=10)
            if response.status_code == 200:
                return response.json()
            else:
                print(f"  ⚠️ Gagal ambil kabupaten untuk provinsi {kode_provinsi}")
                return []
        except Exception as e:
            print(f"  ⚠️ Error get kabupaten: {e}")
            return []

    def scrape_all_wilayah(self):
        """Scrape semua provinsi dan kabupaten/kota"""
        print("=" * 70)
        print("🌏 SCRAPING DATA WILAYAH TAPERA")
        print("=" * 70)

        # Step 1: Ambil semua provinsi
        print("\n📌 [1/2] Mengambil daftar provinsi...")
        provinsi_list = self.get_provinsi()

        if not provinsi_list:
            print("❌ Gagal mengambil data provinsi!")
            return []

        print(f"✅ Ditemukan {len(provinsi_list)} provinsi\n")

        # Step 2: Ambil kabupaten per provinsi
        print("📌 [2/2] Mengambil kabupaten/kota per provinsi...")
        print("-" * 70)

        for idx, provinsi in enumerate(provinsi_list, 1):
            kode_prov = provinsi.get("kodeWilayah")
            nama_prov = provinsi.get("namaWilayah")

            print(
                f"[{idx}/{len(provinsi_list)}] {nama_prov} (Kode: {kode_prov})...",
                end=" ",
            )

            # Ambil kabupaten untuk provinsi ini
            kabupaten_list = self.get_kabupaten(kode_prov)

            if kabupaten_list:
                # Tambahkan info provinsi ke setiap kabupaten
                for kab in kabupaten_list:
                    kab["kode_provinsi"] = kode_prov
                    kab["nama_provinsi"] = nama_prov
                    self.all_kabupaten.append(kab)
                print(f"✅ {len(kabupaten_list)} kab/kota")
            else:
                print(f"⚠️ Tidak ada kabupaten/kota")

            # Delay biar tidak overload server
            time.sleep(0.3)

        print("\n" + "=" * 70)
        print(f"🎯 TOTAL: {len(self.all_kabupaten)} KABUPATEN/KOTA")
        print("=" * 70)

        return self.all_kabupaten

    def save_to_files(self):
        """Simpan data ke berbagai format"""
        if not self.all_kabupaten:
            print("❌ Tidak ada data untuk disimpan")
            return

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        # Convert ke DataFrame
        df = pd.DataFrame(self.all_kabupaten)

        # Pilih kolom yang penting
        columns_to_keep = [
            "kodeWilayah",
            "namaWilayah",
            "kode_provinsi",
            "nama_provinsi",
            "provinsi",
            "kabupaten",
            "kbsni",
        ]
        available_columns = [col for col in columns_to_keep if col in df.columns]
        df = df[available_columns]

        # Rename kolom biar lebih jelas
        column_rename = {
            "kodeWilayah": "kode_kabupaten",
            "namaWilayah": "nama_kabupaten",
            "kode_provinsi": "kode_provinsi",
            "nama_provinsi": "nama_provinsi",
            "provinsi": "provinsi",
            "kabupaten": "kabupaten",
        }
        df = df.rename(
            columns={k: v for k, v in column_rename.items() if k in df.columns}
        )

        # File 1: CSV (Excel-friendly)
        csv_file = f"wilayah_kabupaten_{timestamp}.csv"
        df.to_csv(csv_file, index=False, encoding="utf-8-sig")
        print(f"\n📁 1. CSV: {csv_file}")

        # File 2: Excel (dengan multiple sheets)
        excel_file = f"wilayah_lengkap_{timestamp}.xlsx"
        with pd.ExcelWriter(excel_file, engine="openpyxl") as writer:
            # Sheet 1: Semua kabupaten
            df.to_excel(writer, sheet_name="Semua_Kabupaten", index=False)

            # Sheet 2: Statistik per provinsi
            stats_provinsi = (
                df.groupby("nama_provinsi").size().reset_index(name="jumlah_kabupaten")
            )
            stats_provinsi = stats_provinsi.sort_values(
                "jumlah_kabupaten", ascending=False
            )
            stats_provinsi.to_excel(
                writer, sheet_name="Statistik_Per_Provinsi", index=False
            )

            # Sheet 3: Daftar kode unik (buat parameter scraper)
            kode_unique = df[
                ["kode_kabupaten", "nama_kabupaten", "nama_provinsi"]
            ].copy()
            kode_unique.to_excel(writer, sheet_name="Kode_Untuk_Scraper", index=False)

        print(f"📁 2. Excel: {excel_file}")

        # File 3: JSON (data mentah)
        json_file = f"wilayah_lengkap_{timestamp}.json"
        with open(json_file, "w", encoding="utf-8") as f:
            json.dump(self.all_kabupaten, f, indent=2, ensure_ascii=False)
        print(f"📁 3. JSON: {json_file}")

        # File 4: TXT (daftar kode aja buat copy-paste)
        txt_file = f"daftar_kode_kabupaten_{timestamp}.txt"
        with open(txt_file, "w", encoding="utf-8") as f:
            f.write("# DAFTAR KODE KABUPATEN/KOTA UNTUK SCRAPER TAPERA\n")
            f.write("# Format: kode_kabupaten = nama_kabupaten (provinsi)\n\n")
            for _, row in df.iterrows():
                f.write(
                    f"{row['kode_kabupaten']} = {row['nama_kabupaten']} ({row['nama_provinsi']})\n"
                )
        print(f"📁 4. TXT: {txt_file}")

        return csv_file, excel_file, json_file, txt_file

    def print_summary(self):
        """Tampilkan ringkasan data"""
        if not self.all_kabupaten:
            return

        df = pd.DataFrame(self.all_kabupaten)

        print("\n" + "=" * 70)
        print("📊 RINGKASAN DATA WILAYAH")
        print("=" * 70)

        # Total
        print(f"\n📍 TOTAL KABUPATEN/KOTA: {len(df)}")
        print(f"📍 TOTAL PROVINSI: {df['nama_provinsi'].nunique()}")

        # Top provinsi dengan kabupaten terbanyak
        print("\n🏆 TOP 5 PROVINSI DENGAN KABUPATEN TERBANYAK:")
        provinsi_counts = df["nama_provinsi"].value_counts().head(10)
        for idx, (provinsi, count) in enumerate(provinsi_counts.items(), 1):
            print(f"   {idx}. {provinsi}: {count} kab/kota")

        # Preview data
        print("\n📋 PREVIEW 10 DATA PERTAMA:")
        print("-" * 70)
        preview_df = df[["kodeWilayah", "namaWilayah", "nama_provinsi"]].head(10)
        for _, row in preview_df.iterrows():
            print(
                f"   {row['kodeWilayah']} = {row['namaWilayah']} ({row['nama_provinsi']})"
            )

        # Contoh kode yang bisa langsung dipake
        print("\n🎯 CONTOH KODE UNTUK SCRAPER PERUMAHAN (5 pertama):")
        print("-" * 70)
        for _, row in df.head(5).iterrows():
            print(f"   kodeWilayah='{row['kodeWilayah']}'  # {row['namaWilayah']}")


def main():
    scraper = WilayahScraper()

    # Scrape semua wilayah
    all_wilayah = scraper.scrape_all_wilayah()

    if all_wilayah:
        # Simpan ke berbagai format file
        scraper.save_to_files()

        # Tampilkan ringkasan
        scraper.print_summary()

        print("\n" + "=" * 70)
        print("✅ SELESAI! Data wilayah siap digunakan.")
        print(
            "💡 Tips: Gunakan kolom 'kode_kabupaten' untuk parameter kodeWilayah di scraper perumahan"
        )
        print("=" * 70)
    else:
        print("\n❌ GAGAL! Tidak ada data wilayah yang diambil.")
        print("Cek koneksi internet dan coba lagi.")


if __name__ == "__main__":
    main()
