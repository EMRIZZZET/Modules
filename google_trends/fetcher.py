"""
Google Trends veri çekici:
- pytrends ile anahtar kelimeler için "interest_over_time" verisini alır.
- Büyük listeleri küçük batch'lere bölerek ve aralarda bekleyerek limitlere saygılı davranır.
- Tenacity ile retry/backoff uygular.
- Çıktıyı versiyonlu bir RAW JSON dosyasına yazar ve yolunu döner.

RAW JSON şeması:
{
  "timestamp": "...UTC...",
  "geo": "TR",
  "timeframe": "today 3-m",
  "data": {
    "bitcoin": [{"date": "2025-05-01", "value": 34}, ...],
    "ethereum": [...]
  }
}
"""
import time, json
from datetime import datetime
from pathlib import Path
from tenacity import retry, wait_exponential, stop_after_attempt, retry_if_exception_type
from pytrends.request import TrendReq

from config.settings import BATCH_SIZE, SLEEP_BETWEEN_BATCH, TIMEFRAME, GEO, RAW_DIR
from utils.logger import info, warn

class FetchError(Exception):
    """Boş/Geçersiz veri geldiğinde retry tetiklemek için özel hata."""

@retry(
    wait=wait_exponential(multiplier=1, min=2, max=30),   # 2s, 4s, 8s ... 30s
    stop=stop_after_attempt(5),                            # max 5 deneme
    retry=retry_if_exception_type(FetchError)              # yalnız FetchError'da retry
)
def _fetch_chunk(pytrends: TrendReq, chunk: list, timeframe: str, geo: str):
    # pytrends payload hazırlama
    pytrends.build_payload(chunk, timeframe=timeframe, geo=geo)
    df = pytrends.interest_over_time()

    # Bazen boş/None dönebilir (rate-limit vb.)
    if df is None or df.empty:
        raise FetchError("empty dataframe from pytrends")

    # isPartial kolonunu düşür (eksik satır bilgisi, bize gerek yok)
    if "isPartial" in df.columns:
        df = df.drop(columns=["isPartial"])

    return df

def fetch_trends(keywords: list, timeframe: str = TIMEFRAME, geo: str = GEO) -> Path:
    info("fetch.begin", geo=geo, timeframe=timeframe, keywords=len(keywords))

    # tz=180 -> Istanbul (+03:00) dakika cinsinden (pytrends parametresi)
    pytrends = TrendReq(hl="en-US", tz=180)

    all_series = {}

    # Kelimeleri dilimle
    for i in range(0, len(keywords), BATCH_SIZE):
        chunk = keywords[i:i+BATCH_SIZE]
        # Güvenli fetch (retry'li)
        df = _fetch_chunk(pytrends, chunk, timeframe, geo)

        # DataFrame: satırlar tarih, sütunlar keywords (0-100)
        for kw in chunk:
            serie = df[kw].astype(int).reset_index()  # index=Datetime -> 'date' kolonu
            serie.columns = ["date", "value"]
            # Tarihi stringleştir (JSON uyumlu)
            serie["date"] = serie["date"].dt.strftime("%Y-%m-%d")
            # Sözlüğe ekle
            all_series.setdefault(kw, []).extend(serie.to_dict(orient="records"))

        info("fetch.chunk.ok", start=i, end=i+len(chunk))
        time.sleep(SLEEP_BETWEEN_BATCH)  # nazik bekleme

    # Nihai payload
    payload = {
        "timestamp": datetime.utcnow().isoformat(),
        "geo": geo,
        "timeframe": timeframe,
        "data": all_series
    }

    # Versiyonlu dosya adı (UTC timestamp)
    ts = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    out_path = RAW_DIR / f"raw_trends_{ts}.json"
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2))

    info("fetch.done", out=str(out_path))
    return out_path
