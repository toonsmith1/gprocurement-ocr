"""Crawler and downloader for www.gprocurement.go.th regulation listings."""

from __future__ import annotations

import logging
import os
import random
import re
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Sequence, Set, Tuple
from urllib.parse import unquote_plus, urldefrag, urljoin

import requests
from bs4 import BeautifulSoup, Tag

from .cancelled import detect_cancelled
from .exclude import detect_excluded

logger = logging.getLogger(__name__)

# Matches /wps/wcm/connect/<UUID>/<filename>
WCM_LINK_RE = re.compile(
    r"/wps/wcm/connect/([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})/([^?#]+)"
)

SET_DATE_RE = re.compile(r"setFullDateByLocale\(\s*['\"]([^'\"]+)['\"]\s*\)")

NEXT_PAGE_TEXTS = {">", "›", "หน้าถัดไป", "ถัดไป", "next", "next page"}

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "th-TH,th;q=0.9,en;q=0.8",
}


@dataclass
class DocumentItem:
    uuid: str
    category: str
    title: str
    doc_no: str
    doc_date: str
    topic: str
    filename: str
    pdf_url: str
    page_num: int
    source_page_url: str
    cancelled_reason: Optional[str] = None
    excluded_reason: Optional[str] = None

    @property
    def is_cancelled(self) -> bool:
        return self.cancelled_reason is not None

    @property
    def is_excluded(self) -> bool:
        return self.excluded_reason is not None


@dataclass
class CrawlResult:
    category: str
    start_url: str
    pages_crawled: int
    items: List[DocumentItem]
    non_pdf_skipped: int = 0


def _clean_text(text: str) -> str:
    norm = unicodedata.normalize("NFC", text or "")
    return re.sub(r"\s+", " ", norm).strip()


def _extract_date_from_cell(cell: Tag) -> str:
    raw_html = str(cell)
    m = SET_DATE_RE.search(raw_html)
    if m:
        return m.group(1).replace("/", "-").strip()
    return _clean_text(cell.get_text(" ", strip=True))


def _is_size_only_text(text: str) -> bool:
    lowered = text.lower()
    return ("ขนาด" in lowered or "size" in lowered) and any(
        unit in lowered for unit in ("kb", "mb", "gb", "bytes", " b")
    )


def _extract_title_from_row(row: Tag, download_td: Optional[Tag], fallback_filename: str) -> Tuple[str, Optional[Tag], str, str, str]:
    """Extract (title, title_tag, doc_no, doc_date, topic) from a gprocurement table row."""
    tds = row.find_all("td", recursive=False)
    if not tds:
        tds = row.find_all("td")

    doc_no = ""
    doc_date = ""
    topic = ""
    title = ""
    title_td: Optional[Tag] = None

    # Standard 5-column layout on gprocurement.go.th:
    # [0] เลขที่หนังสือ, [1] ลงวันที่ (setFullDateByLocale), [2] รายการ (title), [3] หัวข้อเรื่อง, [4] ดาวน์โหลด
    if len(tds) >= 5:
        doc_no = _clean_text(tds[0].get_text(" ", strip=True))
        doc_date = _extract_date_from_cell(tds[1])
        title_td = tds[2]
        title = _clean_text(title_td.get_text(" ", strip=True))
        topic = _clean_text(tds[3].get_text(" ", strip=True))
    else:
        # Generic table fallback: pick the longest non-download, non-date cell as title
        best_td: Optional[Tag] = None
        best_text = ""
        for td in tds:
            if td is download_td:
                continue
            cell_html = str(td)
            if SET_DATE_RE.search(cell_html) and not doc_date:
                doc_date = _extract_date_from_cell(td)
                continue
            txt = _clean_text(td.get_text(" ", strip=True))
            if txt and not _is_size_only_text(txt) and len(txt) > len(best_text):
                best_text = txt
                best_td = td
        title_td = best_td
        title = best_text

    if not title:
        stem = Path(fallback_filename).stem
        title = _clean_text(stem.replace("_", " "))

    return title, title_td, doc_no, doc_date, topic


