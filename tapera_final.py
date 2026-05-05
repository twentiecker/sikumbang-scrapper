import requests
import json
import time
import pandas as pd
from datetime import datetime
from typing import List, Dict, Any


class TaperaUltimateScraper:
    def __init__(self):
        # Base URLs
        self.base_url_list = "https://sikumbang.tapera.go.id/ajax/lokasi/search"
        self.base_url_detail = "https://sikumbang.tapera.go.id/lokasi-perumahan/{}/json"
        self.base_url_wilayah = "https://sikumbang.tapera.go.id/ajax/wilayah"

        # Headers (udah terbukti berhasil)
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "application/json, text/plain, */*",
            "Referer": "https://sikumbang.tapera.go.id/",
            "X-Requested-With": "XMLHttpRequest",
        }

        self.session = requests.Session()
        self.session.headers.update(self.headers)

        # Data storage
        self.all_perumahan = []
        self.all_detail = []
        self.all_units = []

    # ==================== FUNGSI WILAYAH ====================
    def get_provinsi(self):
        """Ambil semua daftar provinsi"""
        url = f"{self.base_url_wilayah}/get-provinsi"
        try:
            response = self.session.get(url, timeout=10)
            if response.status_code == 200:
                return response.json()
            return []
        except Exception as e:
            print(f"  Error get provinsi: {e}")
            return []

    def get_kabupaten(self, kode_provinsi):
        """Ambil kabupaten/kota berdasarkan kode provinsi"""
        url = f"{self.base_url_wilayah}/get-kabupaten/{kode_provinsi}"
        try:
            response = self.session.get(url, timeout=10)
            if response.status_code == 200:
                return response.json()
            return []
        except Exception as e:
            print(f"  Error get kabupaten: {e}")
            return []

    def get_all_kabupaten(self):
        """Ambil SEMUA kabupaten/kota dari semua provinsi"""
        print("\n🌏 MENGAMBIL SEMUA DATA WILAYAH INDONESIA...")
        print("-" * 60)

        provinsi_list = self.get_provinsi()
        if not provinsi_list:
            print("❌ Gagal mengambil daftar provinsi!")
            return []

        print(f"✅ Ditemukan {len(provinsi_list)} provinsi\n")

        all_kabupaten = []

        for idx, provinsi in enumerate(provinsi_list, 1):
            kode_prov = provinsi.get("kodeWilayah")
            nama_prov = provinsi.get("namaWilayah")

            print(f"  [{idx}/{len(provinsi_list)}] {nama_prov}...", end=" ")

            kabupaten_list = self.get_kabupaten(kode_prov)

            if kabupaten_list:
                for kab in kabupaten_list:
                    kab["kode_provinsi"] = kode_prov
                    kab["nama_provinsi"] = nama_prov
                    all_kabupaten.append(kab)
                print(f"✅ {len(kabupaten_list)} kab/kota")
            else:
                print(f"⚠️ 0 kab/kota")

            time.sleep(0.3)

        print(f"\n✅ TOTAL: {len(all_kabupaten)} kabupaten/kota\n")
        return all_kabupaten

    # ==================== FUNGSI SCRAPER PERUMAHAN ====================
    def get_list_perumahan(
        self, page: int, kode_wilayah: str = "3201", limit: int = 18
    ) -> Dict:
        """Ambil daftar perumahan per halaman"""
        params = {
            "selectedSearch": "wilayah",
            "skalaPerumahan": "semua",
            "kodeWilayah": kode_wilayah,
            "sort": "terbaru",
            "searchBy": "nama-perumahan",
            "page": page,
            "limit": limit,
        }
        try:
            response = self.session.get(self.base_url_list, params=params, timeout=10)
            if response.status_code == 200:
                return response.json()
            return None
        except Exception as e:
            print(f"  Error: {e}")
            return None

    def scrape_perumahan_by_wilayah(
        self, kode_wilayah: str, nama_wilayah: str = None, max_pages: int = None
    ):
        """Scrape perumahan untuk satu wilayah"""
        if not nama_wilayah:
            nama_wilayah = kode_wilayah

        print(f"\n{'='*60}")
        print(f"📍 SCRAPING: {nama_wilayah} (Kode: {kode_wilayah})")
        print(f"{'='*60}")

        page = 1
        wilayah_data = []
        total_lokasi = 0

        while True:
            print(f"  Halaman {page}...", end=" ")
            data = self.get_list_perumahan(page, kode_wilayah)

            if not data:
                print("Gagal!")
                break

            if page == 1 and "count" in data:
                total_lokasi = data["count"].get("totalLokasi", 0)
                print(f"Total: {total_lokasi} perumahan")

            if "data" in data and data["data"]:
                wilayah_data.extend(data["data"])
                print(f"✅ +{len(data['data'])} (Total: {len(wilayah_data)})")
            else:
                print("Tidak ada data")
                break

            if (max_pages and page >= max_pages) or len(data["data"]) < 18:
                break

            page += 1
            time.sleep(0.5)

        print(f"\n  ✅ Selesai! Ditemukan {len(wilayah_data)} perumahan")
        return wilayah_data

    def get_detail_perumahan(self, id_lokasi: str, nama_perumahan: str):
        """Ambil detail dan unit untuk satu perumahan"""
        url = self.base_url_detail.format(id_lokasi)
        try:
            response = self.session.get(url, timeout=10)
            if response.status_code == 200:
                detail = response.json()

                # Ekstrak unit-unit
                units = self.extract_units_from_detail(
                    detail, id_lokasi, nama_perumahan
                )

                return detail, units
            return None, []
        except Exception as e:
            print(f"    Error: {e}")
            return None, []

    def extract_units_from_detail(
        self, detail_data: Dict, id_lokasi: str, nama_perumahan: str
    ) -> List[Dict]:
        """Ekstrak semua unit rumah dari data detail"""
        units = []
        if not detail_data or "bangunan" not in detail_data:
            return units

        for unit in detail_data.get("bangunan", []):
            record = {
                "id_lokasi": id_lokasi,
                "nama_perumahan": nama_perumahan,
                "id_rumah": unit.get("idRumah", ""),
                "nomor_unit": unit.get("nomor", ""),
                "tipe_bangunan": unit.get("tipeBangunan", ""),
                "status": unit.get("status", ""),
                "harga": unit.get("tipe", {}).get("harga", 0),
                "luas_tanah": unit.get("tipe", {}).get("luasTanah", 0),
                "luas_bangunan": unit.get("tipe", {}).get("luasBangunan", 0),
                "kamar_tidur": unit.get("tipe", {}).get("kamarTidur", 0),
                "kamar_mandi": unit.get("tipe", {}).get("kamarMandi", 0),
                "status_booking": unit.get("statusBooking", False),
                "status_terjual": unit.get("statusPpjb", False)
                or unit.get("statusBooking", False),
                "tanggal_terjual": unit.get("tanggalTerjual", ""),
                "nik_pemilik": unit.get("nikPemilik", ""),
                "nik_booking": unit.get("nikBooking", ""),
                "blok": (
                    unit.get("blok", {}).get("blok", "") if unit.get("blok") else ""
                ),
                "nomor_slf": unit.get("nomorSlf", ""),
            }
            units.append(record)

        return units

    def scrape_all_with_detail(
        self,
        kode_wilayah: str,
        nama_wilayah: str = None,
        ambil_detail: bool = True,
        max_units_perumahan: int = None,
    ):
        """Scrape semua perumahan di suatu wilayah beserta detail unitnya"""
        # Step 1: Ambil daftar perumahan
        perumahan_list = self.scrape_perumahan_by_wilayah(kode_wilayah, nama_wilayah)

        if not perumahan_list:
            return [], []

        # Step 2: Ambil detail unit (jika diminta)
        detail_data = []
        units_data = []

        if ambil_detail:
            print(f"\n  📋 Mengambil detail {len(perumahan_list)} perumahan...")
            total_units = 0

            for idx, perumahan in enumerate(
                (
                    perumahan_list[:max_units_perumahan]
                    if max_units_perumahan
                    else perumahan_list
                ),
                1,
            ):
                id_lokasi = perumahan.get("idLokasi")
                nama = perumahan.get("namaPerumahan", "Unknown")

                print(f"    [{idx}/{len(perumahan_list)}] {nama[:40]}...", end=" ")

                detail, units = self.get_detail_perumahan(id_lokasi, nama)

                if detail:
                    detail_data.append(detail)
                    units_data.extend(units)
                    total_units += len(units)
                    print(f"✅ {len(units)} unit")
                else:
                    print(f"❌ Gagal")

                time.sleep(0.5)

            print(f"\n  ✅ Total unit: {total_units}")

        return perumahan_list, units_data

    # ==================== FUNGSI MENYIMPAN DATA ====================
    def save_perumahan_data(self, perumahan_list: List[Dict], kode_wilayah: str):
        """Simpan daftar perumahan ke CSV"""
        if not perumahan_list:
            return

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        df = pd.DataFrame(
            [
                {
                    "id_lokasi": p.get("idLokasi"),
                    "nama_perumahan": p.get("namaPerumahan"),
                    "jenis": p.get("jenisPerumahan"),
                    "kecamatan": p.get("wilayah", {}).get("kecamatan"),
                    "kabupaten": p.get("wilayah", {}).get("kabupaten"),
                    "pengembang": p.get("pengembang", {}).get("nama"),
                    "jumlah_unit": p.get("jumlahUnit", 0),
                }
                for p in perumahan_list
            ]
        )

        filename = f"tapera_{kode_wilayah}_{timestamp}.csv"
        df.to_csv(filename, index=False, encoding="utf-8-sig")
        print(f"  📁 Disimpan: {filename}")
        return filename

    def save_massal_results(self, all_perumahan: List[Dict], all_units: List[Dict]):
        """Simpan hasil scraping massal ke file"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        # File perumahan
        if all_perumahan:
            df_perumahan = pd.DataFrame(
                [
                    {
                        "kode_wilayah": p.get("kode_wilayah", ""),
                        "nama_wilayah": p.get("nama_wilayah", ""),
                        "id_lokasi": p.get("id_lokasi", ""),
                        "nama_perumahan": p.get("nama_perumahan", ""),
                        "kecamatan": p.get("wilayah", {}).get("kecamatan", ""),
                        "kabupaten": p.get("wilayah", {}).get("kabupaten", ""),
                        "pengembang": p.get("pengembang", {}).get("nama", ""),
                        "jumlah_unit": p.get("jumlah_unit", 0),
                    }
                    for p in all_perumahan
                ]
            )

            file_perumahan = f"tapera_massal_all_perumahan_{timestamp}.csv"
            df_perumahan.to_csv(file_perumahan, index=False, encoding="utf-8-sig")
            print(
                f"\n📁 FILE PERUMAHAN: {file_perumahan} ({len(df_perumahan)} perumahan)"
            )

        # File unit
        if all_units:
            df_units = pd.DataFrame(all_units)
            file_units = f"tapera_massal_all_units_{timestamp}.csv"
            df_units.to_csv(file_units, index=False, encoding="utf-8-sig")
            print(f"📁 FILE UNIT: {file_units} ({len(df_units)} unit)")

            # Statistik
            print(f"\n📊 STATISTIK MASSAL:")
            print(f"   Total unit: {len(df_units)}")
            print(f"   Status Ready: {len(df_units[df_units['status'] == 'ready'])}")
            print(
                f"   Status Terjual: {len(df_units[df_units['status_terjual'] == True])}"
            )
            print(
                f"   Unit Subsidi: {len(df_units[df_units['tipe_bangunan'] == 'subsidi'])}"
            )

            if "harga" in df_units.columns:
                harga_valid = df_units[df_units["harga"] > 0]["harga"]
                if len(harga_valid) > 0:
                    print(f"   Harga termurah: Rp {harga_valid.min():,.0f}")
                    print(f"   Harga termahal: Rp {harga_valid.max():,.0f}")

        return file_perumahan, file_units


# ==================== MAIN PROGRAM ====================
def main():
    print("=" * 70)
    print("🏠 TAPERA ULTIMATE SCRAPER - Single Wilayah atau Massal")
    print("=" * 70)

    scraper = TaperaUltimateScraper()

    # Pilihan wilayah
    print("\n📌 Pilihan Mode Scraping:")
    print("   1. Kab. Bogor (3201) - Default")
    print("   2. Kota Bogor (3271)")
    print("   3. Kab. Bekasi (3216)")
    print("   4. Kota Bekasi (3275)")
    print("   5. DKI Jakarta (3171)")
    print("   6. Input sendiri (manual kode wilayah)")
    print("   7. 🌏 SEMUA WILAYAH INDONESIA (Massal)")

    choice = input("\nPilih (1-7): ").strip()

    # Mapping pilihan cepat
    quick_map = {"1": "3201", "2": "3271", "3": "3216", "4": "3275", "5": "3171"}

    if choice == "7":
        # ============ MODE MASSAL SEMUA WILAYAH ============
        print("\n" + "=" * 70)
        print("🌏 MODE MASSAL - SCRAPING SEMUA WILAYAH INDONESIA")
        print("=" * 70)

        # Ambil semua kabupaten
        all_kabupaten = scraper.get_all_kabupaten()

        if not all_kabupaten:
            print("❌ Gagal mengambil data wilayah!")
            return

        # Konfirmasi
        print(f"\n⚠️  Akan scraping {len(all_kabupaten)} kabupaten/kota.")
        print("   - Setiap kabupaten akan diambil daftar perumahannya")
        print("   - Perumahan akan diambil detail unitnya")
        print("   - Proses akan memakan waktu LAMA (bisa berjam-jam)")

        konfirmasi = input("\nLanjutkan? (y/n): ").strip().lower()
        if konfirmasi != "y":
            print("❌ Dibatalkan user")
            return

        # Limit per kabupaten (opsional)
        limit_per_kab = input(
            "\nLimit perumahan per kabupaten (kosongkan untuk semua): "
        ).strip()
        max_pages = int(limit_per_kab) if limit_per_kab else None

        # Mulai scraping massal
        print("\n" + "=" * 70)
        print("🚀 MEMULAI SCRAPING MASSAL...")
        print("=" * 70)

        all_perumahan_massal = []
        all_units_massal = []
        total_perumahan = 0
        total_units = 0
        wilayah_processed = 0

        for idx, kab in enumerate(all_kabupaten, 1):
            kode_wilayah = kab.get("kodeWilayah")
            nama_wilayah = kab.get("namaWilayah")
            nama_provinsi = kab.get("nama_provinsi", "")

            print(f"\n{'#'*60}")
            print(f"🌏 PROGRESS: {idx}/{len(all_kabupaten)}")
            print(f"📍 Wilayah: {nama_wilayah} ({nama_provinsi})")
            print(f"📌 Kode: {kode_wilayah}")
            print(f"{'#'*60}")

            try:
                # Scrape perumahan di wilayah ini
                perumahan_list, units_list = scraper.scrape_all_with_detail(
                    kode_wilayah,
                    nama_wilayah,
                    ambil_detail=True,
                    max_units_perumahan=max_pages,
                )

                # Tambahkan info wilayah ke setiap perumahan
                for p in perumahan_list:
                    p["kode_wilayah"] = kode_wilayah
                    p["nama_wilayah"] = nama_wilayah
                    p["provinsi"] = nama_provinsi

                # Simpan ke storage massal
                all_perumahan_massal.extend(perumahan_list)
                all_units_massal.extend(units_list)

                total_perumahan += len(perumahan_list)
                total_units += len(units_list)
                wilayah_processed += 1

                print(
                    f"\n  📊 SUBTOTAL: {total_perumahan} perumahan, {total_units} unit"
                )

                # Simpan progress setiap 10 wilayah
                if idx % 10 == 0:
                    print(f"\n💾 SAVING PROGRESS...")
                    scraper.save_massal_results(all_perumahan_massal, all_units_massal)

            except Exception as e:
                print(f"  ❌ Error untuk {nama_wilayah}: {e}")

            time.sleep(1)  # Delay antar wilayah

        # Simpan hasil akhir
        print("\n" + "=" * 70)
        print("🎉 SCRAPING MASSAL SELESAI!")
        print("=" * 70)
        print(f"✅ Wilayah diproses: {wilayah_processed}/{len(all_kabupaten)}")
        print(f"✅ Total perumahan: {total_perumahan}")
        print(f"✅ Total unit: {total_units}")

        scraper.save_massal_results(all_perumahan_massal, all_units_massal)

    elif choice == "6":
        # ============ MANUAL INPUT ============
        kode_wilayah = input("\nMasukkan kode wilayah (contoh: 3201): ").strip()
        nama_wilayah = (
            input("Masukkan nama wilayah (opsional): ").strip() or kode_wilayah
        )

        ambil_detail = input("\nAmbil detail unit? (y/n, default y): ").strip().lower()
        ambil_detail = ambil_detail != "n"

        perumahan_list, units_list = scraper.scrape_all_with_detail(
            kode_wilayah, nama_wilayah, ambil_detail=ambil_detail
        )

        if perumahan_list:
            scraper.save_perumahan_data(perumahan_list, kode_wilayah)

            if units_list:
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                df_units = pd.DataFrame(units_list)
                file_units = f"tapera_units_{kode_wilayah}_{timestamp}.csv"
                df_units.to_csv(file_units, index=False, encoding="utf-8-sig")
                print(f"📁 Unit disimpan: {file_units} ({len(units_list)} unit)")

    else:
        # ============ MODE SINGLE WILAYAH (1-5) ============
        kode_wilayah = quick_map.get(choice, "3201")

        # Mapping nama
        nama_map = {
            "3201": "Kab. Bogor",
            "3271": "Kota Bogor",
            "3216": "Kab. Bekasi",
            "3275": "Kota Bekasi",
            "3171": "DKI Jakarta",
        }
        nama_wilayah = nama_map.get(kode_wilayah, kode_wilayah)

        ambil_detail = input("\nAmbil detail unit? (y/n, default y): ").strip().lower()
        ambil_detail = ambil_detail != "n"

        perumahan_list, units_list = scraper.scrape_all_with_detail(
            kode_wilayah, nama_wilayah, ambil_detail=ambil_detail
        )

        if perumahan_list:
            scraper.save_perumahan_data(perumahan_list, kode_wilayah)

            if units_list:
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                df_units = pd.DataFrame(units_list)
                file_units = f"tapera_units_{kode_wilayah}_{timestamp}.csv"
                df_units.to_csv(file_units, index=False, encoding="utf-8-sig")
                print(f"📁 Unit disimpan: {file_units} ({len(units_list)} unit)")

    print("\n" + "=" * 70)
    print("✅ SELESAI!")
    print("=" * 70)


if __name__ == "__main__":
    main()
