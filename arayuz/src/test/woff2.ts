/**
 * WOFF2 okuyucu (yalnızca testler için, bağımlılıksız; Brotli node:zlib'den). Font dosyasının cmap tablosundan
 * hangi karakterlerin glifi olduğunu okur. Fontsource her alt kümeyi
 * (latin, latin-ext) ayrı dosyada ve CSS'te unicode-range ile verir; tarayıcı bir karakter için o aralığı
 * kapsayan dosyayı indirir, glif yoksa yığındaki sonraki fonta geçer. Test aynı yolu izler.
 * Biçim: https://www.w3.org/TR/WOFF2/ (tablo dizini, UIntBase128), OpenType cmap biçim 4 ve 12.
 */
import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { brotliDecompressSync } from "node:zlib";

// WOFF2 bilinen tablo etiketleri (bayrağın alt 6 biti bu listedeki sıradır; 63 = etiket ayrıca yazılı)
const BILINEN = [
  "cmap", "head", "hhea", "hmtx", "maxp", "name", "OS/2", "post", "cvt ", "fpgm", "glyf", "loca", "prep", "CFF ",
  "VORG", "EBDT", "EBLC", "gasp", "hdmx", "kern", "LTSH", "PCLT", "VDMX", "vhea", "vmtx", "BASE", "GDEF", "GPOS",
  "GSUB", "EBSC", "JSTF", "MATH", "CBDT", "CBLC", "COLR", "CPAL", "SVG ", "sbix", "acnt", "avar", "bdat", "bloc",
  "bsln", "cvar", "fdsc", "feat", "fmtx", "fvar", "gvar", "hsty", "just", "lcar", "mort", "morx", "opbd", "prop",
  "trak", "Zapf", "Silf", "Glat", "Gloc", "Feat", "Sill",
];

/** WOFF2 dosyasının tablolarını açar (dönüştürülmüş glyf/loca/hmtx ham kalır; burada kullanılmaz). */
export function tablolar(dosya: Buffer): Map<string, Buffer> {
  if (dosya.toString("latin1", 0, 4) !== "wOF2") throw new Error("WOFF2 dosyası değil.");
  if (dosya.toString("latin1", 4, 8) === "ttcf") throw new Error("Font koleksiyonu desteklenmiyor.");
  const tabloSayisi = dosya.readUInt16BE(12);
  const sikistirilmisBoyut = dosya.readUInt32BE(20);
  let i = 48;
  const bayt = () => {
    const b = dosya[i];
    if (b === undefined) throw new Error("WOFF2 tablo dizini kesik.");
    i += 1;
    return b;
  };
  const base128 = () => {
    let deger = 0;
    for (let k = 0; k < 5; k += 1) {
      const b = bayt();
      deger = deger * 128 + (b & 0x7f);
      if ((b & 0x80) === 0) return deger;
    }
    throw new Error("Geçersiz UIntBase128.");
  };
  const girdiler: { etiket: string; uzunluk: number }[] = [];
  for (let t = 0; t < tabloSayisi; t += 1) {
    const bayrak = bayt();
    let etiket = BILINEN[bayrak & 0x3f];
    if ((bayrak & 0x3f) === 63) {
      etiket = dosya.toString("latin1", i, i + 4);
      i += 4;
    }
    if (etiket === undefined) throw new Error("Bilinmeyen tablo etiketi.");
    const surum = bayrak >> 6;
    const asilUzunluk = base128();
    // glyf/loca'da sürüm 0 dönüşümlü, 3 dönüşümsüz; diğerlerinde 0 dönüşümsüz (hmtx için 1 dönüşümlü)
    const donusumlu = etiket === "glyf" || etiket === "loca" ? surum === 0 : surum !== 0;
    girdiler.push({ etiket, uzunluk: donusumlu ? base128() : asilUzunluk });
  }
  const veri = brotliDecompressSync(dosya.subarray(i, i + sikistirilmisBoyut));
  const sonuc = new Map<string, Buffer>();
  let konum = 0;
  for (const g of girdiler) {
    sonuc.set(g.etiket, veri.subarray(konum, konum + g.uzunluk));
    konum += g.uzunluk;
  }
  if (konum !== veri.length) throw new Error("WOFF2 tablo uzunlukları açılan veriyle tutmuyor.");
  return sonuc;
}

