# VisiData Cheatsheet

Referensi cepat VisiData v3.5.3 (fork david).  Semua keybinding di sini diambil langsung dari
registry perintah VisiData, bukan ditulis dari ingatan.  Kolom kedua adalah
*longname*: nama perintah yang bisa diketik lewat command palette (`Space`) dan
yang tercatat di cmdlog.

Di dalam VisiData, `zCtrl+H` membuka daftar lengkap perintah untuk sheet yang
sedang aktif (`Ctrl+H` saja membuka menu Help).  Itu sumber paling akurat kalau cheatsheet ini
tertinggal dari kode.

---

## 0. Konsep dasar (baca ini dulu)

| Konsep | Arti |
|---|---|
| **Sheet** | Semua hal adalah tabel: data, daftar kolom, opsi, bahkan riwayat perintah. |
| **Sheets Stack** | Setiap sheet baru ditumpuk di atas yang lama.  `q` menutup sheet teratas dan kembali ke sheet sebelumnya. |
| **Prefix `g`** | "global": terapkan ke *semua* baris/kolom/sheet, atau ke *baris terpilih*. Contoh: `s` pilih 1 baris, `gs` pilih semua. |
| **Prefix `z`** | "zoom/variasi": versi yang lebih sempit atau lebih spesifik. Contoh: `zs` pilih dari atas sampai kursor. |
| **Baris terpilih** | Banyak perintah `g` bekerja pada baris terpilih (ditandai warna).  Pilih dulu, baru aksi. |
| **Key column** | Kolom kunci (di-pin di kiri) dipakai untuk group, join, plot, dan sort `g[`. |
| **Longname** | Setiap perintah punya nama.  `Space` lalu ketik namanya, misalnya `Space` `freq-col`. |
| **Undo** | `Shift+U` undo, `Shift+R` redo.  `zCtrl+S` (commit ke sumber) **tidak bisa di-undo**. |

---

## 1. Menjalankan dari command line

```bash
vd data.csv                        # buka file (format ditebak dari ekstensi)
vd a.csv b.json c.xlsx             # buka beberapa file sekaligus
vd folder/                         # jelajahi direktori (DirSheet)
ls -l | vd                         # baca dari stdin
ls -al | vd -f fixed --skip 1 --header 0   # paksa format, lewati baris, tanpa header
vd -f csv data.txt                 # paksa filetype
vd --csv-delimiter ';' data.csv    # delimiter CSV kustom
vd --encoding latin-1 data.csv     # encoding kustom (default utf-8-sig)
vd https://example.com/data.csv    # buka URL

vd -p sesi.vdj                     # replay cmdlog (makro / sesi tersimpan)
vd -b -p sesi.vdj -o hasil.csv     # replay tanpa UI (batch), simpan hasil akhir
vd data.csv -b -o data.json        # konversi format tanpa membuka UI
vd -ro --no-overwrite data.csv     # hanya lihat: data tak bisa diubah, file tak bisa ditimpa
```

| Opsi | Default | Fungsi |
|---|---|---|
| `-f`, `--filetype` | (dari ekstensi) | format input |
| `--header N` | `1` | jumlah baris yang dibaca sebagai nama kolom |
| `--skip N` | `0` | lewati N baris sebelum header |
| `--delimiter` | `\t` | pemisah untuk tsv |
| `--csv-delimiter` | `,` | pemisah untuk csv |
| `--encoding` | `utf-8-sig` | encoding file input |
| `--save-filetype` | `tsv` | format default saat menyimpan |
| `--undo` | `True` | aktifkan undo/redo |
| `--quitguard` | `False` | minta konfirmasi sebelum keluar dari sheet yang diubah |
| `--default-width` | `20` | lebar kolom default |
| `--disp-date-fmt` | `%Y-%m-%d` | format tampilan tanggal |
| `--null-value` | `None` | nilai yang dihitung sebagai null |
| `--regex-flags` | `I` | flag regex (default: case-insensitive) |
| `-b`, `--batch` | `False` | mode tanpa UI |
| `-p`, `--play` | | file `.vdj` untuk di-replay |
| `-o`, `--output` | | simpan sheet terakhir setelah replay |
| `-ro`, `--readonly` | `False` | kunci data: edit sel, tambah/hapus baris, tambah/hapus/rename kolom ditolak |
| `--no-overwrite` | | jangan pernah menimpa file yang sudah ada saat menyimpan (`--overwrite=n`) |

