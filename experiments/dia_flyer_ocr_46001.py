"""OCR del folleto DIA publicado para Valencia; salida diagnóstica, no precios integrados."""
from __future__ import annotations

import json
import re
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from PIL import Image

POSTAL_CODE = "46001"
STORE_ID = "1671"
STORE_ADDRESS = "Av. de l'Oest, 19, Valencia 46001"
STORE_PAGE = "https://www.dia.es/tiendas/buscador-folletos/valencia/valencia/46001/1671"
FLYER_PAGE = "https://www.kaufino.com/es/dia/dia-folleto-valido-a-partir-del-miercoles-16-12"
OUT = Path("dia-flyer-ocr-46001.json")
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; SuperBaratoResearch/1.0)"}
PRICE_RE = re.compile(r"(?<!\\d)(\\d{1,2}[,.]\\d{2})\\s*€")
QUERIES = (
    "leche entera", "huevos", "aceite de oliva", "arroz", "pasta",
    "cafe molido", "pollo", "tomate", "platano", "manzana", "yogur",
    "queso", "atun", "agua", "azucar",
)


def get(url: str) -> requests.Response:
    response = requests.get(url, headers=HEADERS, timeout=35)
    response.raise_for_status()
    return response


def norm(value: str) -> str:
    import unicodedata
    value = unicodedata.normalize("NFD", value.casefold())
    return "".join(ch for ch in value if unicodedata.category(ch) != "Mn")


def main() -> None:
    report = {
        "chain": "DIA",
        "postal_code": POSTAL_CODE,
        "store_id": STORE_ID,
        "store_address": STORE_ADDRESS,
        "official_store_page": STORE_PAGE,
        "flyer_page": FLYER_PAGE,
        "generated_at": datetime.now().astimezone().isoformat(),
        "status": "not_started",
        "flyer_images": [],
        "candidate_matches": [],
        "policy": "OCR diagnóstico. Ningún precio se publica como precio local hasta revisar producto, unidad, promoción y vigencia.",
    }
    try:
        page = get(FLYER_PAGE)
        soup = BeautifulSoup(page.text, "html.parser")
        images = []
        seen = set()
        for img in soup.select("img[src]"):
            alt = " ".join((img.get("alt") or "").split())
            src = urljoin(FLYER_PAGE, img.get("src", ""))
            if "dia" not in norm(alt) or "pagina" not in norm(alt) or not re.search(r"pagina\\s+\\d+", norm(alt)):
                continue
            if src in seen:
                continue
            seen.add(src)
            page_match = re.search(r"pagina\\s+(\\d+)", norm(alt))
            images.append({"page": int(page_match.group(1)), "alt": alt, "url": src})
        images.sort(key=lambda item: item["page"])
        report["flyer_images"] = images
        if not images:
            raise RuntimeError("No se encontraron imágenes de páginas del folleto en el visor público")

        ocr_pages = []
        with tempfile.TemporaryDirectory(prefix="dia-flyer-") as tmp:
            for item in images:
                response = get(item["url"])
                image_path = Path(tmp) / f"page-{item['page']:02d}.jpg"
                image_path.write_bytes(response.content)
                # Upscale small preview pages before OCR; do not alter or infer printed prices.
                with Image.open(image_path) as image:
                    image = image.convert("RGB")
                    image = image.resize((image.width * 3, image.height * 3))
                    image.save(image_path, quality=95)
                proc = subprocess.run(
                    ["tesseract", str(image_path), "stdout", "-l", "spa+eng", "--psm", "11"],
                    capture_output=True, text=True, timeout=60, check=False,
                )
                if proc.returncode != 0:
                    raise RuntimeError(f"Tesseract falló en página {item['page']}: {proc.stderr[:300]}")
                lines = [re.sub(r"\\s+", " ", line).strip() for line in proc.stdout.splitlines() if line.strip()]
                page_text = "\\n".join(lines)
                matches = []
                for index, line in enumerate(lines):
                    normalized_line = norm(line)
                    for query in QUERIES:
                        terms = [term for term in norm(query).split() if len(term) > 2]
                        if terms and all(term in normalized_line for term in terms):
                            nearby = lines[max(0, index - 2): min(len(lines), index + 3)]
                            prices = []
                            for nearby_line in nearby:
                                prices.extend(match.group(1).replace(",", ".") for match in PRICE_RE.finditer(nearby_line))
                            matches.append({
                                "query": query,
                                "ocr_line": line,
                                "nearby_lines": nearby,
                                "price_tokens_nearby": prices,
                                "review_required": True,
                            })
                ocr_pages.append({
                    "page": item["page"],
                    "image_url": item["url"],
                    "ocr_lines": lines,
                    "matches": matches,
                })
                report["candidate_matches"].extend([
                    {"page": item["page"], **match} for match in matches
                ])
        report["ocr_pages"] = ocr_pages
        report["status"] = "ocr_completed_review_required"
    except Exception as exc:
        report["status"] = "failed"
        report["error_type"] = type(exc).__name__
        report["error"] = str(exc)[:700]
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"DIA flyer OCR: {report['status']}; images={len(report['flyer_images'])}; "
          f"candidates={len(report['candidate_matches'])}")
    for item in report["candidate_matches"][:30]:
        print(f"  p.{item['page']} {item['query']}: {item['ocr_line']} | prices={item['price_tokens_nearby']}")
    if report.get("error"):
        print("ERROR:", report["error"])


if __name__ == "__main__":
    main()
