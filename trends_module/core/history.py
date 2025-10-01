# -*- coding: utf-8 -*-
"""
core/history.py
Raporları kalıcı tarihçeye ekler ve 24 saat / 7 gün deltalarını hesaplar
bu modül yalnızca **I/O ve zaman** işleri yapar; skor hesaplamaz
-read_json / save_json : core.utils ten gelir (otomatik klasör oluşturur)
-Zamanlar UTC ve timezone-aware ISO 8601 ('.isoformat()') olarak tutulur

kullanım:
from core.history import append_and_delta
report = append_and_delta(
    current=report,
    history_path="reports/trend_score_history.json,
    delta_24h= DELTA_24H,
    delta_7d= DELTA_7D,
    )
"""

from __future__ import annotations

import datetime
from typing import Any,Dict,List,Optional

from core.utils import read_json,save_json

# ------------------------------
#Yardımcı : ISO8601 -> aware UTC
# ------------------------------

def _parse_iso_utc(s:str) -> Optional[datetime.datetime]:
    """
    ISO 8601 stringi (Z ya da +00:00 ile) timezone-aware UTC datetime a çevirir
    hatalıysa none döner
    """
    if not s:
        return None
    try:
        s = s.replace("Z","+00:00") # 'Z' -> '+00:00'
        dt = datetime.datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=datetime.UTC)
        return dt.astimezone(datetime.UTC)
    except Exception:
        return None
        

#--------------------------
# Yardımcı : en yakın kayıt
#--------------------------
def _nearest(history: List[Dict[str,Any]],target_dt:datetime.datetime) -> Optional[Dict[str,Any]]:
    """
    'history' içinde 'target_dt' zamanına en yakın kaydı bulur.
    (tolerans uygulamıyoruz en yakın hangisiyse onu seçiyoruz)
    """
    best = None
    best_diff = None
    for rec in history:
        dt = _parse_iso_utc(rec.get("timestamp_utc",""))
        if not dt:
            continue
        diff = abs((target_dt -dt).total_seconds())
        if best is None or diff < best_diff:
            best,best_diff=rec,diff
    return best

#---------------------------------
# ana apı : tarihçiye ekle + delta
#---------------------------------

def append_and_delta(
        current:Dict[str,Any],
        history_path: str,
        delta_24h: datetime.timedelta,
        delta_7d: datetime.timedelta,
) -> Dict[str,Any]:
    """
        'current' raporunu tarihçeye ekler ve 24 saat / 7 gün deltalarını hesaplar.
    Dönüş olarak delta bilgisi eklenmiş **yeni** raporu verir.

    Beklenen 'current' alanları:
      - timestamp_utc: ISO8601 (UTC) string (örn. core.utils.utcnow_iso() ile)
      - trend_score: float
    Diğer alanlar (ratio, top list vb.) dokunulmadan korunur.

    """
    # 1) mevcut tarihçeyi yükle (yoksa [] ile başla)
    history: List[Dict[str,Any]] = read_json(history_path) or []

    # 2) hedef kıyas anları (UTC)
    now_utc = datetime.datetime.now(datetime.UTC)
    t24 = now_utc - delta_24h
    t7 = now_utc - delta_7d

    # 3) en yakın eski kayıtları bul
    rec24 = _nearest(history, t24)
    rec7 = _nearest(history, t7)

    # 4) Delta hesapla
    cur_score = float(current.get("trend_score",0.0))
    base24 = float((rec24 or {}).get("trend_score",cur_score))
    base7 = float((rec7 or {}).get("trend_score",cur_score))
    d24 = round(cur_score - base24,2)
    d7 = round(cur_score - base7,2)

    # 5) Raporu delta ile güncelle (kopya üzerinde)
    enriched = dict(current)
    enriched["delta"] = {"h24":d24,"d7":d7}

    # 6) tarihceye ekle ve kaydet
    history.append(enriched)
    save_json(history_path,history)

    return enriched