def _resolve_portal_url(current_url: str, href: str) -> str:
    """Resolve WebSphere Portal pagination href without recursively nesting p0/.../p0/..."""
    base = urldefrag(current_url)[0]
    cleaned_href = href.strip()
    if cleaned_href.startswith(("p0/", "./p0/")):
        base = re.sub(r"/p0/.*$", "/", base)
    return urldefrag(urljoin(base, cleaned_href))[0]


def _extract_doc_year_ce(doc_date: str) -> Optional[int]:
    """Parse leading 4-digit year from doc_date and normalize BE (>= 2400) to CE."""
    s = (doc_date or "").strip()
    if len(s) >= 4 and s[:4].isdigit():
        y = int(s[:4])
        if y >= 2400:
            return y - 543
        if 1900 <= y < 2400:
            return y
    return None


def parse_page_items(
    html: str,
    page_url: str,
    category: str,
    page_num: int,
    *,
    exclude_routine_notices: bool = True,
    custom_exclude_keywords: Sequence[str] = (),
    min_year_ce: Optional[int] = None,
) -> Tuple[List[DocumentItem], int]:
    """Parse all PDF document items from a single listing page HTML."""
    soup = BeautifulSoup(html, "html.parser")
    items: List[DocumentItem] = []
    seen_in_page: Set[str] = set()
    non_pdf_skipped = 0

    for anchor in soup.find_all("a", href=True):
        href = str(anchor["href"]).strip()
        m = WCM_LINK_RE.search(href)
        if not m:
            continue

        uuid = m.group(1).lower()
        raw_filename = m.group(2)
        filename = _clean_text(unquote_plus(raw_filename))

        if not filename.lower().endswith(".pdf"):
            non_pdf_skipped += 1
            logger.debug("Skipping non-PDF WCM link (%s): %s", uuid, filename)
            continue

        if uuid in seen_in_page:
            continue
        seen_in_page.add(uuid)

        pdf_url = urljoin(page_url, href)

        row = anchor.find_parent("tr")
        if row is not None:
            download_td = anchor.find_parent("td")
            title, title_td, doc_no, doc_date, topic = _extract_title_from_row(
                row, download_td, filename
            )
            inspect_node = title_td if title_td is not None else row
        else:
            container = anchor.find_parent(["li", "div", "p"]) or anchor
            link_text = _clean_text(anchor.get_text(" ", strip=True))
            if link_text and not _is_size_only_text(link_text):
                title = link_text
            else:
                title = _clean_text(Path(filename).stem.replace("_", " "))
            doc_no = ""
            doc_date = ""
            topic = ""
            inspect_node = container

        cancelled_reason = detect_cancelled(
            title=title,
            html_element=inspect_node,
            filename=filename,
            doc_no=doc_no,
            topic=topic,
        )
        excluded_reason: Optional[str] = None
        if cancelled_reason is None and (exclude_routine_notices or custom_exclude_keywords):
            excluded_reason = detect_excluded(
                title=title,
                enable_builtin=exclude_routine_notices,
                custom_keywords=custom_exclude_keywords,
                category=category,
                topic=topic,
            )
        if cancelled_reason is None and excluded_reason is None and min_year_ce is not None:
            doc_year_ce = _extract_doc_year_ce(doc_date)
            if doc_year_ce is not None and doc_year_ce < min_year_ce:
                excluded_reason = f"Older than min_year ({min_year_ce + 543}/{min_year_ce}): {doc_date}"

        items.append(
            DocumentItem(
                uuid=uuid,
                category=category,
                title=title,
                doc_no=doc_no,
                doc_date=doc_date,
                topic=topic,
                filename=filename,
                pdf_url=pdf_url,
                page_num=page_num,
                source_page_url=page_url,
                cancelled_reason=cancelled_reason,
                excluded_reason=excluded_reason,
            )
        )

    return items, non_pdf_skipped


