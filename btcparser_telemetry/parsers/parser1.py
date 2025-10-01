#parser/parser1.py
import re
from datetime import datetime
from typing import Optional
from .parser_common import ParsedEvent
from utils.helpers import utcnow_iso as now_iso

"""
Beklenen örnek format(lar):
- 2025-07-31 06:25:10.434 1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa created 29.04.2010 🔥🔥 -50.00000000 block:907915
- 2025-07-31 06:25:10 3FZbgi29cpjq2GjdwV8eyHuJJnkLtktZc5 Created 10.01.2011 -12.5 height=908014
- 2025-07-31 06:25:10 bc1qxyz... created 29.04.2010 +100.0 block 907915

Notlar:
- timestamp: "YYYY-MM-DD HH:MM:SS(.mmm)" (UTC varsayımı)
- address: en az 10 karakter (btc address karakter kümesi), 1/3/bc1 ile başlayabilir ama çok sıkı doğrulama yapmıyoruz.
- created: "DD.MM.YYYY"
- amount: +/-, ondalık olabilir
- block/height: block|height + :, =, boşluk desteklenir
"""
LINE_RE = re.compile(
    r"""
    (?P<ts>\d{4}-\d{2}-\d{2}\s\d{2}:\d{2}:\d{2}(?:\.\d+)?)
    \s+
    (?P<addr>[A-Za-z0-9:]{10,})
    \s+
    (?:(?:created)|(?:Created))\s+(?P<created>\d{2}\.\d{2}\.\d{4})
    .*?
    (?P<amount>[+\-]?\d+(?:\.\d+)?)
    (?:\s*btc)?                         # 'btc' yazılmış olabilir, opsiyonel
    .*?
    (?:(?:block)|(?:height))\s*[:=#]?\s*(?P<block>\d+)
    """,

    re.IGNORECASE | re.VERBOSE,
)

def _parse_ts(ts_str: str) -> str:
    """Kaynak zamanını ISO-8601'e çevir; hata olursa now_iso() döner."""
    try:
        # 'YYYY-MM-DD HH:MM:SS(.mmm)' -> ISO
        return datetime.fromisoformat(ts_str.replace(" ", "T")).isoformat()
    except Exception:
        return now_iso()

def _parse_created_date(d: str) -> Optional[str]:
    """'DD.MM.YYYY' -> 'YYYY-MM-DD'"""
    try:
        return datetime.strptime(d, "%d.%m.%Y").date().isoformat()
    except Exception:
        return None

def parse_message(line: str) -> Optional[ParsedEvent]:
    """
    Tek satırlık BTCparser1 'dormant wakeup' mesajını ParsedEvent'e çevirir.
    Eşleşmezse None döner.
    """
    if not line or not line.strip():
        return None

    m = LINE_RE.search(line.strip())
    if not m:
        return None

    ts_iso = _parse_ts(m.group("ts"))
    created_iso = _parse_created_date(m.group("created"))
    addr = m.group("addr")
    amt = float(m.group("amount"))
    block = int(m.group("block"))

    return ParsedEvent(
        source="BTCparser1",
        event="dormant_wakeup",
        timestamp=ts_iso,
        block=block,
        address=addr,
        amount_in=amt if amt > 0 else None,
        amount_out=amt if amt < 0 else None,
        net=amt,
        created_date=created_iso,
        raw=line.strip(),
    )

__all__ = ["parse_message"]