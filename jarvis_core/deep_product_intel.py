"""
jarvis_core/deep_product_intel.py
─────────────────────────────────────────────────────
Multi-Source Deep Product & Object Intelligence Engine for J.A.R.V.I.S.
Given a camera frame (or text query), identifies the item via Gemini Flash Vision
and gathers deep review/price/social cards in PARALLEL across:
  - Overview & AI Synthesis (specs, pros/cons, buying tip)
  - Web / Google Search & Reviews
  - Market Price Snapshot (THB + global)
  - YouTube Reviews (real search hits + direct links)
  - TikTok Mentions & Clips (public index + direct link)
  - Facebook Posts & Groups (public index + direct link)
  - Instagram Posts (public index + direct link)
  - X / Twitter Mentions (public index + direct link)
  - Pantip / Reddit Discussions
  - Product Images (validated thumbnail URL/preview)
  - Local Library Matches (research_wall)

Notes:
  - Uses public search indexes via `ddgs` (never bypasses logins or CAPTCHAs).
  - Runs all lookups concurrently with strict timeouts so one slow site never blocks.
"""

from __future__ import annotations

import base64
import concurrent.futures
import json
import logging
import os
import re
import time
import urllib.parse
from typing import Any, Callable, Dict, List, Optional

logger = logging.getLogger("JARVIS.DeepProductIntel")

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
LAST_INTEL_CACHE_PATH = os.path.join(ROOT_DIR, "data", ".last_intel_cards.json")

_PRICE_RE = re.compile(r"(?:฿|THB|บาท)\s*([\d,]{2,8})|([\d,]{2,8})\s*(?:฿|THB|บาท)", re.IGNORECASE)
_USD_RE = re.compile(r"\$\s*([\d,]{1,6}(?:\.\d{1,2})?)")


def capture_webcam_frame_base64(camera_index: int = 0, max_width: int = 960) -> Optional[str]:
    """Grab a single frame from the local webcam and return JPEG base64."""
    try:
        import cv2  # lazy import

        cap = cv2.VideoCapture(camera_index)
        if not cap.isOpened():
            return None
        try:
            # Warm up 3 frames so auto-exposure settles
            frame = None
            for _ in range(3):
                ok, frm = cap.read()
                if ok and frm is not None:
                    frame = frm
            if frame is None:
                return None
            h, w = frame.shape[:2]
            if w > max_width:
                nh = int(h * (max_width / float(w)))
                frame = cv2.resize(frame, (max_width, nh))
            ok_jpg, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
            if not ok_jpg:
                return None
            return base64.b64encode(buf.tobytes()).decode("ascii")
        finally:
            cap.release()
    except Exception as exc:
        logger.warning(f"[DeepIntel] Webcam capture failed: {exc}")
        return None


def identify_object_from_image(image_base64: str) -> Dict[str, Any]:
    """Identify the object/product shown in a camera frame using Gemini Vision."""
    api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured")

    raw_b64 = image_base64.split(",", 1)[1] if "," in image_base64 else image_base64
    img_bytes = base64.b64decode(raw_b64)
    if len(img_bytes) < 64:
        raise ValueError("Image frame is empty")

    prompt = (
        "Identify the main product or object in this photo accurately. "
        "Return strict JSON ONLY with keys: "
        '{"name": "<concise exact product/object name>", '
        '"brand": "<brand or unknown>", '
        '"category": "<category>", '
        '"search_query": "<best concise web search query for reviews and price>", '
        '"summary_th": "<2 concise Thai sentences describing what it is and notable visual traits>"}. '
        "Do not wrap in markdown fences."
    )
    from google import genai  # type: ignore
    from google.genai import types  # type: ignore

    client = genai.Client(api_key=api_key)
    model_name = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    resp = client.models.generate_content(
        model=model_name,
        contents=[
            types.Part.from_bytes(data=img_bytes, mime_type="image/jpeg"),
            prompt,
        ],
        config=types.GenerateContentConfig(temperature=0.1),
    )
    txt = (getattr(resp, "text", None) or "").strip()
    txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt, flags=re.IGNORECASE).strip()
    data = json.loads(txt) if txt else {}
    if not isinstance(data, dict):
        data = {}
    name = str(data.get("name") or data.get("search_query") or "Unknown Object").strip()
    return {
        "name": name,
        "brand": str(data.get("brand") or "").strip(),
        "category": str(data.get("category") or "").strip(),
        "search_query": str(data.get("search_query") or name).strip(),
        "summary_th": str(data.get("summary_th") or "").strip(),
    }