`vd -h` menampilkan **semua** opsi beserta default dan penjelasannya, langsung
di terminal.  Opsi apa pun bisa dijadikan permanen di `~/.visidatarc`, misalnya
`options.quitguard = True`.  Lihat [customize.md](customize.md).

---

## 2. Keluar, bantuan, dan hal-hal "darurat"

| Tombol | Longname | Fungsi |
|---|---|---|
| `q` | quit-sheet | tutup sheet sekarang |
| `gq` | quit-all | keluar dari semua sheet (keluar VisiData) |
| `Shift+Q` | quit-sheet-free | tutup sheet dan bebaskan memori |
| `gShift+U` | undo-last-quit | buka lagi sheet yang terakhir ditutup |
| `Ctrl+H` / `Bksp` / `Alt+h` | menu-help | menu bantuan |
| `zCtrl+H` | help-commands | daftar perintah untuk sheet ini |
| `gzCtrl+H` | help-commands-all | daftar perintah untuk semua jenis sheet |
| `F1` / `gCtrl+H` | sysopen-help | buka man page |
| `Space` | exec-longname | **command palette**: cari perintah berdasarkan nama |
| `Ctrl+C` | cancel-sheet | hentikan proses yang sedang berjalan di sheet ini |
| `gCtrl+C` | cancel-all | hentikan semua proses |
| `Ctrl+E` | error-recent | lihat traceback error terakhir |
| `zCtrl+E` | error-cell | lihat traceback error di sel ini |
| `Ctrl+P` | open-statuses | riwayat pesan status |
| `Ctrl+L` | redraw | gambar ulang layar |
| `Ctrl+Z` | suspend | suspend proses (kembali dengan `fg`) |
| `Ctrl+V` | show-version | tampilkan versi |

**Penanda di status bar** (kanan bawah):

| Penanda | Arti |
|---|---|
| `[M]` | sheet sudah diubah dan belum disimpan |
| `[RO]` | sheet readonly (`-ro`): data tak bisa diubah, lihat bagian 9a |
| `[NO-OW]` | `--no-overwrite`: file yang sudah ada tak akan ditimpa |
| `[N hidden]` | ada N baris yang disembunyikan (`Shift+V`); `gShift+V` untuk menampilkan |

Menu atas: `Alt+f` File, `Alt+e` Edit, `Alt+v` View, `Alt+c` Column,
`Alt+r` Row, `Alt+d` Data, `Alt+p` Plot, `Alt+s` System, `Alt+h` Help.
Menu adalah cara terbaik untuk menemukan perintah yang lupa tombolnya.

---

## 3. Navigasi