def find_next_page_url(html: str, current_url: str) -> Optional[str]:
    """Find the next-page pagination link and resolve it safely for WebSphere Portal."""
    soup = BeautifulSoup(html, "html.parser")

    # Prefer searching inside pagination containers first
    containers = soup.select(".pager-outer, ul.pagination, .pagination")
    search_scopes: List[Tag] = list(containers) if containers else [soup]

    for scope in search_scopes:
        # 1. Explicit WebSphere Portal nextPage id
        for a in scope.find_all("a", href=True):
            a_id = str(a.get("id") or "")
            if a_id.endswith("_nextPage") or a_id.lower() == "nextpage":
                href = str(a["href"]).strip()
                if href and href != "#":
                    return _resolve_portal_url(current_url, href)

        # 2. Explicit title attribute (e.g. title="Link to next page")
        for a in scope.find_all("a", href=True):
            title_attr = str(a.get("title") or "").strip().lower()
            if "next page" in title_attr or "หน้าถัดไป" in title_attr:
                href = str(a["href"]).strip()
                if href and href != "#":
                    return _resolve_portal_url(current_url, href)

        # 3. Anchor text matching ">" / "หน้าถัดไป" / "Next" (excluding lastPage / ">>")
        for a in scope.find_all("a", href=True):
            a_id = str(a.get("id") or "").lower()
            if "lastpage" in a_id:
                continue
            text = _clean_text(a.get_text(" ", strip=True)).lower()
            if text in NEXT_PAGE_TEXTS:
                href = str(a["href"]).strip()
                if href and href != "#":
                    return _resolve_portal_url(current_url, href)

    return None


