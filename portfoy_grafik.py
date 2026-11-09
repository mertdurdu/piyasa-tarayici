import os

import matplotlib

# Pencere açmadan doğrudan dosyaya çizmek için
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.ticker import FuncFormatter, LogLocator, NullFormatter

from config import PORTFOY_GRAFIK_KLASORU, PORTFOYLER
from gosterge_grafik import eksen_duzenle
from portfoy_backtest import egri_dosyasi
from tl_grafik import YAZI_RENGI, tl_eksen_yazisi

FILTRESIZ_RENK = "#2a6fbb"
FILTRELI_RENK = "#d9730d"
KIYAS_RENK = "#333333"


def grafik_ciz(portfoy):
    """Portföyün yıllık dengelemeli eğrilerini (filtreli versiyonu varsa onu da) P0 ile çizer."""
    calisma = "btc" if "bitcoin" in PORTFOYLER[portfoy]["agirliklar"] else "2006"
    egriler = pd.read_csv(egri_dosyasi(calisma), index_col="Date", parse_dates=True)

    cizgiler = [
        (f"{portfoy}|yok|yillik", f"{portfoy} filtresiz", FILTRESIZ_RENK, "-", 1.5),
        (f"{portfoy}|trend|yillik", f"{portfoy} trend filtreli", FILTRELI_RENK, "-", 1.5),
        ("P0|yok|yillik", "P0 (%100 dolar)", KIYAS_RENK, "--", 1.3),
    ]
    cizgiler = [cizgi for cizgi in cizgiler if cizgi[0] in egriler.columns]

    fig, (ust, alt) = plt.subplots(2, 1, figsize=(11, 7.5), sharex=True, height_ratios=[3, 1.4])
    for sutun, etiket, renk, stil, kalinlik in cizgiler:
        egri = egriler[sutun].dropna()
        ust.plot(egri.index, egri, color=renk, linestyle=stil, linewidth=kalinlik, label=etiket)
        dusus = (egri / egri.cummax() - 1) * 100
        alt.plot(dusus.index, dusus, color=renk, linestyle=stil, linewidth=max(kalinlik - 0.3, 0.8))

    ust.set_yscale("log")
    ust.yaxis.set_major_locator(LogLocator(base=10, subs=(1, 2, 5), numticks=30))
    ust.yaxis.set_major_formatter(FuncFormatter(tl_eksen_yazisi))
    ust.yaxis.set_minor_formatter(NullFormatter())
    ust.set_title(f"{portfoy}: {PORTFOYLER[portfoy]['ad']} (yıllık dengeleme)", loc="left", fontsize=14, fontweight="bold")
    ust.set_ylabel("TL büyüme (başlangıç = 1, log ölçek)", color=YAZI_RENGI)
    ust.legend(loc="upper left", frameon=False, fontsize=10)
    eksen_duzenle(ust)

    alt.set_ylabel("Düşüş (%)", color=YAZI_RENGI)
    eksen_duzenle(alt)

    yol = f"{PORTFOY_GRAFIK_KLASORU}/{portfoy}.png"
    fig.tight_layout()
    fig.savefig(yol, dpi=150)
    plt.close(fig)
    print(f"[TAMAM] {portfoy} -> {yol}")


def main():
    """P0 dışındaki her portföy için büyüme ve düşüş grafiğini kaydeder."""
    os.makedirs(PORTFOY_GRAFIK_KLASORU, exist_ok=True)
    for portfoy in PORTFOYLER:
        if portfoy != "P0":
            grafik_ciz(portfoy)


if __name__ == "__main__":
    main()
