"""denetci_kontrol.py testleri: yalnızca geçici git deposunda, sahte .env ve sahte config_yerel.py ile.

Gerçek .env ve config_yerel.py okunmaz: betik her zaman geçici depoda (cwd) ve açık yollarla çalışır.
Sahte değerler kaynakta sabit metin olarak durmaz, çalışma anında üretilir. Kullanıcının genel git
ayarı (imza, hook, şablon) geçici depoları etkilemesin diye GIT_CONFIG_GLOBAL boş bir dosyaya yönlendirilir.
"""

import os
import secrets
import subprocess
import sys

import pytest

import conftest

BETIK = str(conftest.KOK / "denetci_kontrol.py")


@pytest.fixture
def depo(tmp_path):
    """Boş geçici git deposu ve ona özel ortam değişkenleri."""
    klasor = tmp_path / "depo"
    klasor.mkdir()
    bos_ayar = tmp_path / "bos_gitconfig"
    bos_ayar.write_text("", encoding="utf-8")
    ortam = {
        **os.environ,
        "GIT_CONFIG_GLOBAL": str(bos_ayar),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "Test",
        "GIT_AUTHOR_EMAIL": "test@example.invalid",
        "GIT_COMMITTER_NAME": "Test",
        "GIT_COMMITTER_EMAIL": "test@example.invalid",
        "PYTHONIOENCODING": "utf-8",
    }
    subprocess.run(["git", "init", "-q", str(klasor)], check=True, env=ortam)
    assert os.path.normcase(str(klasor)) != os.path.normcase(str(conftest.KOK))
    return klasor, ortam


def _git(depo, *argumanlar):
    klasor, ortam = depo
    subprocess.run(["git", "-C", str(klasor), *argumanlar], check=True, env=ortam, capture_output=True)


def _yaz(depo, ad, icerik, commit=True):
    klasor, _ = depo
    (klasor / ad).write_text(icerik, encoding="utf-8")
    if commit:
        _git(depo, "add", ad)
        _git(depo, "commit", "-q", "-m", f"{ad} eklendi")


def _calistir(depo, *argumanlar):
    klasor, ortam = depo
    sonuc = subprocess.run([sys.executable, "-X", "utf8", BETIK, *argumanlar], cwd=klasor, env=ortam,
                           capture_output=True, encoding="utf-8", errors="replace", timeout=120)
    satirlar = sonuc.stdout.strip().splitlines()
    return sonuc.returncode, sonuc.stdout + sonuc.stderr, satirlar[-1] if satirlar else ""


def _sahte_anahtar():
    return "uydurma" + secrets.token_hex(12)


def _anahtar(depo, env_adi=".env"):
    klasor, _ = depo
    return _calistir(depo, "anahtar", "--env", str(klasor / env_adi), "--depo", str(klasor))


def _yerel(depo):
    klasor, _ = depo
    return _calistir(depo, "yerel-oran", "--dosya", str(klasor / "config_yerel.py"), "--depo", str(klasor))


def _gitignore(depo):
    _yaz(depo, ".gitignore", ".env\nconfig_yerel.py\n")


# --- anahtar ---------------------------------------------------------------


def test_anahtar_temiz_depo_gecer(depo):
    _gitignore(depo)
    _yaz(depo, "kod.py", "print('merhaba')\n")
    anahtar = _sahte_anahtar()
    _yaz(depo, ".env", f"EVDS_API_KEY={anahtar}\n", commit=False)
    kod, cikti, son = _anahtar(depo)
    assert kod == 0, cikti
    assert son == "SONUÇ: GEÇTİ (tarama tamamlandı)"
    assert anahtar not in cikti


def test_anahtar_izlenen_dosyada_bulunur_deger_yazilmaz(depo):
    _gitignore(depo)
    anahtar = _sahte_anahtar()
    _yaz(depo, ".env", f"EVDS_API_KEY={anahtar}\n", commit=False)
    _yaz(depo, "sizinti.py", f"ANAHTAR = '{anahtar}'\n")
    kod, cikti, son = _anahtar(depo)
    assert kod == 1, cikti
    assert son.startswith("SONUÇ: EŞLEŞME")
    assert "sizinti.py" in cikti
    assert anahtar not in cikti


def test_anahtar_yalnizca_gecmiste_bulunur(depo):
    _gitignore(depo)
    anahtar = _sahte_anahtar()
    _yaz(depo, ".env", f"EVDS_API_KEY={anahtar}\n", commit=False)
    _yaz(depo, "eski.py", f"X = '{anahtar}'\n")
    _yaz(depo, "eski.py", "X = None\n")
    kod, cikti, son = _anahtar(depo)
    assert kod == 1, cikti
    assert "eşleşen dosya: yok" in cikti
    assert "eşleşen geçmiş satırı: 0" not in cikti
    assert anahtar not in cikti


def test_env_git_te_izleniyorsa_eslesme(depo):
    _yaz(depo, ".env", f"EVDS_API_KEY={_sahte_anahtar()}\n")
    kod, cikti, son = _anahtar(depo)
    assert kod == 1, cikti
    assert ".env git'te izleniyor: evet" in cikti


def test_env_yoksa_dogrulanamadi(depo):
    _yaz(depo, "kod.py", "x = 1\n")
    kod, cikti, son = _anahtar(depo)
    assert kod == 2, cikti
    assert son.startswith("SONUÇ: DOĞRULANAMADI")


def test_anahtar_bossa_dogrulanamadi(depo):
    _gitignore(depo)
    _yaz(depo, "kod.py", "x = 1\n")
    _yaz(depo, ".env", "EVDS_API_KEY=\n", commit=False)
    kod, cikti, son = _anahtar(depo)
    assert kod == 2, cikti
    assert "anahtar okunamadı" in son