| Tombol | Longname | Fungsi |
|---|---|---|
| `h` `j` `k` `l` / panah | go-left/down/up/right | gerak satu sel |
| `gh` / `gl` | go-leftmost / go-rightmost | ke kolom paling kiri / kanan |
| `gg` / `gk` / `Home` | go-top | ke baris pertama |
| `Shift+G` / `gj` / `End` | go-bottom | ke baris terakhir |
| `PgDn` / `Ctrl+F` | go-pagedown | turun satu halaman |
| `PgUp` / `Ctrl+B` | go-pageup | naik satu halaman |
| `Ctrl+Left` / `Ctrl+Right` | go-left-page / go-right-page | geser satu halaman kolom |
| `zr` | go-row-number | ke baris nomor N (mulai 0) |
| `zc` | go-col-number | ke kolom nomor N (mulai 0) |
| `c` | go-col-regex | ke kolom yang namanya cocok dengan regex |
| `<` / `>` | go-prev-value / go-next-value | ke baris dengan nilai berbeda di kolom ini |
| `z<` / `z>` | go-prev-null / go-next-null | ke sel null sebelumnya / berikutnya |
| `{` / `}` | go-prev-selected / go-next-selected | ke baris terpilih sebelumnya / berikutnya |
| `zz` | scroll-middle | taruh baris kursor di tengah layar |
| `zUp` / `zDown` | scroll-up / scroll-down | scroll tanpa memindah kursor |

---

## 4. Mencari

| Tombol | Longname | Fungsi |
|---|---|---|
| `/` / `?` | search-col / searchr-col | cari regex maju / mundur di kolom ini |
| `g/` / `g?` | search-cols / searchr-cols | cari regex di semua kolom yang terlihat |
| `n` / `Shift+N` | search-next / searchr-next | hasil berikutnya / sebelumnya |
| `z/` / `z?` | search-expr / searchr-expr | cari dengan ekspresi Python (nama kolom jadi variabel) |
| `r` | search-keys | ke baris yang key-nya cocok dengan regex |

---

## 5. Sheet dan Sheets Stack

| Tombol | Longname | Fungsi |
|---|---|---|
| `o` | open-file | buka file atau URL |
| `Shift+A` | open-new | sheet kosong baru |
| `Shift+S` | sheets-stack | daftar sheet di stack sekarang (untuk lompat/join) |
| `gShift+S` | sheets-all | daftar semua sheet di sesi ini |
| `Ctrl+^` | jump-prev | lompat ke sheet sebelumnya |
| `gCtrl+^` | jump-first | lompat ke sheet pertama |
| `Alt+1` ... `Alt+0` | jump-sheet-N | lompat ke sheet nomor N |
| `` ` `` | open-source | buka sheet sumber (induk) |
| `g<` / `g>` | open-source-prev / -next | sheet sebelumnya / berikutnya di index induk |
| `Ctrl+R` | reload-sheet | muat ulang dari sumber |
| `zCtrl+R` | reload-rows | muat ulang baris, kolom tetap |
| `Shift+Z` | splitwin-half | layar terbagi dua |
| `gShift+Z` | splitwin-close | tutup layar terbagi |
| `Tab` | splitwin-swap | pindah ke panel lain |
| `b` | sidebar-toggle | tampilkan / sembunyikan sidebar |

---

## 6. Kolom

| Tombol | Longname | Fungsi |
|---|---|---|
| `-` | hide-col | sembunyikan kolom |
| `gv` | unhide-cols | tampilkan semua kolom tersembunyi |
| `g-` | hide-uniform-cols | sembunyikan kolom yang isinya seragam |
| `^` | rename-col | ganti nama kolom |
| `g^` | rename-cols-row | pakai isi baris terpilih sebagai nama kolom |
| `!` | key-col | jadikan / batalkan kolom kunci |
| `z!` | key-col-off | batalkan kolom kunci |
| `Shift+H` / `Shift+L` | slide-left / slide-right | geser kolom satu posisi |
| `gShift+H` / `gShift+L` | slide-leftmost / slide-rightmost | geser kolom ke ujung |
| `_` | resize-col-max | lebar penuh / lebar default |
| `z_` | resize-col-input | atur lebar kolom ke N |
| `g_` | resize-cols-max | semua kolom lebar penuh |
| `z-` | resize-col-half | kecilkan lebar setengahnya |
| `v` | toggle-multiline | tampilkan isi sel panjang dalam beberapa baris |
| `Alt++` / `Alt+-` | setcol-precision-more / -less | tambah / kurangi angka di belakang koma |
| `Shift+C` | columns-sheet | **Columns Sheet**: kelola kolom sebagai tabel |

**Tipe kolom** (penting untuk sort, aggregate, dan plot yang benar):

| Tombol | Tipe | Tombol | Tipe |
|---|---|---|---|
| `~` | string | `z~` | any (tanpa tipe) |
| `#` | int | `z#` | len (panjang isi) |
| `%` | float | `z%` | float SI (1k, 2M) |
| `$` | currency | `z$` | angka dengan pemisah ribuan |
| `@` | date | `z@` | date dengan format kustom |

