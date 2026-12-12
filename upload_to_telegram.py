
import os
import re
import time
import tempfile
import requests
from urllib.parse import urljoin

PAGE_URL = (
    "https://free.mouzamap.tech/4:/Pirojpur/"
    "%E0%A6%AD%E0%A6%BE%E0%A6%A8%E0%A7%8D%E0%A6%A1%E0%A6%BE%E0%A6%B0%E0%A6%BF%E0%A6%AF%E0%A6%BC%E0%A6%BE-/"
    "1_CS-%E0%A6%B8%E0%A6%BF%E0%A6%8F%E0%A6%B8/"
)

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHANNEL_ID = os.environ["CHANNEL_ID"]

API_URL = f"https://api.telegram.org/bot{BOT_TOKEN}"
MAX_SIZE = 50 * 1024 * 1024  # Telegram Bot API limit

session = requests.Session()
session.headers.update({"User-Agent": "Mozilla/5.0"})

# Initialize website session
response = session.get(PAGE_URL, timeout=30)
response.raise_for_status()

page_token = ""
page_index = 0
total = 0
success = 0
failed = 0
skipped = 0

while True:
    payload = {
        "id": "",
        "type": "folder",
        "password": "",
        "page_token": page_token,
        "page_index": page_index,
    }

    response = session.post(
        PAGE_URL,
        json=payload,
        timeout=60,
    )
    response.raise_for_status()
    result = response.json()

    if result.get("error"):
        raise RuntimeError(result["error"])

    files = result.get("data", {}).get("files", [])

    if not files:
        break

    for item in files:
        link = item.get("link")
        if not link:
            continue

        total += 1
        name = re.sub(
            r'[/\\:*?"<>|]',
            "_",
            item.get("name") or f"file_{total}",
        ).strip(" .")

        if not name:
            name = f"file_{total}"

        download_url = urljoin(PAGE_URL, link)

        print(f"\nDownloading: {name}")

        try:
            with session.get(
                download_url,
                stream=True,
                timeout=(30, 180),
            ) as download:
                download.raise_for_status()

                content_length = int(
                    download.headers.get("Content-Length", 0)
                )

                if content_length > MAX_SIZE:
                    print("Skipped: exceeds Telegram's 50 MB limit")
                    skipped += 1
                    continue

                with tempfile.NamedTemporaryFile(
                    suffix="_" + name,
                ) as temp:
                    size = 0

                    for chunk in download.iter_content(1024 * 1024):
                        if not chunk:
                            continue

                        size += len(chunk)

                        if size > MAX_SIZE:
                            raise ValueError(
                                "File exceeds Telegram's 50 MB limit"
                            )

                        temp.write(chunk)

                    temp.flush()

                    if size == 0:
                        raise ValueError("Empty download")

                    print(f"Uploading: {name} ({size / 1024 / 1024:.2f} MB)")

                    with open(temp.name, "rb") as document:
                        telegram_response = requests.post(
                            f"{API_URL}/sendDocument",
                            data={"chat_id": CHANNEL_ID},
                            files={
                                "document": (name, document)
                            },
                            timeout=(30, 300),
                        )

                    telegram_response.raise_for_status()
                    telegram_result = telegram_response.json()

                    if not telegram_result.get("ok"):
                        raise RuntimeError(telegram_result)

                    success += 1
                    print(f"Uploaded successfully: {name}")

        except Exception as error:
            failed += 1
            print(f"FAILED: {name}: {error}")

        time.sleep(1)

    print(f"\nPage {page_index + 1} completed.")

    page_token = result.get("nextPageToken")
    if not page_token:
        break

    page_index += 1
    time.sleep(0.5)

print("\n========== COMPLETE ==========")
print("Files found:", total)
print("Uploaded:", success)
print("Failed:", failed)
print("Skipped:", skipped)