# --- yerel-oran ------------------------------------------------------------


def _sahte_oran():
    """0,0101 ile 0,0199 arasında, 4 ondalıklı uydurma oran (metin olarak)."""
    return f"0.01{secrets.randbelow(89) + 10:02d}"


def test_yerel_oran_temiz_depo_gecer(depo):
    _gitignore(depo)
    _yaz(depo, "kod.py", "x = 1\n")
    _yaz(depo, "config_yerel.py", f"ARAC_ALTIN_MAKAS = {_sahte_oran()}\n", commit=False)
    kod, cikti, son = _yerel(depo)
    assert kod == 0, cikti
    assert son == "SONUÇ: GEÇTİ (tarama tamamlandı)"
    assert "kontrol edilen değer sayısı: " in cikti


@pytest.mark.parametrize("bicim", ["nokta", "virgul", "yuzde"])
def test_yerel_oran_turkce_bicimler_bulunur(depo, bicim):
    _gitignore(depo)
    oran = _sahte_oran()  # ör. "0.0137"
    yuzde = f"{float(oran) * 100:.2f}".rstrip("0").rstrip(".").replace(".", ",")  # ör. "1,37"
    metin = {"nokta": oran, "virgul": oran.replace(".", ","), "yuzde": f"%{yuzde}"}[bicim]
    _yaz(depo, "README.md", f"Makas {metin} alındı.\n")
    _yaz(depo, "config_yerel.py", f"ARAC_ALTIN_MAKAS = {oran}\n", commit=False)
    kod, cikti, son = _yerel(depo)
    assert kod == 1, cikti
    assert "EŞLEŞME: ARAC_ALTIN_MAKAS -> README.md:1" in cikti
    assert metin not in cikti and oran not in cikti


def test_yerel_sozluk_anahtari_yazilmaz_ama_aranir(depo):
    """Sözlük anahtarı kişisel olabilir: çıktıda sıra numarasıyla anılır, kendisi yazılmaz; değer olarak aranır."""
    _gitignore(depo)
    anahtar = "hesap" + secrets.token_hex(6)
    _yaz(depo, "notlar.md", f"{anahtar} burada geçiyor.\n")
    _yaz(depo, "config_yerel.py", f"ORANLAR = {{'{anahtar}': 7}}\n", commit=False)
    kod, cikti, son = _yerel(depo)
    assert kod == 1, cikti
    assert "EŞLEŞME: ORANLAR[anahtar 0] -> notlar.md:1" in cikti
    assert anahtar not in cikti
    assert "kısa olduğu için aranmayan değer sayısı: 1" in cikti  # 7 tek haneli


def test_yerel_istisna_mesaji_ve_traceback_yazilmaz(depo):
    _gitignore(depo)
    _yaz(depo, "kod.py", "x = 1\n")
    gizli = _sahte_anahtar()
    _yaz(depo, "config_yerel.py", f"GIZLI = '{gizli}'\nraise ValueError(GIZLI)\n", commit=False)
    kod, cikti, son = _yerel(depo)
    assert kod == 2, cikti
    assert son == "SONUÇ: DOĞRULANAMADI (config_yerel.py çalıştırılamadı: ValueError)"
    assert gizli not in cikti
    assert "Traceback" not in cikti


def test_yerel_systemexit_dogrulanamadi(depo):
    """Açık bulgunun regresyon testi: SystemExit artık sessiz bitiş (Geçti) değil."""
    _gitignore(depo)
    _yaz(depo, "kod.py", "x = 1\n")
    _yaz(depo, "config_yerel.py", f"ORAN = {_sahte_oran()}\nraise SystemExit\n", commit=False)
    kod, cikti, son = _yerel(depo)
    assert kod == 2, cikti
    assert son == "SONUÇ: DOĞRULANAMADI (config_yerel.py çalıştırılamadı: SystemExit)"


def test_yerel_uyari_ve_print_deger_gostermez(depo):
    _gitignore(depo)
    _yaz(depo, "kod.py", "x = 1\n")
    gizli = secrets.token_hex(8)
    # Ham olmayan metindeki "\P" SyntaxWarning üretir; print de değeri yazmaya çalışır
    _yaz(depo, "config_yerel.py", f'YOL = "C:\\Pgizli{gizli}"\nprint(YOL)\n', commit=False)
    kod, cikti, son = _yerel(depo)
    assert kod == 0, cikti
    assert gizli not in cikti
    assert "bastırılan uyarı sayısı: 1" in cikti


def test_yerel_deger_yoksa_dogrulanamadi(depo):
    _gitignore(depo)
    _yaz(depo, "kod.py", "x = 1\n")
    _yaz(depo, "config_yerel.py", "X = None\n", commit=False)
    kod, cikti, son = _yerel(depo)
    assert kod == 2, cikti
    assert "kontrol edilecek değer yok" in son


def test_yerel_taranan_dosya_yoksa_dogrulanamadi(depo):
    klasor, _ = depo
    (klasor / ".git" / "info" / "exclude").write_text("config_yerel.py\n", encoding="utf-8")
    _yaz(depo, "config_yerel.py", f"ORAN = {_sahte_oran()}\n", commit=False)
    kod, cikti, son = _yerel(depo)
    assert kod == 2, cikti
    assert "taranan dosya yok" in son


def test_config_yerel_yoksa_dogrulanamadi(depo):
    _yaz(depo, "kod.py", "x = 1\n")
    kod, cikti, son = _yerel(depo)
    assert kod == 2, cikti
    assert "uygulanamaz" in son
