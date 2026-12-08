# Kariyer Kapısı ilanlarını bu bilgisayardan (Türkiye) toplayıp depoya gönderir.
# Neden: api.kariyerkapisi.gov.tr GitHub'ın yurt dışı sunucularına yanıt vermiyor; CI bu dosyayı
# 6 saatten yeniyse kullanır. Görev Zamanlayıcı ile saatlik (xx:05) çalışır; ayrı klonda (kpss-kk) çalışır,
# kullanıcının çalışma klasörüne dokunmaz. Yalnız data/kk_ilanlar.json ve data/kk_durum.json commit edilir.
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8   # Görev Zamanlayıcı altında python çıktısı bozuk görünmesin
$Kok = Split-Path -Parent $PSScriptRoot
$Gunluk = Join-Path $Kok "kk-log.txt"
$Python = "C:\Users\emiro\AppData\Local\Python\pythoncore-3.14-64\python.exe"

function Yaz($m) { "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $m" | Add-Content -Path $Gunluk -Encoding utf8 }

Set-Location $Kok
try {
    # Önceki yarım kalmış çalıştırmanın değişikliklerini at (dosyalar yeniden üretilir), sonra güncelle
    git checkout --quiet -- data/ 2>&1 | Out-Null
    git pull --rebase --quiet 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) { Yaz "git pull başarısız; çıkıldı"; exit 1 }

    & $Python -I -X utf8 toplayici/kariyerkapisi.py 2>&1 | Select-Object -Last 3 | ForEach-Object { Yaz "  $_" }
    if ($LASTEXITCODE -ne 0) { Yaz "kariyerkapisi.py hata kodu $LASTEXITCODE; gönderilmedi"; exit 1 }

    # Veri değişmediyse durum dosyası yalnız 3 saatte bir yenilenir (gereksiz commit olmasın; CI sınırı 6 saat)
    $degisti = (git status --porcelain -- data/kk_ilanlar.json)
    $eskiZaman = $null
    # ConvertFrom-Json tarihi yerel DateTime'a çevirip 3 saat kaydırıyor; metni doğrudan oku
    $m = [regex]::Match((Get-Content data/kk_durum.json -Raw -ErrorAction SilentlyContinue), '"zaman":\s*"([^"]+)"')
    if ($m.Success) { try { $eskiZaman = [DateTimeOffset]::Parse($m.Groups[1].Value).UtcDateTime } catch {} }
    $durumEski = (-not $eskiZaman) -or (((Get-Date).ToUniversalTime() - $eskiZaman).TotalHours -ge 3)
    if (-not $degisti -and -not $durumEski) { Yaz "değişiklik yok"; exit 0 }

    $zaman = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ss+00:00")
    [System.IO.File]::WriteAllText((Join-Path $Kok "data/kk_durum.json"), "{`"zaman`": `"$zaman`"}`n", (New-Object System.Text.UTF8Encoding $false))
    git add -- data/kk_ilanlar.json data/kk_durum.json
    git commit --quiet -m "Kariyer Kapısı verisi (yerel toplama, $zaman)" 2>&1 | Out-Null
    git push --quiet 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) {
        git pull --rebase --quiet 2>&1 | Out-Null; git push --quiet 2>&1 | Out-Null
        if ($LASTEXITCODE -ne 0) { Yaz "git push başarısız"; exit 1 }
    }
    Yaz "gönderildi (veri değişti: $([bool]$degisti))"
} catch {
    Yaz "HATA: $_"
    exit 1
}
