import os

import matplotlib

# Pencere açmadan doğrudan dosyaya çizmek için
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.ticker import FuncFormatter, LogLocator, NullFormatter

from backtest import EGRI_KLASORU
from config import BACKTEST_GRAFIK_KLASORU, ISLEM_MALIYETLERI, TL_VARLIKLAR
from gosterge_grafik import eksen_duzenle
from tl_grafik import YAZI_RENGI, tl_eksen_yazisi

# Çizilecek eğriler: (sütun adı, etiket, renk, çizgi stili, kalınlık)
# Renk kuralı, çizgi stili sinyal tabanını gösterir (düz: TL, kesikli: USD).
CIZGILER = [
    ("AL_TUT|-|-|TL", "AL_TUT", "#333333", "-", 1.8),
    ("TREND|tl|aylik|TL", "TREND (TL sinyal)", "#2a6fbb", "-", 1.2),
    ("TREND|usd|aylik|TL", "TREND (USD sinyal)", "#2a6fbb", "--", 1.2),
    ("MOMENTUM|tl|aylik|TL", "MOMENTUM (TL sinyal)", "#d9730d", "-", 1.2),
    ("MOMENTUM|usd|aylik|TL", "MOMENTUM (USD sinyal)", "#d9730d", "--", 1.2),
    ("TREND_MOMENTUM|tl|aylik|TL", "TREND_MOMENTUM (TL sinyal)", "#1a9e77", "-", 1.2),
    ("TREND_MOMENTUM|usd|aylik|TL", "TREND_MOMENTUM (USD sinyal)", "#1a9e77", "--", 1.2),
]


def grafik_ciz(varlik):
    """Üstte log ölçekte büyüme eğrileri, altta düşüş paneli olan PNG üretir."""
    kod = varlik["kod"]
    egriler = pd.read_csv(f"{EGRI_KLASORU}/{kod}.csv", index_col="Date", parse_dates=True)

    fig, (ust, alt) = plt.subplots(2, 1, figsize=(11, 7.5), sharex=True, height_ratios=[3, 1.4])

    for sutun, etiket, renk, stil, kalinlik in CIZGILER:
        egri = egriler[sutun]
        ust.plot(egri.index, egri, color=renk, linestyle=stil, linewidth=kalinlik, label=etiket)
        dusus = (egri / egri.cummax() - 1) * 100
        alt.plot(dusus.index, dusus, color=renk, linestyle=stil, linewidth=max(kalinlik - 0.3, 0.8))

    ust.set_yscale("log")
    ust.yaxis.set_major_locator(LogLocator(base=10, subs=(1, 2, 5), numticks=30))
    ust.yaxis.set_major_formatter(FuncFormatter(tl_eksen_yazisi))
    ust.yaxis.set_minor_formatter(NullFormatter())
    ust.set_title(f"{varlik['ad']}: aylık kontrollü kurallar", loc="left", fontsize=15, fontweight="bold")
    ust.set_ylabel("TL büyüme (başlangıç = 1, log ölçek)", color=YAZI_RENGI)
    ust.legend(loc="upper left", frameon=False, fontsize=9, ncol=2)
    eksen_duzenle(ust)

    alt.set_ylabel("Düşüş (%)", color=YAZI_RENGI)
    eksen_duzenle(alt)

    yol = f"{BACKTEST_GRAFIK_KLASORU}/{kod}.png"
    fig.tight_layout()
    fig.savefig(yol, dpi=150)
    plt.close(fig)
    print(f"[TAMAM] {varlik['ad']} -> {yol}")


def main():
    """Backtest'teki her varlık için büyüme ve düşüş grafiğini kaydeder."""
    os.makedirs(BACKTEST_GRAFIK_KLASORU, exist_ok=True)
    for kod in ISLEM_MALIYETLERI:
        grafik_ciz(next(v for v in TL_VARLIKLAR if v["kod"] == kod))


if __name__ == "__main__":
    main()
