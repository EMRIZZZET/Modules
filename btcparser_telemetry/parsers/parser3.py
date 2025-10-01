# parsers/parser3.py
import re
from typing import Optional, List
from .parser_common import ParsedEvent
from utils.helpers import utcnow_iso as now_iso, safe_float

"""
BTCparser3 blokları iki tip:
1) 🔥 adres blokları:
   🔥🔥
   bc1qexample...
   (Binance-Hot New)     # opsiyonel etiket
   +8738.53403041
   -4978.63277261
   in/out: 162/571

2) Konsolide istatistik blokları:
   WORKERS
   received 59889.28629033 (31.71%) to 135791 addresses
   sent 58371.36049662 (30.96%) from 104966 addresses
   difference = 1517.92579371
   ... veya ONE WAY / TRANSIT / WORKERS-1 / WORKERS-10 ...
"""

# ---- Adres blokları için yardımcı regex'ler ----
ADDRESS_RE = re.compile(r"^(bc1|[13])[a-zA-HJ-NP-Z0-9]{20,}$", re.IGNORECASE)
INOUT_RE   = re.compile(r"in\s*/\s*out\s*:\s*(\d+)\s*/\s*(\d+)", re.IGNORECASE)
LABEL_RE   = re.compile(r"^\(([^)]+)\)$")  # "(Binance-Hot New)" gibi

# ---- İstatistik blokları için regex'ler ----
STATS_HEADER_RE = re.compile(r"^(WORKERS(?:-\d+)?|WORKERs-\d+|ONE WAY|TRANSIT)$", re.IGNORECASE)
RECEIVED_RE     = re.compile(r"received\s+([0-9.,]+)\s*\(([\d.,]+)%\)\s*to\s+(\d+)\s+addresses", re.IGNORECASE)
SENT_RE         = re.compile(r"sent\s+([0-9.,]+)\s*\(([\d.,]+)%\)\s*from\s+(\d+)\s+addresses", re.IGNORECASE)
DIFF_RE         = re.compile(r"difference\s*=\s*([-0-9.,]+)", re.IGNORECASE)
TRANSIT_RE      = re.compile(r"transit\s+([0-9.,]+)\s*\(([\d.,]+)%\)\s*from\s+(\d+)\s+addresses", re.IGNORECASE)


def _extract_address(lines: List[str]) -> Optional[str]:
    for ln in lines:
        cand = ln.strip()
        if ADDRESS_RE.match(cand):
            return cand
    return None


def _extract_amounts_inout_and_label(lines: List[str]):
    """
    +/− miktarları, opsiyonel in/out sayıları ve opsiyonel (LABEL) satırını ayrıştırır.
    Döner: (amounts: List[float], in_count: Optional[int], out_count: Optional[int], label: Optional[str])
    """
    amounts: List[float] = []
    in_count = out_count = None
    label = None

    for ln in lines:
        s = ln.strip()
        if not s:
            continue

        # Etiket satırı "(...)" şeklinde olabilir
        m_label = LABEL_RE.match(s)
        if m_label:
            label = m_label.group(1).strip()
            continue

        # Miktar satırları
        if s.startswith("+") or s.startswith("-"):
            num = safe_float(s)
            if num is not None:
                amounts.append(num)
            continue

        # in/out: X/Y satırı
        m_io = INOUT_RE.search(s)
        if m_io:
            in_count, out_count = int(m_io.group(1)), int(m_io.group(2))
            continue

    return amounts, in_count, out_count, label


def parse_message_block(block: str) -> Optional[ParsedEvent]:
    """
    🔥 adres bloklarını ParsedEvent(wallet_activity) olarak döndürür.
    Eşleşmezse None.
    """
    if not block or not block.strip():
        return None

    lines = [ln for ln in (block.strip().splitlines()) if ln.strip()]
    if len(lines) < 2:
        return None

    # Başta 🔥🔥🔥 vs. varsa at
    if lines[0].startswith("🔥"):
        lines = lines[1:]

    # Adresi bul
    address = _extract_address(lines)
    if not address:
        return None

    # Adres satırından sonraki kısımda label, amounts ve in/out arıyoruz
    # adres satırının index'ini bul
    addr_idx = next(i for i, ln in enumerate(lines) if ADDRESS_RE.match(ln.strip()))
    tail = lines[addr_idx + 1 :]

    amounts, in_count, out_count, label = _extract_amounts_inout_and_label(tail)
    if not amounts:
        return None

    total_in = sum(a for a in amounts if a > 0)
    total_out = sum(a for a in amounts if a < 0)
    net = total_in + total_out

    return ParsedEvent(
        source="BTCparser3",
        event="wallet_activity",
        timestamp=now_iso(),          # Telethon varsa main.py’de override edilir
        address=address,
        label=label,
        in_count=in_count,
        out_count=out_count,
        amount_in=total_in if total_in else None,
        amount_out=total_out if total_out else None,  # negatif toplam
        net=net,
        raw=block.strip(),
    )


def parse_stats_block(block: str) -> Optional[ParsedEvent]:
    """
    WORKERS / ONE WAY / TRANSIT vb. istatistik bloklarını ParsedEvent(consolidated_stats) olarak döndürür.
    Eşleşmezse None.
    """
    if not block or not block.strip():
        return None

    lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
    if not lines:
        return None

    head = lines[0]
    if not STATS_HEADER_RE.match(head):
        return None

    meta = {"section": head}

    rec_m = next((RECEIVED_RE.search(ln) for ln in lines if RECEIVED_RE.search(ln)), None)
    if rec_m:
        meta["received_btc"] = float(rec_m.group(1).replace(",", ""))
        meta["received_pct"] = float(rec_m.group(2).replace(",", ""))
        meta["received_addresses"] = int(rec_m.group(3))

    sent_m = next((SENT_RE.search(ln) for ln in lines if SENT_RE.search(ln)), None)
    if sent_m:
        meta["sent_btc"] = float(sent_m.group(1).replace(",", ""))
        meta["sent_pct"] = float(sent_m.group(2).replace(",", ""))
        meta["sent_addresses"] = int(sent_m.group(3))

    diff_m = next((DIFF_RE.search(ln) for ln in lines if DIFF_RE.search(ln)), None)
    if diff_m:
        meta["difference_btc"] = float(diff_m.group(1).replace(",", ""))

    tr_m = next((TRANSIT_RE.search(ln) for ln in lines if TRANSIT_RE.search(ln)), None)
    if tr_m:
        meta["transit_btc"] = float(tr_m.group(1).replace(",", ""))
        meta["transit_pct"] = float(tr_m.group(2).replace(",", ""))
        meta["transit_addresses"] = int(tr_m.group(3))

    return ParsedEvent(
        source="BTCparser3",
        event="consolidated_stats",
        timestamp=now_iso(),
        meta=meta,
        raw=block.strip(),
    )


__all__ = ["parse_message_block", "parse_stats_block"]