Di Columns Sheet, versi `g` (misalnya `g#`, `g-`, `g!`) berlaku untuk semua
kolom yang dipilih di sheet sumber.

---

## 7. Memilih baris (selection)

| Tombol | Longname | Fungsi |
|---|---|---|
| `s` / `u` / `t` | select-row / unselect-row / stoggle-row | pilih / lepas / toggle baris ini |
| `gs` / `gu` / `gt` | select-rows / unselect-rows / stoggle-rows | pilih / lepas / toggle semua baris |
| `zs` / `zu` / `zt` | select-before / ... | dari atas sampai kursor |
| `gzs` / `gzu` / `gzt` | select-after / ... | dari kursor sampai bawah |
| `\|` | select-col-regex | pilih baris yang cocok dengan regex di kolom ini |
| `g\|` | select-cols-regex | ... di kolom mana pun |
| `\` / `g\` | unselect-col-regex / unselect-cols-regex | lepas pilihan berdasarkan regex |
| `z\|` | select-expr | pilih dengan ekspresi Python, misalnya `harga > 100` |
| `z\` | unselect-expr | lepas pilihan dengan ekspresi Python |
| `,` | select-equal-cell | pilih baris yang nilainya sama dengan sel ini |
| `g,` | select-equal-row | pilih baris yang identik dengan baris ini |
| `"` | dup-selected | **filter**: sheet baru berisi baris terpilih saja |
| `g"` | dup-rows | salinan sheet dengan semua baris |
| `Shift+V` | hide-selected-rows | sembunyikan baris terpilih (atau baris di kursor bila tak ada yang terpilih) |
| `zShift+V` | hide-unselected-rows | **filter di tempat**: sisakan baris terpilih saja |
| `gShift+V` | unhide-rows | tampilkan lagi semua baris tersembunyi |

Pola "filter" di VisiData: **pilih** baris (`|`, `z|`, `,`), lalu `"` (sheet
baru) atau `zShift+V` (di sheet yang sama; kembalikan dengan `gShift+V`).
Baris tersembunyi tidak ikut dihitung atau dicari, dan status bar menampilkan
`[N hidden]`.  Hide **bukan** hapus: `Ctrl+S`, `gCtrl+S` dan save kolom tetap
menulis semua baris, di posisi aslinya.  Hanya `gd`/`d` yang membuat baris tidak
tersimpan.  Menyembunyikan baris tetap bisa dalam mode `-ro`.  Untuk menyalin
hanya baris yang terlihat ke sheet baru, pakai `g"` (dup-rows).
Berlaku juga di sheet pandas (`sheet.df` dan `sheet.rows` ikut berubah bersama).  Dari
kode Python tanpa command loop, `sheet.restoreHiddenRows()` mengembalikan semua baris
tersembunyi tanpa undo dan tanpa pesan status.

---

## 8. Mengurutkan

| Tombol | Longname | Fungsi |
|---|---|---|
| `[` / `]` | sort-asc / sort-desc | urutkan naik / turun berdasarkan kolom ini |
| `z[` / `z]` | sort-asc-change / sort-desc-change | tambahkan kolom ini ke urutan yang sudah ada |
| `g[` / `g]` | sort-keys-asc / sort-keys-desc | urutkan berdasarkan semua kolom kunci |

---

## 9. Mengedit data

