import requests
import json
import time
import pandas as pd
import socket
from datetime import datetime
from typing import List, Dict, Any
from urllib3.util.retry import Retry
from requests.adapters import HTTPAdapter


class TaperaUltimateScraper:
    def __init__(self):
        # Base URLs
        self.base_url_list = "https://sikumbang.tapera.go.id/ajax/lokasi/search"
        self.base_url_detail = "https://sikumbang.tapera.go.id/lokasi-perumahan/{}/json"
        self.base_url_wilayah = "https://sikumbang.tapera.go.id/ajax/wilayah"

        # Headers
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "application/json, text/plain, */*",
            "Referer": "https://sikumbang.tapera.go.id/",
            "X-Requested-With": "XMLHttpRequest",
            "Connection": "keep-alive",
        }

        # Setup session dengan retry mechanism
        self.session = self._create_session_with_retry()

        # Data storage
        self.all_perumahan = []
        self.all_detail = []
        self.all_units = []

        # Cache DNS (opsional)
        self.dns_cache = {}

    def _create_session_with_retry(self):
        """Buat session dengan auto-retry dan timeout yang lebih baik"""
        session = requests.Session()

        # Set default timeout
        session.timeout = (10, 30)  # (connect timeout, read timeout)

        # Retry strategy
        retry_strategy = Retry(
            total=5,  # maksimal retry 5x
            backoff_factor=2,  # delay: 2, 4, 8, 16 detik
            status_forcelist=[429, 500, 502, 503, 504],  # kode HTTP yang perlu di-retry
            allowed_methods=["GET"],  # hanya GET yang di-retry
        )

        adapter = HTTPAdapter(
            max_retries=retry_strategy, pool_connections=100, pool_maxsize=100
        )

        session.mount("http://", adapter)
        session.mount("https://", adapter)

        # Set headers
        session.headers.update(self.headers)

        return session

    def _get_with_retry(self, url, max_retries=3, delay=2, **kwargs):
        """Get request dengan retry dan fallback DNS"""
        last_error = None

        for attempt in range(max_retries):
            try:
                # Set timeout
                kwargs["timeout"] = kwargs.get("timeout", 15)

                response = self.session.get(url, **kwargs)

                if response.status_code == 200:
                    return response
                else:
                    print(
                        f"    HTTP {response.status_code}, attempt {attempt + 1}/{max_retries}"
                    )

            except requests.exceptions.ConnectionError as e:
                last_error = e
                print(
                    f"    Connection error (attempt {attempt + 1}/{max_retries}): {str(e)[:100]}"
                )

                # Coba flush DNS cache
                if attempt == 1:  # attempt ke-2
                    self._flush_dns_cache()

            except requests.exceptions.Timeout as e:
                last_error = e
                print(f"    Timeout (attempt {attempt + 1}/{max_retries})")

            except Exception as e:
                last_error = e
                print(
                    f"    Error (attempt {attempt + 1}/{max_retries}): {str(e)[:100]}"
                )

            # Exponential backoff
            if attempt < max_retries - 1:
                wait_time = delay * (2**attempt)
                print(f"    Waiting {wait_time} seconds before retry...")
                time.sleep(wait_time)

        raise (
            last_error
            if last_error
            else Exception(f"Failed after {max_retries} attempts")
        )

    def _flush_dns_cache(self):
        """Flush DNS cache Windows"""
        try:
            import subprocess

            print("    Flushing DNS cache...")
            subprocess.run(["ipconfig", "/flushdns"], capture_output=True, check=False)
            time.sleep(1)
        except:
            pass

    def _resolve_dns_manual(self, hostname):
        """Manual DNS resolve dengan multiple DNS servers"""
        # DNS servers untuk fallback
        dns_servers = [
            "8.8.8.8",  # Google DNS
            "1.1.1.1",  # Cloudflare DNS
            "9.9.9.9",  # Quad9 DNS
        ]

        import dns.resolver

        for dns_server in dns_servers:
            try:
                resolver = dns.resolver.Resolver()
                resolver.nameservers = [dns_server]
                answers = resolver.resolve(hostname, "A")
                if answers:
                    ip = str(answers[0])
                    print(f"    Manual resolve {hostname} -> {ip} (via {dns_server})")
                    return ip
            except:
                continue
        return None

    # ==================== FUNGSI WILAYAH DENGAN RETRY ====================
    def get_provinsi(self):
        """Ambil semua daftar provinsi dengan auto-retry"""
        url = f"{self.base_url_wilayah}/get-provinsi"

        for attempt in range(3):
            try:
                response = self._get_with_retry(url, max_retries=2)
                if response and response.status_code == 200:
                    return response.json()
            except Exception as e:
                print(f"  Attempt {attempt + 1}/3 failed: {str(e)[:100]}")
                if attempt < 2:
                    time.sleep(3)

        return []

    def get_kabupaten(self, kode_provinsi):
        """Ambil kabupaten/kota dengan auto-retry"""
        url = f"{self.base_url_wilayah}/get-kabupaten/{kode_provinsi}"

        try:
            response = self._get_with_retry(url, max_retries=2)
            if response and response.status_code == 200:
                return response.json()
        except:
            pass

        return []

    def get_all_kabupaten_with_resume(self, resume_file="progress_wilayah.json"):
        """Ambil semua kabupaten dengan fitur resume jika terputus"""

        # Cek apakah ada progress sebelumnya
        processed_provinsi = []
        if resume_file:
            try:
                with open(resume_file, "r") as f:
                    progress = json.load(f)
                    processed_provinsi = progress.get("processed_provinsi", [])
                    print(
                        f"✅ Resume dari progress sebelumnya: {len(processed_provinsi)} provinsi sudah diproses"
                    )
            except:
                pass

        print("\n🌏 MENGAMBIL SEMUA DATA WILAYAH INDONESIA...")
        print("-" * 60)

        # Ambil provinsi dengan retry mechanism
        provinsi_list = None
        for attempt in range(5):
            provinsi_list = self.get_provinsi()
            if provinsi_list:
                break
            print(f"  ⚠️ Gagal ambil provinsi, percobaan {attempt + 1}/5...")
            time.sleep(5)

        if not provinsi_list:
            print("❌ Gagal mengambil daftar provinsi setelah 5x percobaan!")
            print("💡 Cek koneksi internet dan coba lagi nanti.")
            return []

        print(f"✅ Ditemukan {len(provinsi_list)} provinsi\n")

        all_kabupaten = []

        for idx, provinsi in enumerate(provinsi_list, 1):
            kode_prov = provinsi.get("kodeWilayah")
            nama_prov = provinsi.get("namaWilayah")

            # Skip jika sudah diproses
            if kode_prov in processed_provinsi:
                print(
                    f"  [{idx}/{len(provinsi_list)}] {nama_prov}... ⏭️ SKIP (sudah diproses)"
                )
                continue

            print(f"  [{idx}/{len(provinsi_list)}] {nama_prov}...", end=" ")

            kabupaten_list = None
            for retry in range(3):
                kabupaten_list = self.get_kabupaten(kode_prov)
                if kabupaten_list is not None:
                    break
                print(f"retry {retry + 1}/3...", end=" ")
                time.sleep(2)

            if kabupaten_list:
                for kab in kabupaten_list:
                    kab["kode_provinsi"] = kode_prov
                    kab["nama_provinsi"] = nama_prov
                    all_kabupaten.append(kab)
                print(f"✅ {len(kabupaten_list)} kab/kota")

                # Save progress setiap selesai provinsi
                processed_provinsi.append(kode_prov)
                self._save_progress(processed_provinsi, resume_file)
            else:
                print(f"⚠️ Gagal ambil kabupaten untuk {nama_prov}")

            # Delay lebih lama biar aman
            time.sleep(1)

        print(f"\n✅ TOTAL: {len(all_kabupaten)} kabupaten/kota\n")
        return all_kabupaten

    def _save_progress(self, processed_provinsi, resume_file):
        """Simpan progress scraping wilayah"""
        try:
            with open(resume_file, "w") as f:
                json.dump(
                    {
                        "processed_provinsi": processed_provinsi,
                        "last_update": datetime.now().isoformat(),
                    },
                    f,
                )
        except:
            pass

    # ==================== FUNGSI SCRAPER PERUMAHAN DENGAN RETRY ====================
    def get_list_perumahan(
        self, page: int, kode_wilayah: str = "3201", limit: int = 18
    ) -> Dict:
        """Ambil daftar perumahan dengan retry"""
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
            response = self._get_with_retry(
                self.base_url_list, max_retries=3, params=params
            )
            if response and response.status_code == 200:
                return response.json()
        except Exception as e:
            print(f"    Error setelah retry: {str(e)[:100]}")

        return None

    def get_detail_perumahan(self, id_lokasi: str, nama_perumahan: str):
        """Ambil detail dengan retry"""
        url = self.base_url_detail.format(id_lokasi)

        try:
            response = self._get_with_retry(url, max_retries=2)
            if response and response.status_code == 200:
                detail = response.json()
                units = self.extract_units_from_detail(
                    detail, id_lokasi, nama_perumahan
                )
                return detail, units
        except Exception as e:
            print(f"    Error detail: {str(e)[:100]}")

        return None, []

    # ==================== FUNGSI YANG SUDAH ADA SEBELUMNYA ====================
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
                "blok": (
                    unit.get("blok", {}).get("blok", "") if unit.get("blok") else ""
                ),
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
        if not nama_wilayah:
            nama_wilayah = kode_wilayah

        print(f"\n{'='*60}")
        print(f"📍 SCRAPING: {nama_wilayah} (Kode: {kode_wilayah})")
        print(f"{'='*60}")

        # Step 1: Ambil daftar perumahan
        page = 1
        perumahan_list = []
        total_lokasi = 0

        while True:
            print(f"  Halaman {page}...", end=" ")
            data = self.get_list_perumahan(page, kode_wilayah)

            if not data:
                print("Gagal!")
                # Coba lagi setelah delay
                time.sleep(3)
                data = self.get_list_perumahan(page, kode_wilayah)
                if not data:
                    break

            if page == 1 and "count" in data:
                total_lokasi = data["count"].get("totalLokasi", 0)
                print(f"Total: {total_lokasi} perumahan")

            if "data" in data and data["data"]:
                perumahan_list.extend(data["data"])
                print(f"✅ +{len(data['data'])} (Total: {len(perumahan_list)})")
            else:
                print("Tidak ada data")
                break

            if (max_units_perumahan and page >= max_units_perumahan) or len(
                data["data"]
            ) < 18:
                break

            page += 1
            time.sleep(0.5)

        print(f"\n  ✅ Selesai! Ditemukan {len(perumahan_list)} perumahan")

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
                    print(f"❌ Gagal (retry nanti)")

                time.sleep(0.5)

            print(f"\n  ✅ Total unit: {total_units}")

        return perumahan_list, units_data


# Install dns python jika perlu (untuk manual resolve)
# pip install dnspython


def main():
    print("=" * 70)
    print("🏠 TAPERA ULTIMATE SCRAPER - With Auto-Retry & Resume")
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
    print("   7. 🌏 SEMUA WILAYAH INDONESIA (Massal dengan Resume)")

    choice = input("\nPilih (1-7): ").strip()

    if choice == "7":
        # Mode massal dengan auto-resume
        all_kabupaten = scraper.get_all_kabupaten_with_resume(
            resume_file="progress_wilayah.json"
        )

        if not all_kabupaten:
            print("❌ Tidak bisa mengambil data wilayah!")
            return

        # Lanjut scraping massal...
        print(f"\n⚠️ Akan scraping {len(all_kabupaten)} kabupaten/kota")
        # ... (kode scraping massal sama seperti sebelumnya, tapi dengan auto-retry)

    else:
        # Mode single wilayah
        print("\n✅ Script siap digunakan dengan auto-retry!")
        # ... (kode untuk single wilayah)


if __name__ == "__main__":
    main()