def _ddg_text_search(query: str, max_results: int = 5) -> List[Dict[str, str]]:
    """Query public web search via ddgs (with duckduckgo_search fallback)."""
    results: List[Dict[str, str]] = []
    DDGS = None
    try:
        from ddgs import DDGS as _DDGS  # type: ignore

        DDGS = _DDGS
    except ImportError:
        try:
            from duckduckgo_search import DDGS as _DDGS  # type: ignore

            DDGS = _DDGS
        except ImportError:
            return results

    try:
        with DDGS() as ddgs:
            for item in ddgs.text(query, max_results=max_results):
                if not isinstance(item, dict):
                    continue
                results.append({
                    "title": str(item.get("title") or "").strip(),
                    "href": str(item.get("href") or item.get("url") or "").strip(),
                    "body": str(item.get("body") or item.get("snippet") or "").strip(),
                })
    except Exception as exc:
        logger.debug(f"[DeepIntel] ddgs text search failed for '{query}': {exc}")
    return results


def _ddg_image_search(query: str, max_results: int = 4) -> List[Dict[str, str]]:
    results: List[Dict[str, str]] = []
    try:
        from ddgs import DDGS  # type: ignore
    except ImportError:
        try:
            from duckduckgo_search import DDGS  # type: ignore
        except ImportError:
            return results
    try:
        with DDGS() as ddgs:
            for item in ddgs.images(query, max_results=max_results):
                if not isinstance(item, dict):
                    continue
                img_url = str(item.get("thumbnail") or item.get("image") or "").strip()
                if img_url.startswith(("http://", "https://")):
                    results.append({
                        "title": str(item.get("title") or "").strip(),
                        "image": img_url,
                        "url": str(item.get("url") or img_url).strip(),
                    })
    except Exception as exc:
        logger.debug(f"[DeepIntel] ddgs image search failed for '{query}': {exc}")
    return results


_PLATFORM_DOMAINS: Dict[str, tuple] = {
    "youtube": ("youtube.com", "youtu.be"),
    "tiktok": ("tiktok.com",),
    "facebook": ("facebook.com", "fb.watch"),
    "instagram": ("instagram.com",),
    "x": ("x.com", "twitter.com"),
    "community": ("pantip.com", "reddit.com"),
}


def _filter_hits_by_domain(hits: List[Dict[str, str]], allowed_domains: tuple) -> List[Dict[str, str]]:
    if not allowed_domains:
        return hits
    out: List[Dict[str, str]] = []
    seen_urls = set()
    for h in hits:
        href = (h.get("href") or "").strip()
        if not href:
            continue
        try:
            host = (urllib.parse.urlparse(href).hostname or "").lower()
        except Exception:
            host = ""
        if host and any(host == d or host.endswith("." + d) for d in allowed_domains):
            norm = href.split("#", 1)[0].rstrip("/")
            if norm in seen_urls:
                continue
            seen_urls.add(norm)
            out.append(h)
    return out


def _dedupe_hits(hits: List[Dict[str, str]]) -> List[Dict[str, str]]:
    out: List[Dict[str, str]] = []
    seen = set()
    for h in hits:
        href = (h.get("href") or "").strip()
        norm = href.split("#", 1)[0].rstrip("/") if href else h.get("title", "")
        if norm in seen:
            continue
        seen.add(norm)
        out.append(h)
    return out


def _format_hits_body(hits: List[Dict[str, str]], empty_msg: str) -> str:
    if not hits:
        return empty_msg
    lines: List[str] = []
    for i, h in enumerate(hits[:4], 1):
        title = re.sub(r"\s+", " ", (h.get("title") or "Link")).strip()
        if len(title) > 78:
            title = title[:75] + "..."
        body = re.sub(r"\s+", " ", (h.get("body") or "")).strip()
        if len(body) > 98:
            body = body[:95] + "..."
        lines.append(f"{i}. {title}" + (f"\n   {body}" if body else ""))
    return "\n".join(lines)


