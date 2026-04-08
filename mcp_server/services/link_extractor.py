from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

ALLOWED_EXTENSIONS = (".pdf", ".csv")


def extract_pdf_csv_links(page_url: str, timeout_sec: int = 12) -> list[dict[str, object]]:
    response = requests.get(page_url, timeout=timeout_sec)
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")
    candidates: list[dict[str, object]] = []
    seen: set[str] = set()

    for anchor in soup.select("a[href]"):
        href_raw = (anchor.get("href") or "").strip()
        if not href_raw:
            continue

        href = urljoin(page_url, href_raw)
        lower_href = href.lower()
        if not lower_href.endswith(ALLOWED_EXTENSIONS):
            continue
        if href in seen:
            continue

        seen.add(href)
        file_type = "pdf" if lower_href.endswith(".pdf") else "csv"
        text = " ".join(anchor.get_text(separator=" ", strip=True).split())
        candidates.append(
            {
                "href": href,
                "text": text or href.split("/")[-1],
                "file_type": file_type,
                "accessible": True,
            }
        )

    return candidates
