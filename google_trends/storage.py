"""
Depolama yardımcıları:
- Versiyonlu dosya yaz (timestamp içeren yeni dosya)
- İsteğe bağlı olarak 'latest' dosyasını da güncelle (sabit isim)
"""
import json
from datetime import datetime
from pathlib import Path
from utils.logger import info

def write_versioned(base_dir: Path, prefix: str, payload: dict, latest_path: Path | None = None) -> Path:
    """
    base_dir/prefix_YYYYmmddTHHMMSSZ.json dosyasını yazar.
    latest_path verilmişse aynı içeriği oraya da yazar (kolay tüketim için).
    """
    ts = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    path = base_dir / f"{prefix}_{ts}.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2))

    if latest_path:
        latest_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2))

    info("storage.written", versioned=str(path), latest=str(latest_path) if latest_path else None)
    return path