| Tombol | Longname | Fungsi |
|---|---|---|
| `e` | edit-cell | edit sel |
| `ge` | setcol-input | isi kolom ini di baris terpilih dengan satu nilai |
| `Ctrl+O` | sysedit-cell | edit sel di `$EDITOR` (mode `-ro`: hanya lihat/salin; vim dibuka dengan `-M -R`, perubahan dibuang) |
| `Del` / `zd` | delete-cell | kosongkan sel (jadi None) |
| `gDel` / `gzd` | delete-cells | kosongkan kolom ini di baris terpilih |
| `a` | add-row | tambah baris kosong |
| `ga` | add-rows | tambah N baris kosong |
| `d` | delete-row | hapus baris |
| `gd` | delete-selected | hapus baris terpilih |
| `za` | addcol-new | tambah kolom kosong |
| `gza` | addcol-bulk | tambah N kolom kosong |
| `f` | setcol-fill | isi sel null dengan nilai non-null di atasnya |
| `gi` | setcol-incr | isi kolom dengan angka urut 1, 2, 3, ... |
| `g=` | setcol-expr | isi kolom (baris terpilih) dengan hasil ekspresi Python |
| `z=` | setcell-expr | isi sel ini dengan hasil ekspresi Python |
| `g*` | setcol-regex-subst | cari-ganti regex di kolom ini (baris terpilih) |
| `gz*` | setcol-regex-subst-all | cari-ganti regex di semua kolom |
| `Shift+J` / `Shift+K` | slide-down / slide-up | geser baris turun / naik |
| `zCtrl+S` | commit-sheet | tulis perubahan kembali ke sumber (**tidak bisa di-undo**) |

Dalam mode `-ro`, sebagian besar perintah di atas ditolak; lihat bagian 9a.

---

## 9a. Mode readonly (`-ro` / `--readonly`)

Untuk melihat dan menganalisis data tanpa risiko mengubahnya.

```bash
vd -ro data.csv                    # data terkunci
vd -ro --no-overwrite data.csv     # data terkunci DAN file tak bisa ditimpa saat save
```

| Ditolak (pesan `sheet is readonly`) | Tetap bisa |
|---|---|
| edit sel: `e`, `ge`, `g=`, `z=`, `Del`, `zd`, `f`, `gi`, `g*`, paste `zp`/`gzp` | navigasi, cari, pilih baris |
| tambah/hapus baris: `a`, `ga`, `p`, `P`, `d`, `gd`, `x`, `gx` | sort, freq, describe, pivot, plot |
| tambah kolom: `za`, `gza`, `=`, `:`, `;`, `i`, ... | hide kolom (`-`) dan hide baris (`Shift+V`, `zShift+V`) |
| rename kolom: `^`, `z^`, `g^`, `gz^` | geser baris (`J`/`K`), ubah tipe dan lebar kolom |
| di Columns Sheet: hapus/tambah baris (= kolom), edit `name` | `"` (sheet baru berisi baris terpilih), save |

- `Ctrl+O` tetap membuka sel di `$EDITOR` supaya isinya bisa **diseleksi dan
  disalin**.  vim/nvim/vi dibuka dengan `-M -R` sehingga buffer tak bisa
  diubah; untuk editor lain, apa pun yang diubah dibuang saat keluar.
- `-ro` **tidak** melindungi file: berbeda dengan VisiData asli, di fork ini
  perlindungan file adalah `--no-overwrite`.  Pakai keduanya kalau perlu.
- Membuka kunci di tengah sesi: `zShift+O` (opsi sheet ini), ubah `readonly`.
  `Shift+O` (opsi global) tidak cukup untuk file yang dibuka dari command line.

---

## 10. Kolom turunan (tanpa mengubah data asli)

