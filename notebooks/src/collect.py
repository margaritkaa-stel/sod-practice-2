"""Скачивает исходный CSV Palmer Penguins и сохраняет сырой снимок."""


import csv
import hashlib
import io
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

SOURCE_URL = (
    "https://raw.githubusercontent.com/allisonhorst/palmerpenguins/"
    "main/inst/extdata/penguins.csv"
)
TIMEOUT = (5, 20)
RETRY_DELAY = 5
MAX_ROWS = 1000
RAW_DIR = Path(__file__).resolve().parents[1] / "data" / "raw"
EXPECTED_COLUMNS = [
    "species", "island", "bill_length_mm", "bill_depth_mm",
    "flipper_length_mm", "body_mass_g", "sex", "year",
]


def fetch_csv() -> bytes:
    """Возвращает байты CSV. Для временного сбоя допустима одна повторная попытка."""
    for attempt in range(2):
        try:
            response = requests.get(SOURCE_URL, timeout=TIMEOUT)
            response.raise_for_status()
            return response.content
        except requests.exceptions.SSLError:
            # При проблеме сертификата сохраняем проверку TLS и завершаем сбор.
            raise
        except (requests.Timeout, requests.ConnectionError, requests.HTTPError) as error:
            if isinstance(error, requests.HTTPError):
                if error.response.status_code not in {500, 502, 503, 504}:
                    raise
            if attempt == 1:
                raise
            print(f"Временный сбой. Повтор через {RETRY_DELAY} с.", file=sys.stderr)
            time.sleep(RETRY_DELAY)


def count_records(content: bytes) -> int:
    """Проверяет структуру копии в памяти, не преобразуя исходные байты."""
    reader = csv.reader(io.StringIO(content.decode("utf-8-sig"), newline=""), strict=True)
    if next(reader, None) != EXPECTED_COLUMNS:
        raise ValueError("Источник вернул неожиданный заголовок CSV.")

    count = 0
    for row in reader:
        if len(row) != len(EXPECTED_COLUMNS):
            raise ValueError(f"В строке {reader.line_num} неверное число полей.")
        count += 1
        if count > MAX_ROWS:
            raise ValueError(f"Число записей превышает установленный предел {MAX_ROWS}.")
    if count == 0:
        raise ValueError("CSV не содержит записей.")
    return count


def save_snapshot(content: bytes, timestamp: datetime) -> Path:
    """Сохраняет полученный ответ под новым именем без перезаписи снимков."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    stem = timestamp.strftime("penguins_%Y%m%dT%H%M%S_%fZ")
    path = RAW_DIR / f"{stem}.csv"
    with path.open("xb") as file:
        file.write(content)
    return path


def main() -> int:
    try:
        content = fetch_csv()
        records = count_records(content)
        timestamp = datetime.now(timezone.utc)
        path = save_snapshot(content, timestamp)
    except requests.RequestException as error:
        print(f"Не удалось скачать CSV: {error}", file=sys.stderr)
        return 1
    except (ValueError, csv.Error, OSError) as error:
        print(f"Не удалось создать снимок: {error}", file=sys.stderr)
        return 1

    print(f"Дата и время (UTC): {timestamp.isoformat(timespec='microseconds')}")
    print(f"Файл: data/raw/{path.name}")
    print(f"Записей: {records}")
    print(f"SHA-256: {hashlib.sha256(content).hexdigest()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
