import requests
import json
import time
import pandas as pd
from datetime import datetime
from typing import List, Dict, Any


class TaperaUltimateScraper:
    def __init__(self):
        self.base_url_list = "https://sikumbang.tapera.go.id/ajax/lokasi/search"
        self.base_url_detail = "https://sikumbang.tapera.go.id/lokasi-perumahan/{}/json"

        # Header minimal yang sudah terbukti berhasil
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "application/json, text/plain, */*",
            "Referer": "https://sikumbang.tapera.go.id/",
            "X-Requested-With": "XMLHttpRequest",
        }

        self.session = requests.Session()
        self.session.headers.update(self.headers)

        self.all_perumahan = []  # Data dari endpoint list (info dasar)
        self.all_detail = []  # Data detail dari endpoint per idLokasi
        self.all_units = []  # Data unit (bangunan) dari setiap perumahan

    # --- 1. Fungsi untuk ambil daftar perumahan (sama seperti sebelumnya) ---
    def get_list_perumahan(
        self, page: int, kode_wilayah: str = "3201", limit: int = 18
    ) -> Dict:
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
            print(f"  Error fetching list page {page}: {e}")
            return None

    def scrape_all_list(self, kode_wilayah: str = "3201", max_pages: int = None):
        """Ambil SEMUA daftar perumahan dari endpoint list"""
        page = 1
        all_data = []
        total_lokasi = 0

        print(f"\n🚀 [1/3] MENGAMBIL DAFTAR PERUMAHAN (Wilayah: {kode_wilayah})")
        print("-" * 60)

        while True:
            print(f"  Mengambil halaman {page}...", end=" ")
            data = self.get_list_perumahan(page, kode_wilayah)

            if not data:
                print("Gagal!")
                break

            if page == 1 and "count" in data:
                total_lokasi = data["count"].get("totalLokasi", 0)
                print(f"Total: {total_lokasi} perumahan")

            if "data" in data and data["data"]:
                all_data.extend(data["data"])
                print(f"✅ +{len(data['data'])} (Total: {len(all_data)})")
            else:
                print("Tidak ada data, selesai.")
                break

            # Kondisi berhenti
            if (max_pages and page >= max_pages) or len(data["data"]) < 18:
                break

            page += 1
            time.sleep(0.5)

        print(f"\n✅ Selesai! Total perumahan ditemukan: {len(all_data)}")
        self.all_perumahan = all_data
        return all_data

    # --- 2. Fungsi untuk ambil detail per idLokasi (termasuk unit-unit) ---
    def get_detail_by_id(self, id_lokasi: str) -> Dict:
        """Ambil data detail dari endpoint /lokasi-perumahan/{idLokasi}/json"""
        url = self.base_url_detail.format(id_lokasi)
        try:
            response = self.session.get(url, timeout=10)
            if response.status_code == 200:
                return response.json()
            else:
                print(
                    f"    ⚠️ Gagal ambil detail {id_lokasi} (HTTP {response.status_code})"
                )
                return None
        except Exception as e:
            print(f"    ⚠️ Error ambil detail {id_lokasi}: {e}")
            return None

    def extract_units_from_detail(
        self, detail_data: Dict, id_lokasi: str, nama_perumahan: str
    ) -> List[Dict]:
        """Ekstrak semua unit rumah dari data detail ke dalam list dictionary yang rapi"""
        units = []
        if not detail_data or "bangunan" not in detail_data:
            return units

        for unit in detail_data.get("bangunan", []):
            # Data dasar unit
            record = {
                "id_lokasi": id_lokasi,
                "nama_perumahan": nama_perumahan,
                "id_rumah": unit.get("idRumah", ""),
                "nomor_unit": unit.get("nomor", ""),
                "tipe_bangunan": unit.get("tipeBangunan", ""),
                "status": unit.get(
                    "status", ""
                ),  # ready, terjual, dibooking, subsidi, komersil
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
                "imb_pecah": unit.get("imbPecah", ""),
            }
            units.append(record)

        return units

    def scrape_all_details_and_units(self, max_perumahan: int = None):
        """Ambil detail dan unit untuk setiap perumahan yang sudah didapat"""
        if not self.all_perumahan:
            print("❌ Belum ada daftar perumahan. Jalankan scrape_all_list() dulu.")
            return

        total = len(self.all_perumahan)
        if max_perumahan:
            total = min(max_perumahan, total)

        print(f"\n🚀 [2/3] MENGAMBIL DETAIL & UNIT ({total} PERUMAHAN)")
        print("-" * 60)

        for idx, perumahan in enumerate(self.all_perumahan[:total], 1):
            id_lokasi = perumahan.get("idLokasi")
            nama = perumahan.get("namaPerumahan", "Unknown")

            print(f"  [{idx}/{total}] {nama} ({id_lokasi})...", end=" ")

            # Ambil detail
            detail = self.get_detail_by_id(id_lokasi)
            if detail:
                self.all_detail.append(detail)

                # Ekstrak unit-unitnya
                units = self.extract_units_from_detail(detail, id_lokasi, nama)
                self.all_units.extend(units)
                print(f"✅ {len(units)} unit")
            else:
                print("❌ Gagal")

            # Delay biar tidak terlalu cepat
            time.sleep(0.5)

        print(f"\n✅ Selesai! Total unit terkumpul: {len(self.all_units)}")

    # --- 3. Fungsi menyimpan data ke file ---
    def save_all_data(self):
        """Simpan semua data ke berbagai file"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        # File 1: Daftar perumahan (CSV ringkas)
        if self.all_perumahan:
            df_perumahan = pd.DataFrame(
                [
                    {
                        "id_lokasi": p.get("idLokasi"),
                        "nama_perumahan": p.get("namaPerumahan"),
                        "kecamatan": p.get("wilayah", {}).get("kecamatan"),
                        "kabupaten": p.get("wilayah", {}).get("kabupaten"),
                        "pengembang": p.get("pengembang", {}).get("nama"),
                        "jumlah_unit": p.get("jumlahUnit", 0),
                    }
                    for p in self.all_perumahan
                ]
            )
            file_perumahan = f"tapera_daftar_perumahan_{timestamp}.csv"
            df_perumahan.to_csv(file_perumahan, index=False, encoding="utf-8-sig")
            print(
                f"\n📁 1. Daftar perumahan: {file_perumahan} ({len(df_perumahan)} baris)"
            )

        # File 2: Data semua unit rumah (CSV - ini yang paling penting!)
        if self.all_units:
            df_units = pd.DataFrame(self.all_units)
            file_units = f"tapera_semua_unit_rumah_{timestamp}.csv"
            df_units.to_csv(file_units, index=False, encoding="utf-8-sig")
            print(f"📁 2. Semua unit rumah: {file_units} ({len(df_units)} unit)")

            # Statistik unit
            print(f"\n📊 STATISTIK UNIT RUMAH:")
            print(f"   - Total unit: {len(df_units)}")
            print(f"   - Status Ready: {len(df_units[df_units['status'] == 'ready'])}")
            print(
                f"   - Status Terjual: {len(df_units[df_units['status_terjual'] == True])}"
            )
            print(
                f"   - Status Dibooking: {len(df_units[df_units['status'] == 'dibooking'])}"
            )
            print(
                f"   - Unit Subsidi: {len(df_units[df_units['tipe_bangunan'] == 'subsidi'])}"
            )
            if "harga" in df_units.columns:
                harga_valid = df_units[df_units["harga"] > 0]["harga"]
                if len(harga_valid) > 0:
                    print(f"   - Harga termurah: Rp {harga_valid.min():,.0f}")
                    print(f"   - Harga termahal: Rp {harga_valid.max():,.0f}")

        # File 3: Data mentah detail (JSON)
        if self.all_detail:
            file_detail_raw = f"tapera_detail_lengkap_{timestamp}.json"
            with open(file_detail_raw, "w", encoding="utf-8") as f:
                json.dump(self.all_detail, f, indent=2, ensure_ascii=False)
            print(f"📁 3. Data mentah detail: {file_detail_raw}")

        return True


def main():
    print("=" * 70)
    print("🏠 TAPERA ULTIMATE SCRAPER - Ambil Semua Data + Unit Rumah")
    print("=" * 70)

    scraper = TaperaUltimateScraper()

    # Pilih wilayah
    print("\n📌 Pilihan Kode Wilayah:")
    print("   1. Kab. Bogor (3201) - Default")
    print("   2. Kota Bogor (3271)")
    print("   3. Kab. Bekasi (3216)")
    print("   4. Kota Bekasi (3275)")
    print("   5. DKI Jakarta (3171)")
    print("   6. Input sendiri")

    choice = input("\nPilih (1-6): ").strip()
    wilayah_map = {"1": "3201", "2": "3271", "3": "3216", "4": "3275", "5": "3171"}
    kode_wilayah = wilayah_map.get(choice, "3201")
    if choice == "6":
        kode_wilayah = input("Masukkan kode wilayah: ").strip()

    # Step 1: Ambil daftar perumahan
    daftar_perumahan = scraper.scrape_all_list(kode_wilayah=kode_wilayah)

    if not daftar_perumahan:
        print("❌ Tidak ada perumahan ditemukan. Cek kode wilayah atau koneksi.")
        return

    # Step 2: Tanya mau ambil berapa banyak detail (bisa semua)
    print(f"\n📊 Ditemukan {len(daftar_perumahan)} perumahan.")
    ambil_semua = (
        input("Ambil detail & unit untuk SEMUA perumahan? (y/n, default y): ")
        .strip()
        .lower()
    )

    max_ambil = None
    if ambil_semua == "n":
        max_ambil = int(
            input(
                "Berapa banyak perumahan yang ingin diambil detailnya? (contoh: 10): "
            ).strip()
        )

    # Step 3: Ambil detail dan unit
    scraper.scrape_all_details_and_units(max_perumahan=max_ambil)

    # Step 4: Simpan semua data
    print("\n🚀 [3/3] MENYIMPAN DATA")
    print("-" * 60)
    scraper.save_all_data()

    print("\n" + "=" * 70)
    print("✅ SELESAI SEMUA! Data sudah siap diolah.")
    print("=" * 70)


if __name__ == "__main__":
    main()