| Tombol | Longname | Fungsi |
|---|---|---|
| `=` | addcol-expr | kolom baru dari ekspresi Python, misalnya `harga * qty` |
| `:` | addcol-split | pecah kolom dengan regex / pemisah |
| `;` | addcol-capture | ambil bagian teks dengan grup regex `(...)` |
| `*` | addcol-regex-subst | kolom baru hasil cari-ganti regex |
| `z;` | addcol-shell | kolom baru dari perintah shell (`$namaKolom` jadi variabel) |
| `i` | addcol-incr | kolom nomor urut |
| `zi` | addcol-incr-step | kolom nomor urut dengan langkah N |
| (`Space`) | addcol-incr-key | nomor urut yang mulai ulang setiap nilai kolom kunci berganti |
| `w` | addcol-window | kolom berisi jendela baris sebelum/sesudah (untuk moving average) |
| `'` | freeze-col | salinan beku kolom (nilai dihitung sekali) |
| `g'` | freeze-sheet | salinan beku seluruh sheet |
| `(` / `)` | expand-col / contract-col | buka / tutup kolom bersarang (JSON, dict, list) |
| `g(` / `g)` | expand-cols / contract-cols | untuk semua kolom |
| `z(` | expand-col-depth | buka sampai kedalaman N (0 = semuanya) |
| `zShift+M` | unfurl-col | pecah list/dict di kolom menjadi beberapa baris |

Di dalam ekspresi Python, nama kolom dipakai langsung sebagai variabel.  Nama
kolom yang ada spasinya bisa dipanggil lewat `row['nama kolom']`, atau diganti
namanya dulu dengan `^`.  `sheet` dan `col` juga tersedia.

---

## 11. Merangkum: frequency, aggregate, describe, pivot

| Tombol | Longname | Fungsi |
|---|---|---|
| `Shift+F` | freq-col | **Frequency Table**: hitung berapa kali tiap nilai muncul |
| `gShift+F` | freq-keys | frequency table berdasarkan semua kolom kunci |
| `zShift+F` | freq-summary | ringkasan 1 baris: total vs terpilih |
| `+` | aggregate-col | tambah aggregator ke kolom ini |
| `z+` | memo-aggregate | hitung aggregator di baris terpilih, simpan ke Memory Sheet |
| `Shift+I` | describe-sheet | **Describe Sheet**: statistik deskriptif semua kolom |
| `Shift+W` | pivot | **Pivot**: kelompokkan berdasarkan kolom kunci, ringkas kolom ini |
| `Shift+M` | melt | **Melt** (unpivot): kolom non-kunci jadi baris Variable/Value |
| `gShift+M` | melt-regex | melt dengan grup regex |
| `Shift+T` | transpose | tukar baris dan kolom |

Aggregator yang tersedia untuk `+`:
`avg` `mean` `median` `mode` `sum` `count` `distinct` `min` `max` `keymin`
`keymax` `stdev` `rank` `list`, persentil `p10` `p20` `p25` `p30` `p33` `p40`
`p50` `p60` `p67` `p70` `p75` `p80` `p90` `p95` `p99`, serta kuantil `q3`
`q4` `q5` `q10`.

**Di dalam Frequency Table:**

| Tombol | Fungsi |
|---|---|
| `Enter` | buka baris sumber yang masuk ke kelompok ini |
| `gEnter` | buka baris sumber dari semua kelompok terpilih |
| `zEnter` | buka sheet sumber *tanpa* kelompok ini |
| `s` / `u` | pilih / lepas kelompok, sekaligus memilih baris di sheet sumber |

Lihat [freq.md](freq.md) dan [group.md](group.md).

---

## 12. Menggabungkan sheet (join)

1. Buka kedua file, lalu jadikan kolom yang sama sebagai kunci (`!`) di masing-masing sheet.
2. `Shift+S` untuk membuka Sheets Stack, pilih sheet yang mau digabung (`s`).
3. Tekan `&` lalu pilih jenis join.

