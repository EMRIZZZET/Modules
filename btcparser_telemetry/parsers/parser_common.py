# parsers/parser_common.py
from dataclasses import dataclass, asdict
from typing import Optional, Dict, Any
from utils.helpers import utcnow_iso as now_iso  # tek yerden zaman

@dataclass
class ParsedEvent:
    """
    Tüm parserların normalize ederek döndürdüğü tek tip event şeması.
    """
    source: str                     # 'BTCparser1' | 'BTCparser2' | 'BTCparser3'
    event: str                      # 'dormant_wakeup' | 'block_activity' | 'wallet_activity' | 'consolidated_stats'
    timestamp: str                  # ISO-8601 UTC zaman (kaynakta varsa onu, yoksa now_iso())

    # --- opsiyoneller (kaynak formatına göre dolabilir) ---
    block: Optional[int] = None
    address: Optional[str] = None

    # miktarlar (BTC)
    amount_in: Optional[float] = None     # pozitif toplam
    amount_out: Optional[float] = None    # negatif toplam (eksi değer olabilir)
    net: Optional[float] = None           # amount_in + amount_out

    # header bilgileri
    records: Optional[int] = None
    tx_count: Optional[int] = None
    filtered: Optional[int] = None

    # BTCparser1'e özgü
    created_date: Optional[str] = None    # 'YYYY-MM-DD'

    # yeni alanlar 🔥
    in_count: Optional[int] = None        # "in/out: X/Y" -> X
    out_count: Optional[int] = None       # "in/out: X/Y" -> Y
    label: Optional[str] = None           # örn. "Binance-Hot", "Bitfinex-1"
    meta: Optional[Dict[str, Any]] = None # konsolide istatistikler vb. için serbest alan

    # debug
    raw: Optional[str] = None             # orijinal mesaj/metin

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
