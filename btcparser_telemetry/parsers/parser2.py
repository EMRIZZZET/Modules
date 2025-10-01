# parsers/parser2.py
import re
from typing import Optional
from datetime import datetime
from .parser_common import ParsedEvent
from utils.helpers import utcnow_iso as now_iso, safe_float

"""
BTCparser2 formatları:

1) Header satırı (blok bilgisi):
   - 2025-07-31 22:14:46.218; Block = 908014; Transactions = 4714; Records = 9274; Filtered = 0
   - 2025-07-31 22:14:46 Block:908014, Tx:4714, Records:9274, Filtered:0
   - 2025-07-31 22:14:46 height 908014; transactions 4714; records 9274; filtered 0

2) Filter data blokları (🔥 adresler):
   🔥🔥
   3HyZ931cpvKgMaeth5YXySW7gSX6nQihDB
   (Binance-Hot New)       # opsiyonel etiket
   +2499.99989680
   -2482.28412264
   in/out: 1/0
"""

# -------- Header regex --------
LINE_RE = re.compile(
    r"""
    (?P<ts>\d{4}-\d{2}-\d{2}\s\d{2}:\d{2}:\d{2}(?:\.\d+)?)
    [\s,;]*
    (?:(?:Block)|(?:Height))\s*[:=#]?\s*(?P<block>\d+)
    [\s,;]*
    (?:(?:Tx)|(?:TX)|(?:Transactions?))\s*[:=#]?\s*(?P<tx>\d+)
    [\s,;]*
    (?:Records?)\s*[:=#]?\s*(?P<rec>\d+)
    [\s,;]*
    (?:Filtered)\s*[:=#]?\s*(?P<filt>\d+)
    """,
    re.IGNORECASE | re.VERBOSE,
)

# -------- Filter block regex --------
FILTER_ADDR_RE = re.compile(r"^(bc1|[13])[a-zA-HJ-NP-Z0-9]{20,}$", re.IGNORECASE)
INOUT_RE = re.compile(r"in\s*/\s*out\s*:\s*(\d+)\s*/\s*(\d+)", re.IGNORECASE)
LABEL_RE = re.compile(r"^\(([^)]+)\)$")  # "(Binance-Hot ...)" gibi


def _parse_ts(ts_str: str) -> str:
    """YYYY-MM-DD HH:MM:SS(.mmm) -> ISO"""
    try:
        return datetime.fromisoformat(ts_str.replace(" ", "T")).isoformat()
    except Exception:
        return now_iso()


def parse_message(line: str) -> Optional[ParsedEvent]:
    """
    Header satırını ParsedEvent'e çevirir.
    """
    if not line or not line.strip():
        return None

    m = LINE_RE.search(line.strip())
    if not m:
        return None

    ts_iso = _parse_ts(m.group("ts"))
    block = int(m.group("block"))
    tx = int(m.group("tx"))
    rec = int(m.group("rec"))
    filt = int(m.group("filt"))

    return ParsedEvent(
        source="BTCparser2",
        event="block_activity",
        timestamp=ts_iso,
        block=block,
        tx_count=tx,
        records=rec,
        filtered=filt,
        raw=line.strip(),
    )


def parse_filter_block(block: str) -> Optional[ParsedEvent]:
    """
    Filter data kısmındaki adres bloklarını ParsedEvent'e çevirir.
    """
    lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
    if len(lines) < 2:
        return None

    # 🔥 satırını atla
    if lines[0].startswith("🔥"):
        lines = lines[1:]

    # adres satırı
    addr = lines[0] if FILTER_ADDR_RE.match(lines[0]) else None
    if not addr:
        return None

    label = None
    amounts = []
    in_count = out_count = None

    # geri kalan satırları işle
    for ln in lines[1:]:
        # label satırı
        m_lab = LABEL_RE.match(ln)
        if m_lab:
            label = m_lab.group(1).strip()
            continue

        # miktar satırları
        if ln.startswith("+") or ln.startswith("-"):
            num = safe_float(ln)
            if num is not None:
                amounts.append(num)
            continue

        # in/out: X/Y satırı
        m_io = INOUT_RE.search(ln)
        if m_io:
            in_count, out_count = int(m_io.group(1)), int(m_io.group(2))
            continue

    if not amounts:
        return None

    total_in = sum(a for a in amounts if a > 0)
    total_out = sum(a for a in amounts if a < 0)
    net = total_in + total_out

    return ParsedEvent(
        source="BTCparser2",
        event="wallet_activity",
        timestamp=now_iso(),
        address=addr,
        label=label,
        in_count=in_count,
        out_count=out_count,
        amount_in=total_in if total_in else None,
        amount_out=total_out if total_out else None,
        net=net,
        raw=block.strip(),
    )


__all__ = ["parse_message", "parse_filter_block"]