| Tombol | Longname | Fungsi |
|---|---|---|
| `&` (di sheet biasa) | join-sheets-top2 | gabungkan 2 sheet teratas di stack |
| `g&` (di sheet biasa) | join-sheets-all | gabungkan semua sheet di stack |
| `&` (di Sheets Sheet) | join-selected | gabungkan sheet terpilih |

| Jenis join | Hasil |
|---|---|
| `inner` | hanya baris yang key-nya cocok di semua sheet |
| `outer` | semua baris sheet pertama (seperti LEFT JOIN) |
| `full` | semua baris dari semua sheet (union) |
| `diff` | hanya baris yang *tidak* ada di semua sheet |
| `append` | tumpuk semua baris; kolom dari semua sheet |
| `concat` | tumpuk semua baris; kolom dan tipe dari sheet pertama |
| `extend` | baris dari sheet pertama; tambah kolom dari sheet lain |
| `merge` | semua baris; jika key cocok, pakai nilai terbaru yang tidak kosong |

Lihat [join.md](join.md).

---

## 13. Clipboard

| Tombol | Longname | Fungsi |
|---|---|---|
| `y` / `gy` | copy-row / copy-selected | salin baris / baris terpilih |
| `zy` / `gzy` | copy-cell / copy-cells | salin sel / kolom ini di baris terpilih |
| `x` / `gx` | cut-row / cut-selected | potong baris / baris terpilih |
| `p` / `Shift+P` | paste-after / paste-before | tempel baris sesudah / sebelum kursor |
| `zp` | paste-cell | tempel ke sel ini |
| `gzp` | setcol-clipboard | tempel ke kolom ini di baris terpilih |
| `zShift+Y` | syscopy-cell | salin sel ke clipboard sistem |
| `Shift+Y` / `gShift+Y` | syscopy-row / syscopy-selected | salin baris ke clipboard sistem |
| `zShift+P` | syspaste-cells | tempel dari clipboard sistem |

---

## 14. Menyimpan

| Tombol | Longname | Fungsi |
|---|---|---|
| `Ctrl+S` | save-sheet | simpan sheet; format mengikuti ekstensi (`.csv`, `.json`, `.xlsx`, ...) |
| `gCtrl+S` | save-all | simpan semua sheet ke satu file atau folder |
| `Ctrl+D` | save-cmdlog | simpan riwayat perintah sebagai `.vdj` (bisa di-replay) |

---

## 15. Grafik

| Tombol | Longname | Fungsi |
|---|---|---|
| `.` | plot-column | plot kolom numerik ini vs kolom kunci |
| `g.` | plot-numerics | plot semua kolom numerik vs kolom kunci |

Kolom kunci numerik jadi sumbu x; kolom kunci kategorikal jadi warna.
**Di dalam grafik:**

| Tombol | Fungsi |
|---|---|
| `+` / `-` | zoom in / zoom out |
| `_` | zoom agar semua data terlihat |
| `zz` | zoom ke kotak kursor |
| `Shift+H` `J` `K` `L` | ubah ukuran kotak kursor |
| `s` / `u` / `t` | pilih / lepas / toggle baris sumber di dalam kursor |
| `Enter` | buka baris sumber di dalam kursor |
| `x` / `y` | atur batas sumbu x / y |
| `gx` / `gy` | gambar garis referensi vertikal / horizontal |

Lihat [graph.md](graph.md).

---

## 16. Undo, riwayat, makro

| Tombol | Longname | Fungsi |
|---|---|---|
| `Shift+U` | undo-last | undo |
| `Shift+R` | redo-last | redo |
| `Shift+D` | cmdlog-sheet | riwayat perintah untuk sheet ini |
| `gShift+D` | cmdlog-all | riwayat perintah seluruh sesi |
| `m` | macro-record | mulai / berhenti merekam makro, lalu tentukan tombolnya |
| `gm` | macro-sheet | daftar makro yang ada |

Lihat [macros.md](macros.md) dan [save-restore.md](save-restore.md).

