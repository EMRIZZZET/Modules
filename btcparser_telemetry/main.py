# main.py
from dotenv import load_dotenv
load_dotenv()  # .env ÖNCE yüklensin

import asyncio
from telethon import TelegramClient, events
from telethon.errors.rpcerrorlist import FloodWaitError

from config.settings import (
    API_ID,
    API_HASH,
    SESSION_NAME,
    ALLOWED_CHAT_IDS,
    EVENTS_JSONL,
    REPORT_EVERY_N_EVENTS,
    APP_LOG_FILE,
)
from utils.helpers import setup_logger, append_jsonl, split_blocks
from parsers import parser1, parser2, parser3
from scoring.report_generator import write_reports

logger = setup_logger(APP_LOG_FILE)

# Telethon client
client = TelegramClient(SESSION_NAME, API_ID, API_HASH)
parsed_since_report = 0

# --- chat_id normalize helper ---
ALLOWED_ID_SET = {int(cid) for cid in ALLOWED_CHAT_IDS.keys()}

def _normalize_chat_id(cid) -> int | None:
    return abs(int(cid)) if cid is not None else None

def _src_name_from_id(cid_pos: int) -> str:
    return ALLOWED_CHAT_IDS.get(cid_pos, "unknown")


@client.on(events.NewMessage(incoming=True))
async def on_message(event):
    """
    İzinli kanallardan gelen her mesajı parser1/2/3 ile dener.
    Çok satırlı mesajlarda split_blocks() ile birden fazla event çıkarabilir.
    Eşleşenler events.jsonl'e yazılır; her N olayda rapor güncellenir.
    """
    global parsed_since_report

    raw_chat_id = getattr(event, "chat_id", None)
    chat_id_pos = _normalize_chat_id(raw_chat_id)

    # DEBUG: gelen mesajı logla
    logger.info("Incoming message: chat_id=%s (norm=%s), preview=%r",
                raw_chat_id, chat_id_pos, (event.raw_text or "")[:80])

    # sadece izinli kanalları al
    if chat_id_pos not in ALLOWED_ID_SET:
        return

    text = (event.raw_text or "").strip()
    if not text:
        return

    source_name = _src_name_from_id(chat_id_pos)
    events_out = []

    # ---- Parser1 (tek satır) ----
    ev1 = parser1.parse_message(text)
    if ev1:
        events_out.append(ev1)

    # ---- Parser2 header ----
    ev2 = parser2.parse_message(text)
    if ev2:
        events_out.append(ev2)

    # ---- Parser2 filter blokları ----
    for blk in split_blocks(text.splitlines()):
        evf = parser2.parse_filter_block(blk)
        if evf:
            events_out.append(evf)

    # ---- Parser3 blokları ----
    for blk in split_blocks(text.splitlines()):
        ev3 = parser3.parse_message_block(blk)
        if ev3:
            events_out.append(ev3)

    if not events_out:
        return

    # ---- Kaydet & logla ----
    for ev in events_out:
        obj = ev.to_dict()

        ev_date = getattr(event, "date", None)
        if ev_date:
            obj["timestamp"] = ev_date.isoformat()

        obj["source"] = source_name

        append_jsonl(EVENTS_JSONL, obj)
        parsed_since_report += 1

        logger.info(
            "Parsed [%s] from %s block=%s addr=%s net=%s",
            obj.get("event"),
            source_name,
            obj.get("block"),
            obj.get("address"),
            obj.get("net"),
        )

    # ---- Rapor üret ----
    if parsed_since_report >= REPORT_EVERY_N_EVENTS:
        payload = write_reports()
        logger.info("Report updated: %s", payload)
        parsed_since_report = 0


async def main():
    logger.info(
        "Starting BTCParser Telemetry... Allowed: %s",
        ", ".join(f"{name}({cid})" for cid, name in ALLOWED_CHAT_IDS.items()),
    )
    async with client:
        await client.run_until_disconnected()


if __name__ == "__main__":
    if not API_ID or not API_HASH:
        logger.error("API_ID / API_HASH boş. Lütfen .env içine ekle.")
    try:
        asyncio.run(main())
    except FloodWaitError as e:
        logger.error("FloodWaitError: %s", e)
    except KeyboardInterrupt:
        logger.info("Shutting down by keyboard interrupt.")
