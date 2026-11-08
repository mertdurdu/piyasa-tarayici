import os

import matplotlib

# Pencere açmadan doğrudan dosyaya çizmek için
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.ticker import FuncFormatter, LogLocator, NullFormatter

from config import GRAFIK_KLASORU, TL_VARLIKLAR, tl_dosya_yolu

CIZGI_RENGI = "#2a6fbb"
YAZI_RENGI = "#555555"
IZGARA_RENGI = "#e4e4e4"


def tl_eksen_yazisi(deger, _konum):
    """Y ekseni değerlerini okunur yazar (1000 -> 1.000, 0.5 -> 0,5)."""
    if deger >= 10:
        return f"{deger:,.0f}".replace(",", ".")
    return f"{deger:g}".replace(".", ",")


def grafik_ciz(varlik):
    """Bir varlığın TL kapanış grafiğini logaritmik ölçekte PNG olarak kaydeder."""
    tablo = pd.read_csv(tl_dosya_yolu(varlik["kod"]), index_col="Date", parse_dates=True)

    fig, eksen = plt.subplots(figsize=(10, 5.5))
    eksen.plot(tablo.index, tablo["Close"], color=CIZGI_RENGI, linewidth=1.5)

    eksen.set_yscale("log")
    # Sadece 1, 2, 5 katlarına etiket koy; yoksa yazılar üst üste biner
    eksen.yaxis.set_major_locator(LogLocator(base=10, subs=(1, 2, 5), numticks=30))
    eksen.yaxis.set_major_formatter(FuncFormatter(tl_eksen_yazisi))
    eksen.yaxis.set_minor_formatter(NullFormatter())
    eksen.set_title(varlik["ad"], loc="left", fontsize=15, fontweight="bold")
    eksen.set_ylabel("TL (logaritmik ölçek)", color=YAZI_RENGI)

    eksen.grid(True, which="major", color=IZGARA_RENGI, linewidth=0.8)
    eksen.tick_params(colors=YAZI_RENGI, which="both", labelsize=9)
    eksen.spines[["top", "right"]].set_visible(False)
    eksen.spines[["left", "bottom"]].set_color(IZGARA_RENGI)

    yol = f"{GRAFIK_KLASORU}/{varlik['kod']}.png"
    fig.tight_layout()
    fig.savefig(yol, dpi=150)
    plt.close(fig)
    print(f"[TAMAM] {varlik['ad']} -> {yol}")


def main():
    """Tüm TL serilerinin grafiklerini grafikler/ klasörüne kaydeder."""
    os.makedirs(GRAFIK_KLASORU, exist_ok=True)
    for varlik in TL_VARLIKLAR:
        grafik_ciz(varlik)


if __name__ == "__main__":
    main()