class GProcurementCrawler:
    """Polite HTTP crawler and PDF downloader for www.gprocurement.go.th."""

    def __init__(
        self,
        *,
        delay_min: float = 2.0,
        delay_max: float = 5.0,
        timeout: int = 30,
        max_retries: int = 3,
        exclude_routine_notices: bool = True,
        custom_exclude_keywords: Sequence[str] = (),
    ) -> None:
        self.delay_min = delay_min
        self.delay_max = delay_max
        self.timeout = timeout
        self.max_retries = max_retries
        self.exclude_routine_notices = exclude_routine_notices
        self.custom_exclude_keywords = tuple(custom_exclude_keywords)
        self.session = requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)
        self._has_made_request = False

    def _polite_sleep(self) -> None:
        if not self._has_made_request:
            self._has_made_request = True
            return
        if self.delay_max <= 0:
            return
        wait = random.uniform(self.delay_min, self.delay_max)
        logger.debug("Polite delay: sleeping %.2fs", wait)
        time.sleep(wait)

    def _request_with_retry(self, url: str, *, stream: bool = False) -> requests.Response:
        last_exc: Optional[Exception] = None
        for attempt in range(1, self.max_retries + 1):
            self._polite_sleep()
            try:
                resp = self.session.get(url, timeout=self.timeout, stream=stream)
                if resp.status_code in {429, 500, 502, 503, 504}:
                    resp.close()
                    wait = min(30.0, (2 ** attempt) + random.uniform(0.5, 1.5))
                    logger.warning(
                        "HTTP %d for %s (attempt %d/%d); retrying in %.1fs",
                        resp.status_code,
                        url,
                        attempt,
                        self.max_retries,
                        wait,
                    )
                    time.sleep(wait)
                    continue
                resp.raise_for_status()
                return resp
            except requests.RequestException as exc:
                last_exc = exc
                if attempt < self.max_retries:
                    wait = min(30.0, (2 ** attempt) + random.uniform(0.5, 1.5))
                    logger.warning(
                        "Request error for %s (attempt %d/%d): %s; retrying in %.1fs",
                        url,
                        attempt,
                        self.max_retries,
                        exc,
                        wait,
                    )
                    time.sleep(wait)
                else:
                    raise
        raise RuntimeError(f"Failed to fetch {url}: {last_exc}")

    def crawl_category(
        self,
        category: str,
        start_url: str,
        max_pages: int = 200,
        min_year_ce: Optional[int] = None,
    ) -> CrawlResult:
        """Crawl a category start URL and follow all pagination pages."""
        all_items: List[DocumentItem] = []
        seen_uuids: Set[str] = set()
        visited_urls: Set[str] = set()
        seen_page_signatures: Set[frozenset[str]] = set()
        non_pdf_total = 0
        consecutive_older_pages = 0

        current_url: Optional[str] = urldefrag(start_url)[0]
        page_num = 0

        while current_url and page_num < max_pages:
            if current_url in visited_urls:
                logger.warning("Detected repeated pagination URL; stopping at page %d", page_num)
                break

            page_num += 1
            logger.info("[%s] Fetching page %d ...", category, page_num)
            resp = self._request_with_retry(current_url)
            resp.encoding = resp.apparent_encoding or "utf-8"
            final_url = urldefrag(resp.url)[0]
            visited_urls.add(current_url)
            visited_urls.add(final_url)

            page_items, non_pdf = parse_page_items(
                html=resp.text,
                page_url=final_url,
                category=category,
                page_num=page_num,
                exclude_routine_notices=self.exclude_routine_notices,
                custom_exclude_keywords=self.custom_exclude_keywords,
                min_year_ce=min_year_ce,
            )
            non_pdf_total += non_pdf

            page_sig = frozenset(it.uuid for it in page_items)
            if page_sig and page_sig in seen_page_signatures:
                logger.warning(
                    "[%s] Page %d returned identical document set as an earlier page; stopping pagination.",
                    category,
                    page_num,
                )
                break
            if page_sig:
                seen_page_signatures.add(page_sig)

            new_on_page = 0
            for item in page_items:
                if item.uuid not in seen_uuids:
                    seen_uuids.add(item.uuid)
                    all_items.append(item)
                    new_on_page += 1

            cancelled_on_page = sum(1 for it in page_items if it.is_cancelled)
            excluded_on_page = sum(1 for it in page_items if it.is_excluded)
            logger.info(
                "[%s] Page %d: found %d PDF(s) (%d new unique, %d cancelled, %d excluded)",
                category,
                page_num,
                len(page_items),
                new_on_page,
                cancelled_on_page,
                excluded_on_page,
            )

            if min_year_ce is not None:
                years_on_page = [
                    y for y in (_extract_doc_year_ce(it.doc_date) for it in page_items) if y is not None
                ]
                if years_on_page and all(y < min_year_ce for y in years_on_page):
                    consecutive_older_pages += 1
                    if consecutive_older_pages >= 2:
                        logger.info(
                            "[%s] Stopping early at page %d: 2 consecutive pages strictly older than %d (%d).",
                            category,
                            page_num,
                            min_year_ce + 543,
                            min_year_ce,
                        )
                        break
                else:
                    consecutive_older_pages = 0

            next_url = find_next_page_url(resp.text, final_url)
            if not next_url or next_url in visited_urls:
                break
            current_url = next_url

        return CrawlResult(
            category=category,
            start_url=start_url,
            pages_crawled=page_num,
            items=all_items,
            non_pdf_skipped=non_pdf_total,
        )

    def download_pdf(self, item: DocumentItem, dest_path: Path) -> Path:
        """Download a PDF file atomically and verify it starts with a valid %PDF header."""
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = dest_path.with_suffix(dest_path.suffix + ".part")

        resp = self._request_with_retry(item.pdf_url, stream=True)
        try:
            first_chunk = b""
            total_bytes = 0
            with tmp_path.open("wb") as fh:
                for chunk in resp.iter_content(chunk_size=65536):
                    if not chunk:
                        continue
                    if not first_chunk:
                        first_chunk = chunk[:16]
                    fh.write(chunk)
                    total_bytes += len(chunk)
        finally:
            resp.close()

        if total_bytes == 0 or not first_chunk.lstrip().startswith(b"%PDF"):
            tmp_path.unlink(missing_ok=True)
            raise ValueError(
                f"Downloaded file for {item.uuid} is not a valid PDF "
                f"(size={total_bytes} bytes, header={first_chunk!r})"
            )

        os.replace(tmp_path, dest_path)
        logger.info("Downloaded PDF (%d KB): %s", max(1, total_bytes // 1024), dest_path.name)
        return dest_path