---

## 17. Sheet khusus (meta-sheet)

| Tombol | Sheet | Kegunaan |
|---|---|---|
| `Shift+C` | Columns Sheet | ubah nama, tipe, lebar, dan kunci banyak kolom sekaligus |
| `Shift+I` | Describe Sheet | min, max, mean, median, null, distinct per kolom |
| `Shift+O` | Options Sheet | ubah opsi global (`e` edit, `d` reset, `zCtrl+S` simpan ke config) |
| `zShift+O` | Options Sheet | opsi khusus sheet ini |
| `gShift+O` | open-config | buka `.visidatarc` |
| `Shift+S` / `gShift+S` | Sheets Sheet | lompat antar sheet, join |
| `Shift+D` | CommandLog | riwayat perintah |
| `Alt+Shift+M` | Memory Sheet | nilai yang disimpan dengan `Alt+m` / `z+` |
| `Ctrl+T` | Threads | proses yang sedang berjalan |
| `Ctrl+Y` / `zCtrl+Y` | Python object | lihat baris / sel sebagai objek Python |

Dari Python, `vd.view(obj)` membuka DataFrame pandas/polars, array numpy (1-D,
2-D, atau terstruktur), dan Table/RecordBatch pyarrow sebagai tabel; untuk
polars, `sheet.df` mengembalikan hasil edit.  Lihat [formats.md](formats.md#dataframes).

**DirSheet** (`vd folder/`): `Enter` buka file, `gEnter` buka semua file
terpilih, `` ` `` ke folder induk, `Ctrl+O` buka di `$EDITOR`.

---

## 18. Resep umum

**Menghitung nilai unik dalam satu kolom**
: arahkan ke kolom, `Shift+F`.

**Filter baris yang mengandung teks tertentu**
: `|` ketik regex, `Enter`, lalu `"` untuk sheet berisi hasilnya saja, atau
`zShift+V` untuk menyaring di sheet yang sama (`gShift+V` mengembalikan).

**Filter dengan kondisi angka**
: set tipe dulu (`#` atau `%`), `z|` ketik `umur >= 30`, lalu `"`.

**Total per kategori**
: di kolom angka tekan `%` lalu `+` dan pilih `sum`; kemudian pindah ke kolom
kategori dan tekan `Shift+F`.  Frequency Table akan punya kolom `harga_sum`.

**Pivot table**
: `!` di kolom baris, pindah ke kolom yang nilainya jadi kolom pivot, `Shift+W`.

**Hapus baris duplikat**
: `!` di kolom yang menentukan keunikan, lalu `gShift+F`; setiap baris hasilnya
adalah satu kombinasi unik.

**Bersihkan teks massal**
: `gs` pilih semua, `g*` ketik `regex/pengganti`.

**Konversi CSV ke JSON**
: `vd data.csv -b -o data.json`, atau di dalam VisiData `Ctrl+S` lalu ketik `data.json`.

**Jelajahi JSON bersarang**
: buka file, `(` pada kolom berisi dict/list, `zShift+M` untuk memecah list jadi baris.

**Melihat data tanpa risiko mengubahnya**
: `vd -ro --no-overwrite data.csv`; saring dengan `|` lalu `zShift+V`; salin
sebagian isi sel panjang dengan `Ctrl+O` (vim terbuka read-only).

**Ulangi pekerjaan yang sama besok**
: `Ctrl+D` simpan `kerja.vdj`, besok jalankan `vd -p kerja.vdj`.

---

## Rujukan lanjutan

- [navigate.md](navigate.md), [columns.md](columns.md), [rows.md](rows.md), [edit.md](edit.md): topik per bagian
- [formats.md](formats.md): semua format file yang didukung
- [customize.md](customize.md): `.visidatarc`, keybinding kustom
- `man vd` atau `F1`: referensi lengkap semua perintah dan opsi
