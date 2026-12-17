import os
from pathlib import Path
from dotenv import load_dotenv
from gigachat import GigaChat

load_dotenv()

credentials = os.getenv("GIGACHAT_CREDENTIALS")

if not credentials:
    raise ValueError("Ключ GigaChat не найден в .env")

ca_file = Path(__file__).parent / "certs" / "russian_root_ca.crt"

if not ca_file.exists():
    raise FileNotFoundError(f"Не найден сертификат: {ca_file}")

with GigaChat(
    credentials=credentials,
    base_url="https://api.giga.chat/v1",
    ca_bundle_file=str(ca_file),
    verify_ssl_certs=True,
    model="GigaChat-2"
) as giga:
    response = giga.chat(
        "Напиши короткое описание вымышленного персонажа."
    )
    print(response.choices[0].message.content)