def _extract_price_summary(hits: List[Dict[str, str]]) -> str:
    thb_vals: List[float] = []
    usd_vals: List[float] = []
    for h in hits:
        blob = f"{h.get('title', '')} {h.get('body', '')}"
        for m in _PRICE_RE.findall(blob):
            raw = (m[0] or m[1]).replace(",", "")
            try:
                v = float(raw)
                if 10 <= v <= 500000:
                    thb_vals.append(v)
            except ValueError:
                pass
        for raw in _USD_RE.findall(blob):
            try:
                v = float(raw.replace(",", ""))
                if 1 <= v <= 20000:
                    usd_vals.append(v)
            except ValueError:
                pass

    lines: List[str] = []
    if thb_vals:
        thb_vals.sort()
        lo, hi = thb_vals[0], thb_vals[-1]
        med = thb_vals[len(thb_vals) // 2]
        lines.append(f"• ราคากลางโดยประมาณ: ~฿{med:,.0f} (ช่วง ฿{lo:,.0f} – ฿{hi:,.0f} จาก {len(thb_vals)} ตัวอย่าง)")
    if usd_vals:
        usd_vals.sort()
        med_u = usd_vals[len(usd_vals) // 2]
        lines.append(f"• ราคาต่างประเทศ: ~${med_u:,.2f} (ช่วง ${usd_vals[0]:,.2f} – ${usd_vals[-1]:,.2f})")
    if not lines:
        return "ยังไม่พบตัวเลขราคาชัดเจนจากผลค้นหาสาธารณะ — แตะปุ่มด้านล่างเพื่อเปิดดูหน้าราคาล่าสุดครับ"
    return "\n".join(lines)


def _direct_platform_urls(query: str) -> Dict[str, str]:
    q = urllib.parse.quote_plus(query)
    return {
        "google": f"https://www.google.com/search?q={q}+review+รีวิว",
        "youtube": f"https://www.youtube.com/results?search_query={q}+review",
        "tiktok": f"https://www.tiktok.com/search?q={q}",
        "facebook": f"https://www.facebook.com/search/top?q={q}",
        "instagram": f"https://www.instagram.com/explore/search/keyword/?q={q}",
        "x": f"https://x.com/search?q={q}",
        "pantip": f"https://www.google.com/search?q=site:pantip.com+{q}",
        "reddit": f"https://www.reddit.com/search/?q={q}",
        "price": f"https://www.google.com/search?q={q}+ราคา+price+THB",
        "images": f"https://www.google.com/search?tbm=isch&q={q}",
    }


def _synthesize_overview_th(query: str, web_hits: List[Dict[str, str]], identified: Optional[Dict[str, Any]]) -> str:
    """Ask Gemini for a sharp Thai deep-dive synthesis grounded in real search snippets."""
    fallback_lines = []
    if identified and identified.get("summary_th"):
        fallback_lines.append(identified["summary_th"])
    elif web_hits:
        fallback_lines.append(f"พบข้อมูลสาธารณะเกี่ยวกับ '{query}' จากหลายแพลตฟอร์มแล้วครับเจ้านาย")
    else:
        fallback_lines.append(f"สรุปรวมข้อมูลและลิงก์รีวิวของ '{query}' ครบทุกช่องทางให้แล้วครับ")

    api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    if not api_key or not web_hits:
        return "\n".join(fallback_lines)

    snippets = "\n".join(f"- {h['title']}: {h['body'][:160]}" for h in web_hits[:6])
    prompt = (
        f"สรุปข้อมูลและรีวิวเชิงลึกแบบกระชับเป็นภาษาไทยสำหรับ: '{query}'\n"
        f"ข้อมูลจากเว็บ:\n{snippets}\n\n"
        "ให้ตอบเป็น 3 หัวข้อสั้นๆ (ห้ามแต่งข้อมูลที่ไม่มีในผลค้นหา):\n"
        "1) จุดเด่น\n2) ข้อสังเกต/ข้อควรระวัง\n3) คำแนะนำก่อนซื้อ"
    )
    try:
        from google import genai  # type: ignore

        client = genai.Client(api_key=api_key)
        resp = client.models.generate_content(
            model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
            contents=prompt,
        )
        txt = (getattr(resp, "text", None) or "").strip()
        if txt:
            prefix = (identified["summary_th"] + "\n\n") if (identified and identified.get("summary_th")) else ""
            return (prefix + txt)[:900]
    except Exception as exc:
        logger.debug(f"[DeepIntel] Gemini synthesis fallback: {exc}")
    return "\n".join(fallback_lines)


def _save_cache(state: Dict[str, Any], cache_path: str = LAST_INTEL_CACHE_PATH) -> None:
    try:
        os.makedirs(os.path.dirname(cache_path), exist_ok=True)
        with open(cache_path, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=2)
    except OSError:
        pass


def load_last_intel_cache(cache_path: str = LAST_INTEL_CACHE_PATH) -> Optional[Dict[str, Any]]:
    if not os.path.exists(cache_path):
        return None
    try:
        return json.load(open(cache_path, "r", encoding="utf-8"))
    except Exception:
        return None


def gather_deep_product_cards(
    query: str = "",
    image_base64: Optional[str] = None,
    base_dir: str = ROOT_DIR,
    search_fn: Optional[Callable[[str, int], List[Dict[str, str]]]] = None,
    image_search_fn: Optional[Callable[[str, int], List[Dict[str, str]]]] = None,
    identify_fn: Optional[Callable[[str], Dict[str, Any]]] = None,
    use_llm_synthesis: bool = True,
    cache_path: Optional[str] = LAST_INTEL_CACHE_PATH,
) -> Dict[str, Any]:
    """
    Gather rich, multi-platform cards for a product/object/topic across Web, YouTube,
    TikTok, Facebook, Instagram, X, Pantip/Reddit, Prices, Images, and Local Library.
    """
    t0 = time.perf_counter()
    identified: Optional[Dict[str, Any]] = None
    clean_q = (query or "").strip()

    # Step 1: Identify object from camera frame if provided
    if image_base64 and not clean_q:
        id_call = identify_fn or identify_object_from_image
        identified = id_call(image_base64)
        clean_q = str(identified.get("search_query") or identified.get("name") or "").strip()
    elif image_base64 and identify_fn is not None:
        try:
            identified = identify_fn(image_base64)
        except Exception:
            identified = None

    if not clean_q:
        raise ValueError("กรุณาระบุชื่อสินค้า/หัวข้อ หรือส่งภาพจากกล้องครับท่าน")

    text_search = search_fn or _ddg_text_search
    img_search = image_search_fn or _ddg_image_search
    urls = _direct_platform_urls(clean_q)

    # Step 2: Parallel search across platforms (strict timeout so slow sites never hang)
    # Note: Keep OR clauses parenthesized or single-intent so DDG never returns unrelated hits.
    queries = {
        "google": f"{clean_q} review รีวิว",
        "price": f"{clean_q} ราคา THB price",
        "youtube": f"site:youtube.com {clean_q}",
        "tiktok": f"site:tiktok.com {clean_q}",
        "facebook": f"site:facebook.com {clean_q}",
        "instagram": f"site:instagram.com {clean_q}",
        "x": f"site:x.com {clean_q}",
        "community": f"site:pantip.com {clean_q}",
        "reddit": f"site:reddit.com {clean_q}",
    }

    hits_map: Dict[str, List[Dict[str, str]]] = {}
    img_hits: List[Dict[str, str]] = []

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        future_map = {
            key: pool.submit(text_search, q_str, 5) for key, q_str in queries.items()
        }
        img_future = pool.submit(img_search, clean_q, 4)

        for key, fut in future_map.items():
            try:
                raw_hits = fut.result(timeout=12.0)
                if key in _PLATFORM_DOMAINS:
                    hits_map[key] = _filter_hits_by_domain(raw_hits, _PLATFORM_DOMAINS[key])
                elif key == "reddit":
                    hits_map[key] = _filter_hits_by_domain(raw_hits, ("reddit.com",))
                else:
                    hits_map[key] = _dedupe_hits(raw_hits)
            except Exception as exc:
                logger.debug(f"[DeepIntel] {key} timed out/failed: {exc}")
                hits_map[key] = []
        # Merge Pantip + Reddit cleanly into `community`
        hits_map["community"] = _dedupe_hits(hits_map.get("community", [])[:2] + hits_map.get("reddit", [])[:2])
        try:
            img_hits = img_future.result(timeout=10.0)
        except Exception:
            img_hits = []

    # Step 3: Build cohesive floating cards (1 card per platform/source!)
    overview_body = (
        _synthesize_overview_th(clean_q, hits_map.get("google", []), identified)
        if use_llm_synthesis
        else (identified.get("summary_th") if identified and identified.get("summary_th") else f"สรุปข้อมูลและรีวิวรวมของ '{clean_q}'")
    )

    def _links_from_hits(hits: List[Dict[str, str]], fallback_label: str, fallback_url: str) -> List[Dict[str, str]]:
        links: List[Dict[str, str]] = []
        for h in hits[:2]:
            href = h.get("href") or ""
            if href.startswith(("http://", "https://")):
                lbl = (h.get("title") or fallback_label)[:28]
                links.append({"label": lbl, "url": href})
        if not links:
            links.append({"label": fallback_label, "url": fallback_url})
        # Optional clickable link helper with fallback
        return links

    def _build_community_links() -> List[Dict[str, str]]:
        links: List[Dict[str, str]] = []
        for h in hits_map.get("community", [])[:2]:
            href = h.get("href") or ""
            if href.startswith(("http://", "https://")):
                tag = "Pantip ↗" if "pantip.com" in href.lower() else "Reddit ↗"
                links.append({"label": tag, "url": href})
        if not links:
            links = [
                {"label": "Pantip ↗", "url": urls["pantip"]},
                {"label": "Reddit ↗", "url": urls["reddit"]},
            ]
        return links

    cards: List[Dict[str, Any]] = [
        {
            "id": "intel_overview",
            "kind": "overview",
            "title": f"Overview: {identified['name'] if identified else clean_q}",
            "subtitle": f"Deep Intel Summary • {(identified or {}).get('category') or 'Multi-Source'}",
            "body": overview_body,
            "tags": ["overview", "review"],
            "links": [{"label": "Google Search ↗", "url": urls["google"]}],
            "source": "gemini+web",
        },
        {
            "id": "intel_price",
            "kind": "price",
            "title": f"Market Price: {clean_q}",
            "subtitle": "ราคาตลาด & แหล่งเปรียบเทียบ",
            "body": _extract_price_summary(hits_map.get("price", []) + hits_map.get("google", []))
            + "\n\n"
            + _format_hits_body(hits_map.get("price", [])[:2], ""),
            "tags": ["price", "market"],
            "links": _links_from_hits(hits_map.get("price", []), "เช็กราคาล่าสุด ↗", urls["price"]),
            "source": "web_prices",
        },
        {
            "id": "intel_google",
            "kind": "google",
            "title": "Google / Web Reviews",
            "subtitle": f"{len(hits_map.get('google', []))} web results",
            "body": _format_hits_body(
                hits_map.get("google", []),
                "กดปุ่มด้านล่างเพื่อเปิดดูผลค้นหา Google เชิงลึกทั้งหมดครับ",
            ),
            "tags": ["google", "web"],
            "links": _links_from_hits(hits_map.get("google", []), "เปิด Google ↗", urls["google"]),
            "source": "google_web",
        },
        {
            "id": "intel_youtube",
            "kind": "youtube",
            "title": "YouTube Reviews",
            "subtitle": f"{len(hits_map.get('youtube', []))} video reviews",
            "body": _format_hits_body(
                hits_map.get("youtube", []),
                "เปิดค้นหาวิดีโอรีวิวบน YouTube ได้ทันทีผ่านปุ่มด้านล่างครับ",
            ),
            "tags": ["youtube", "video"],
            "links": _links_from_hits(hits_map.get("youtube", []), "เปิด YouTube ↗", urls["youtube"]),
            "source": "youtube",
        },
        {
            "id": "intel_tiktok",
            "kind": "tiktok",
            "title": "TikTok Clips & Reviews",
            "subtitle": f"{len(hits_map.get('tiktok', []))} public index hits",
            "body": _format_hits_body(
                hits_map.get("tiktok", []),
                "TikTok จำกัดการดึงหน้าเต็มโดยไม่ล็อกอิน — กดปุ่มเปิดค้นหาคลิปจริงบน TikTok ได้ทันทีครับ",
            ),
            "tags": ["tiktok", "short-video"],
            "links": _links_from_hits(hits_map.get("tiktok", []), "เปิด TikTok ↗", urls["tiktok"]),
            "source": "tiktok",
        },
        {
            "id": "intel_facebook",
            "kind": "facebook",
            "title": "Facebook Posts & Groups",
            "subtitle": f"{len(hits_map.get('facebook', []))} public index hits",
            "body": _format_hits_body(
                hits_map.get("facebook", []),
                "Facebook ต้องเปิดดูในเบราว์เซอร์เพื่อไม่ติดหน้าล็อกอิน — กดปุ่มด้านล่างเปิดโพสต์รีวิวได้ทันทีครับ",
            ),
            "tags": ["facebook", "community"],
            "links": _links_from_hits(hits_map.get("facebook", []), "เปิด Facebook ↗", urls["facebook"]),
            "source": "facebook",
        },
        {
            "id": "intel_instagram",
            "kind": "instagram",
            "title": "Instagram Posts & Reels",
            "subtitle": f"{len(hits_map.get('instagram', []))} public index hits",
            "body": _format_hits_body(
                hits_map.get("instagram", []),
                "กดปุ่มเปิดดูโพสต์และ Reels บน Instagram ได้โดยตรงครับ",
            ),
            "tags": ["instagram", "visual"],
            "links": _links_from_hits(hits_map.get("instagram", []), "เปิด Instagram ↗", urls["instagram"]),
            "source": "instagram",
        },
        {
            "id": "intel_x",
            "kind": "x",
            "title": "X (Twitter) Opinions",
            "subtitle": f"{len(hits_map.get('x', []))} public posts",
            "body": _format_hits_body(
                hits_map.get("x", []),
                "กดปุ่มเปิดดูกระแสและโพสต์จริงบน X ได้ทันทีครับ",
            ),
            "tags": ["x", "twitter"],
            "links": _links_from_hits(hits_map.get("x", []), "เปิด X ↗", urls["x"]),
            "source": "x",
        },
        {
            "id": "intel_community",
            "kind": "reddit",
            "title": "Pantip & Reddit Discussions",
            "subtitle": f"{len(hits_map.get('community', []))} user threads",
            "body": _format_hits_body(
                hits_map.get("community", []),
                "เปิดอ่านกระทู้ผู้ใช้จริงบน Pantip หรือ Reddit ได้ทันทีครับ",
            ),
            "tags": ["pantip", "reddit"],
            "links": _build_community_links(),
            "source": "pantip+reddit",
        },
        {
            "id": "intel_images",
            "kind": "images",
            "title": "Photos & Visual Gallery",
            "subtitle": f"{len(img_hits)} image references",
            "body": (
                "\n".join(f"• {im['title'][:70]}" for im in img_hits[:4])
                if img_hits
                else "กดปุ่มด้านล่างเพื่อเปิดดูรูปภาพสินค้าทุกมุมมองครับ"
            ),
            "tags": ["images", "gallery"],
            "image_url": img_hits[0]["image"] if img_hits else "",
            "image_base64": image_base64 or "",
            "links": [{"label": "Google Images ↗", "url": urls["images"]}],
            "source": "images",
        },
    ]

    # Step 4: Append local library card if we have matching notes
    try:
        from jarvis_core.research_wall import _search_docs, _search_sqlite

        terms = [t.lower() for t in clean_q.split() if len(t) >= 2]
        local_cards = _search_docs(base_dir, terms, max_cards=1) + _search_sqlite(base_dir, terms)[:1]
        if local_cards:
            lc = dict(local_cards[0])
            lc["id"] = "intel_local"
            cards.append(lc)
    except Exception:
        pass

    elapsed_sec = round(time.perf_counter() - t0, 2)
    # Strip large camera base64 before writing JSON cache to disk
    cached_cards = []
    for c in cards:
        cc = dict(c)
        if cc.get("image_base64"):
            cc.pop("image_base64", None)
        cached_cards.append(cc)

    payload = {
        "status": "ok",
        "query": clean_q,
        "identified": identified,
        "count": len(cards),
        "elapsed_sec": elapsed_sec,
        "cards": cards,
    }
    if cache_path:
        _save_cache(
            {
                "status": "ok",
                "query": clean_q,
                "identified": identified,
                "count": len(cached_cards),
                "elapsed_sec": elapsed_sec,
                "cards": cached_cards,
            },
            cache_path=cache_path,
        )
    return payload
