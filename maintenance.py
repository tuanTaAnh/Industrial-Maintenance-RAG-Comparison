import hashlib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

import numpy as np
import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent
INDEX = ROOT / "data" / "index.json"
MODEL = os.getenv("UR5E_CHAT_MODEL", "qwen3.5:4b")
EMBED_MODEL = os.getenv("UR5E_EMBED_MODEL", "nomic-embed-text:latest")
OLLAMA = os.getenv("UR5E_OLLAMA_URL", "http://127.0.0.1:11434")
MANUAL = "https://www.universal-robots.com/download/manuals-e-seriesur-series/user/ur5e/524/user-manual-ur5e-e-series-sw-524-english-international-en/"
BASE = "https://www.universal-robots.com/manuals/EN/HTML/SW5_24/Content/prod-usr-man/complianceUR5e/"
SOURCES = {
    "Maintenance and Repair": BASE + "H_g5_sections/maintenance_and_repair/maintenanceAndRepair_en.htm",
    "Robot Arm Cleaning and Inspection": BASE + "H_g5_sections/maintenance_and_repair/cleaning_inspection_en.htm",
    "General Warnings and Cautions": BASE + "H_g5_sections/safety_g5/warnings_cautions.htm",
    "Log Tab": BASE + "SW_sections/maint_repair/log_tab.htm",
    "Technical Specifications UR5e": BASE + "H_g5_sections/appendix_g5/tech_spec_sheet.htm",
}


def ollama(path, payload):
    response = requests.post(f"{OLLAMA}/api/{path}", json=payload, timeout=150)
    if not response.ok:
        raise RuntimeError(f"Ollama {path} returned HTTP {response.status_code}: {response.text[:200]}")
    return response.json()


def extract_chunks(title, html):
    soup = BeautifulSoup(html, "html.parser")
    heading = next(
        (node for node in soup.select("h1, h2") if node.get_text(" ", strip=True) == title),
        None,
    )
    if heading is None:
        raise ValueError(f"Expected manual heading not found: {title}")
    main = heading.find_parent(id="mc-main-content") or heading.find_parent("main") or heading.find_parent(attrs={"role": "main"}) or heading.parent
    for node in main.select("nav, script, style, form, .breadcrumbs"):
        node.decompose()
    label, blocks, chunks = title, [], []

    def flush():
        if blocks:
            chunks.append(f"{title} / {label}\n" + "\n".join(blocks))
            blocks.clear()

    def table_lines(table):
        lines = []
        for row in table.find_all("tr"):
            if row.find_parent("table") is not table:
                continue
            cells = row.find_all(["th", "td"], recursive=False)
            direct = [" ".join(
                item.strip() for item in cell.find_all(string=True)
                if item.strip() and item.find_parent("table") is table
            ) for cell in cells]
            if any(direct):
                lines.append(" | ".join(direct))
            for nested in row.find_all("table"):
                if nested.find_parent("table") is table:
                    lines.extend(table_lines(nested))
        return lines

    for node in main.find_all(["h1", "h2", "h3", "h4", "p", "ol", "ul", "table", "div"]):
        is_warning = node.name == "div" and re.search(
            r"warning|caution|notice", " ".join(node.get("class", [])), re.I
        )
        if node.name == "div" and not is_warning:
            continue
        parents = node.parents
        if any(parent is not main and (
            parent.name in {"ol", "ul", "table"}
            or re.search(r"warning|caution|notice", " ".join(parent.get("class", [])), re.I)
        ) for parent in parents):
            continue
        if node.name == "table":
            value = "\n".join(table_lines(node))
        else:
            value = node.get_text(" ", strip=True)
        if not value:
            continue
        if node.name in {"h1", "h2", "h3", "h4"}:
            flush()
            label = value
        else:
            if sum(len(block.split()) for block in blocks) + len(value.split()) > 260:
                flush()
            blocks.append(value)
    flush()
    if not chunks:
        raise ValueError(f"No document content extracted: {title}")
    return chunks


def prepare_index():
    chunks = []
    for title, url in SOURCES.items():
        response = requests.get(url, timeout=30)
        response.raise_for_status()
        if not response.url.startswith(BASE):
            raise ValueError(f"Unexpected manual redirect: {response.url}")
        source_hash = hashlib.sha256(response.content).hexdigest()
        for content in extract_chunks(title, response.content.decode("utf-8-sig")):
            chunks.append({
                "id": f"UR5E-{len(chunks) + 1:03}",
                "section": title,
                "url": url,
                "sha256": source_hash,
                "text": content,
            })
    vectors = ollama("embed", {"model": EMBED_MODEL, "input": [c["text"] for c in chunks]})["embeddings"]
    if len(vectors) != len(chunks):
        raise ValueError("Ollama returned an unexpected number of embeddings.")
    payload = {
        "embedding_model": EMBED_MODEL,
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "chunks": chunks,
        "vectors": vectors,
    }
    INDEX.parent.mkdir(exist_ok=True)
    temporary = INDEX.with_suffix(".tmp")
    temporary.write_text(json.dumps(payload), encoding="utf-8")
    temporary.replace(INDEX)
    return len(chunks)


def load_index():
    if INDEX.exists():
        return json.loads(INDEX.read_text(encoding="utf-8"))
    return None


def retrieve(question, index):
    if index["embedding_model"] != EMBED_MODEL:
        raise ValueError("Rebuild the manual index for the configured embedding model.")
    query = np.asarray(ollama("embed", {"model": EMBED_MODEL, "input": question})["embeddings"][0])
    vectors = np.asarray(index["vectors"])
    denominator = np.linalg.norm(vectors, axis=1) * np.linalg.norm(query)
    scores = np.divide(vectors @ query, denominator, out=np.zeros(len(vectors)), where=denominator > 0)
    return [index["chunks"][int(i)] for i in np.argsort(-scores, kind="stable")[:5]]


def answer(question, index=None):
    started = perf_counter()
    excerpts = retrieve(question, index) if index is not None else []
    user_message = question
    if excerpts:
        context = "\n\n".join(f"[{chunk['id']}] {chunk['text']}" for chunk in excerpts)
        user_message += f"\n\nOfficial UR5e manual excerpts:\n{context}"
    result = ollama("chat", {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": (
                "Answer the English UR5e maintenance question in at most three short sentences. "
                "Include only facts needed to answer the question. "
                "Use manual excerpts as evidence when supplied. State uncertainty about "
                "missing facts and preserve any relevant conditions or warnings."
            )},
            {"role": "user", "content": user_message},
        ],
        "stream": False,
        "think": False,
        "options": {"temperature": 0, "seed": 42, "num_predict": 300, "num_ctx": 6144},
    })
    elapsed = perf_counter() - started
    content = result["message"]["content"].strip()
    if not content:
        raise RuntimeError("The model returned an empty answer.")
    return {"text": content, "seconds": elapsed, "sources": excerpts}


if __name__ == "__main__":
    print(f"Indexed {prepare_index()} chunks from {len(SOURCES)} official manual sections.")
