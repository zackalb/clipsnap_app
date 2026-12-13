# ClipSnap

**ClipSnap** adalah aplikasi desktop Windows yang ringan, cepat, dan modern untuk mengelola **Riwayat Clipboard (Clipboard Manager)** dan **Template Snippet Cepat (Quick Snippet Manager)** dengan tampilan ringkas bergaya Spotlight/Raycast.

---

## Fitur Utama

1. **Pemantau Clipboard Otomatis (Background Watcher)**
   - Berjalan di background (*daemon thread*) dan memantau clipboard sistem setiap `0,5` detik.
   - Mengabaikan teks kosong atau spasi saja.
   - Mencegah duplikasi: item yang sama saat disalin ulang otomatis naik ke posisi paling atas dengan timestamp terbaru.
   - Auto-cleanup: menyimpan maksimal **50 item riwayat yang tidak di-pin** (item terlama otomatis dihapus).

2. **Antarmuka Dual-Tab (Riwayat & Snippet)**
   - **Tab Riwayat:** Menampilkan pratinjau 2 baris yang rapi, waktu salin relatif, tombol **Pin/Lepas** (item yang di-pin tetap di atas dan tidak pernah terhapus otomatis), **+ Snippet**, dan **Hapus**.
   - **Tab Snippet:** Menyimpan template perintah/teks yang sering dipakai ulang lengkap dengan dukungan **Kategori** (misal: `Git`, `Flutter`, `SSH`, `Docker`, `SQL`, `Kerja`, atau kategori kustom lainnya), tag tambahan, tombol **Edit**, dan **Hapus**.

3. **Filter Kategori & Pencarian Instan**
   - Pill filter kategori di tab Snippet untuk menyaring snippet per kategori (misal hanya `Git` atau hanya `Flutter`).
   - Kolom pencarian otomatis fokus saat jendela dibuka dan memfilter secara real-time berdasarkan isi teks, judul snippet, kategori, maupun tag (dengan *debounce* agar pengetikan tetap mulus).

4. **Variabel Snippet Dinamis (`{{variabel}}`)**
   - Mendukung placeholder seperti `git commit -m "{{pesan}}"` atau `flutter run -d {{device}}`.
   - Mengklik snippet bervariabel akan memunculkan modal input cepat; tekan `Enter` untuk mengganti placeholder, menyalin hasil ke clipboard, menampilkan notifikasi `"✓ Tersalin!"`, lalu menyembunyikan jendela.

5. **Global Hotkey, System Tray & Single-Instance**
   - **`Alt + Shift + V`**: Membuka atau menyembunyikan jendela ClipSnap dari aplikasi mana saja.
   - **`Esc` atau tombol `X`**: Menyembunyikan jendela ke Windows System Tray tanpa mematikan aplikasi.
   - **Menu System Tray**: Klik kanan ikon ClipSnap di tray untuk **`Buka ClipSnap`** atau **`Keluar`**.
   - **Single-Instance Guard**: Membuka ulang aplikasi saat sudah berjalan di tray akan langsung menampilkan jendela yang aktif tanpa membuat proses ganda.

---

## Teknologi yang Digunakan

| Komponen | Teknologi / Library | Fungsi |
| :--- | :--- | :--- |
| Bahasa Pemrograman | **Python 3.10+** (diuji pada Python 3.13) | Inti logika aplikasi |
| Framework GUI | **`customtkinter`** | Antarmuka Dark Mode modern (`#18181B`, `#27272A`, aksen `#3B82F6`) |
| Database Lokal | **`sqlite3`** (bawaan Python, mode WAL) | Penyimpanan lokal riwayat clipboard & snippet (`clipsnap.db`) |
| Manajemen Clipboard | **`pyperclip`** | Membaca dan menyalin teks ke clipboard sistem |
| Global Hotkey | **`keyboard`** | Pintasan global `Alt + Shift + V` |
| System Tray & Ikon | **`pystray`** + **`Pillow`** | Ikon dan menu System Tray Windows serta generator ikon `.ico` |
| Packaging Windows | **`PyInstaller`** + **PowerShell** | Build aplikasi standalone `ClipSnap.exe` dan instalasi shortcut/registry |

---

## Struktur Proyek

```text
clipsnap/
├── main.py                 # Entry point, single-instance guard, tray icon, global hotkey
├── database.py             # Skema SQLite, migrasi kategori, seeding awal, operasi CRUD
├── watcher.py              # Daemon thread pemantau clipboard
├── build.py                # Script build ClipSnap.exe menggunakan PyInstaller
├── install_clipsnap.ps1    # Script instalasi/uninstalasi Windows (Start Menu, Desktop, Registry)
├── install.bat             # Launcher 1-klik untuk build dan install di Windows
├── uninstall.bat           # Launcher 1-klik untuk menghapus instalasi ClipSnap
├── requirements.txt        # Dependensi runtime aplikasi
├── requirements-build.txt  # Dependensi runtime + PyInstaller untuk build .exe
└── ui/
    ├── __init__.py
    ├── app_window.py       # Jendela utama CustomTkinter, tab, filter kategori, pencarian
    ├── item_card.py        # Komponen kartu Riwayat & Snippet
    └── modals.py           # Modal Tambah/Edit Snippet & Modal Variabel Dinamis
```

---

## Cara Instalasi & Menjalankan

### Opsi 1: Instal Sebagai Aplikasi Windows (Rekomendasi)

Opsi ini menginstal **ClipSnap** ke `%LOCALAPPDATA%\Programs\ClipSnap`, membuat shortcut di **Start Menu** dan **Desktop**, serta mendaftarkannya di **Windows Installed Apps** agar bisa dibuka langsung tanpa terminal.

1. Pastikan Python 3.10+ sudah terpasang dan dependensi build tersedia (jika belum):
   ```powershell
   cd d:\clipsnap
   python -m venv .venv
   .\.venv\Scripts\pip.exe install -r requirements-build.txt
   ```
2. Jalankan build & instalasi (bisa klik dua kali **`install.bat`** atau jalankan lewat PowerShell):
   ```powershell
   .\.venv\Scripts\python.exe build.py
   powershell -ExecutionPolicy Bypass -File .\install_clipsnap.ps1
   ```
3. Buka **ClipSnap** dari ikon **Desktop** atau cari **ClipSnap** di **Start Menu** Windows.
4. *(Untuk menghapus instalasi)*: Jalankan **`uninstall.bat`** atau uninstall **ClipSnap** melalui **Windows Settings → Apps → Installed Apps**.

> **Catatan Lokasi Database:** Saat dijalankan sebagai aplikasi terinstal (`ClipSnap.exe`), database otomatis disimpan di `%LOCALAPPDATA%\ClipSnap\clipsnap.db`. Saat dijalankan dari source code (`python main.py`), database disimpan di folder proyek (`clipsnap.db`).

---

### Opsi 2: Menjalankan dari Source Code (Mode Developer)

1. Buka PowerShell dan masuk ke folder proyek:
   ```powershell
   cd d:\clipsnap
   ```
2. Buat virtual environment dan instal dependensi runtime:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\pip.exe install -r requirements.txt
   ```
3. Jalankan aplikasi:
   ```powershell
   .\.venv\Scripts\python.exe main.py
   ```
