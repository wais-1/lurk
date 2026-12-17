"""Клиент GigaChat. Ответы запрашиваются построчно: обрезанный ответ
не ломает разбор (в отличие от JSON)."""
import os
import re
import time

from dotenv import load_dotenv
from gigachat import GigaChat


def create_client() -> GigaChat:
    load_dotenv()
    credentials = os.getenv("GIGACHAT_CREDENTIALS")
    if not credentials:
        raise RuntimeError("GIGACHAT_CREDENTIALS не задан в .env")
    return GigaChat(
        credentials=credentials,
        base_url="https://api.giga.chat/v1",
        model=os.getenv("GIGACHAT_MODEL", "GigaChat-2"),
        ca_bundle_file=os.getenv("GIGACHAT_CA_BUNDLE", "certs/gigachat_ca_bundle.crt"),
        timeout=90,
    )


def ask_lines(client, prompt: str, retries: int = 8) -> list[str]:
    for attempt in range(1, retries + 1):
        try:
            time.sleep(5)
            answer = client.chat(prompt).choices[0].message.content or ""
            lines = (re.sub(r"^\s*(\d+[.)]|[-*•])\s*", "", x) for x in answer.splitlines())
            return [x.replace("**", "").strip().strip('"') for x in lines if x.strip()]
        except Exception as exc:  # сеть, 429 и т.п.
            if attempt == retries:
                raise
            print(f"  повтор {attempt}/{retries}: {exc}")
            time.sleep(min(15 * attempt, 60))