/** cmap'te glifi (0 dışında glif numarası) olan kod noktaları; yalnızca sorulanlar denetlenir. */
export function glifiOlanlar(cmap: Buffer, kodlar: readonly number[]): Set<number> {
  const altTabloSayisi = cmap.readUInt16BE(2);
  let bicim4: number | null = null;
  let bicim12: number | null = null;
  for (let k = 0; k < altTabloSayisi; k += 1) {
    const platform = cmap.readUInt16BE(4 + k * 8);
    const kodlama = cmap.readUInt16BE(6 + k * 8);
    const ofset = cmap.readUInt32BE(8 + k * 8);
    const bicim = cmap.readUInt16BE(ofset);
    const unicode = platform === 0 || (platform === 3 && (kodlama === 1 || kodlama === 10));
    if (!unicode) continue;
    if (bicim === 12) bicim12 = ofset;
    if (bicim === 4) bicim4 = ofset;
  }
  const var_ = new Set<number>();
  if (bicim12 !== null) {
    const grupSayisi = cmap.readUInt32BE(bicim12 + 12);
    for (const kod of kodlar) {
      for (let g = 0; g < grupSayisi; g += 1) {
        const o = bicim12 + 16 + g * 12;
        const bas = cmap.readUInt32BE(o);
        const son = cmap.readUInt32BE(o + 4);
        if (kod >= bas && kod <= son) {
          if (cmap.readUInt32BE(o + 8) + (kod - bas) !== 0) var_.add(kod);
          break;
        }
      }
    }
    return var_;
  }
  if (bicim4 === null) throw new Error("Unicode cmap alt tablosu yok.");
  const segIki = cmap.readUInt16BE(bicim4 + 6);
  const sonlar = bicim4 + 14;
  const baslar = sonlar + segIki + 2;
  const deltalar = baslar + segIki;
  const aralikOfsetleri = deltalar + segIki;
  for (const kod of kodlar) {
    if (kod > 0xffff) continue;
    for (let s = 0; s < segIki / 2; s += 1) {
      if (cmap.readUInt16BE(sonlar + s * 2) < kod) continue;
      const bas = cmap.readUInt16BE(baslar + s * 2);
      if (bas > kod) break;
      const delta = cmap.readInt16BE(deltalar + s * 2);
      const aralikKonumu = aralikOfsetleri + s * 2;
      const aralikOfseti = cmap.readUInt16BE(aralikKonumu);
      let glif: number;
      if (aralikOfseti === 0) {
        glif = (kod + delta) & 0xffff;
      } else {
        const ham = cmap.readUInt16BE(aralikKonumu + aralikOfseti + (kod - bas) * 2);
        glif = ham === 0 ? 0 : (ham + delta) & 0xffff;
      }
      if (glif !== 0) var_.add(kod);
      break;
    }
  }
  return var_;
}

interface YuzTanimi {
  aile: string;
  dosya: string;
  araliklar: [number, number][];
}

/** Fontsource CSS dosyasındaki @font-face tanımları: aile, woff2 dosyasının tam yolu, unicode-range. */
export function yuzTanimlari(cssYolu: string): YuzTanimi[] {
  const css = readFileSync(cssYolu, "utf8");
  const yuzler: YuzTanimi[] = [];
  for (const blok of css.matchAll(/@font-face\s*{([^}]*)}/g)) {
    const govde = blok[1] ?? "";
    const aile = /font-family:\s*["']([^"']+)["']/.exec(govde)?.[1];
    const dosya = /url\(\s*["']?([^"')]+\.woff2)["']?\s*\)/.exec(govde)?.[1];
    const aralik = /unicode-range:\s*([^;]+);/.exec(govde)?.[1];
    if (!aile || !dosya || !aralik) throw new Error(`Beklenmeyen @font-face: ${cssYolu}`);
    yuzler.push({
      aile,
      dosya: resolve(dirname(cssYolu), dosya),
      araliklar: aralik.split(",").map((p) => {
        const [bas, son] = p.trim().replace(/^U\+/i, "").split("-");
        const b = parseInt(bas ?? "", 16);
        return [b, son ? parseInt(son, 16) : b];
      }),
    });
  }
  return yuzler;
}

/**
 * Her karakter için: o karakteri unicode-range'i kapsayan dosyalardan en az birinde glif var mı? Tarayıcı
 * yalnızca aralığı kapsayan dosyaya bakar; aralık kapsamıyorsa ya da glif yoksa karakter yedek fonttan gelir.
 */
export function glifDenetimi(cssYolu: string, karakterler: readonly string[], aile?: string): Record<string, boolean> {
  // Aynı CSS'te birden çok aile olabilir (index.css): yalnızca istenen ailenin yüzleri
  const yuzler = yuzTanimlari(cssYolu).filter((y) => aile === undefined || y.aile === aile);
  const onbellek = new Map<string, Map<string, Buffer>>();
  const ac = (dosya: string) => {
    let t = onbellek.get(dosya);
    if (!t) {
      t = tablolar(readFileSync(dosya));
      onbellek.set(dosya, t);
    }
    return t;
  };
  const sonuc: Record<string, boolean> = {};
  for (const karakter of karakterler) {
    const kod = karakter.codePointAt(0) ?? 0;
    const kapsayanlar = yuzler.filter((y) => y.araliklar.some(([b, s]) => kod >= b && kod <= s));
    sonuc[karakter] = kapsayanlar.some((y) => {
      const cmap = ac(y.dosya).get("cmap");
      if (!cmap) throw new Error("cmap tablosu yok.");
      return glifiOlanlar(cmap, [kod]).has(kod);
    });
  }
  return sonuc;
}
