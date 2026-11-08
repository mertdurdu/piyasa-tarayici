import os

import matplotlib

# Pencere açmadan doğrudan dosyaya çizmek için
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.ticker import FuncFormatter, LogLocator, NullFormatter

from config import GOSTERGE_GRAFIK_KLASORU, gosterge_dosya_yolu, gosterge_serileri
from tl_grafik import CIZGI_RENGI, IZGARA_RENGI, YAZI_RENGI, tl_eksen_yazisi

ORTALAMA_RENGI = "#d9730d"


def eksen_duzenle(eksen):
    """Bir grafik panelinin ızgara ve çerçeve görünümünü ayarlar."""
    eksen.grid(True, which="major", color=IZGARA_RENGI, linewidth=0.8)
    eksen.tick_params(colors=YAZI_RENGI, which="both", labelsize=9)
    eksen.spines[["top", "right"]].set_visible(False)
    eksen.spines[["left", "bottom"]].set_color(IZGARA_RENGI)


def grafik_ciz(seri):
    """İki panelli PNG üretir: üstte fiyat ve ortalama (log), altta yıllık volatilite."""
    varlik = seri["varlik"]
    tablo = pd.read_csv(gosterge_dosya_yolu(varlik["kod"], seri["taban"]), index_col="Date", parse_dates=True)

    fig, (ust, alt) = plt.subplots(2, 1, figsize=(11, 7), sharex=True, height_ratios=[3, 1])

    ust.plot(tablo.index, tablo["Kapanis"], color=CIZGI_RENGI, linewidth=1.2, label="Kapanış")
    ust.plot(tablo.index, tablo["Ortalama_280g"], color=ORTALAMA_RENGI, linewidth=1.6, label="280 günlük ortalama")
    ust.set_yscale("log")
    ust.yaxis.set_major_locator(LogLocator(base=10, subs=(1, 2, 5), numticks=30))
    ust.yaxis.set_major_formatter(FuncFormatter(tl_eksen_yazisi))
    ust.yaxis.set_minor_formatter(NullFormatter())
    ust.set_title(seri["ad"], loc="left", fontsize=15, fontweight="bold")
    ust.set_ylabel(f"{seri['taban'].upper()} (logaritmik ölçek)", color=YAZI_RENGI)
    ust.legend(loc="upper left", frameon=False, fontsize=10)
    eksen_duzenle(ust)

    alt.plot(tablo.index, tablo["Volatilite_Yillik_Yuzde"], color=CIZGI_RENGI, linewidth=1.1)
    alt.set_ylim(bottom=0)
    alt.set_ylabel("Yıllık volatilite (%)", color=YAZI_RENGI)
    eksen_duzenle(alt)

    yol = f"{GOSTERGE_GRAFIK_KLASORU}/{varlik['kod']}_{seri['taban']}.png"
    fig.tight_layout()
    fig.savefig(yol, dpi=150)
    plt.close(fig)
    print(f"[TAMAM] {seri['ad']} -> {yol}")


def main():
    """Tüm varlık ve tabanların gösterge grafiklerini kaydeder."""
    os.makedirs(GOSTERGE_GRAFIK_KLASORU, exist_ok=True)
    for seri in gosterge_serileri():
        grafik_ciz(seri)


if __name__ == "__main__":
    main()
