#!/usr/bin/env python3
"""Сканер библиотеки книг для библиотечного каталога ментора.

Задачи:
  * собрать метаданные по каждому файлу в books/ (PDF через pypdf, DOCX через zip+XML);
  * извлечь оглавление: встроенные закладки (outline) либо эвристику по тексту первых страниц;
  * классифицировать главы тегами [BASE] / [UPDATE] / [SKIP] по правилам ментора;
  * записать структурированный отчёт в library_index/catalog.md;
  * вести индекс соответствия "глава -> спринт" в library_index/chapter_map.json
    (файл создаётся один раз, дальше его можно править руками, скрипт его не перезатирает).

Запуск из корня репозитория:
    python3 library_index/scan_books.py

Зависимости: pypdf (PDF). DOCX читаются стандартной библиотекой.
"""

from __future__ import annotations

import argparse
import datetime as dt
import io
import json
import multiprocessing as mp
import os
import re
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOOKS_DIR = os.path.join(ROOT, "books")
INDEX_DIR = os.path.join(ROOT, "library_index")
CATALOG = os.path.join(INDEX_DIR, "catalog.md")
CHAPTER_MAP = os.path.join(INDEX_DIR, "chapter_map.json")

FIRST_PAGES = 12           # сколько первых страниц анализируем, если нет закладок
TEXT_TIMEOUT = 60          # отдельный таймаут на извлечение текста (закладки берём быстрее)
MAX_CHAPTERS = 150         # сколько глав пишем в отчёт по одной книге
HEURISTIC_MAX = 45         # сколько строк оставляем при эвристике из текста
MAX_LINE = 160             # максимальная длина заголовка главы
MIN_TEXT_YIELD = 200       # меньше символов на первых страницах => считаем, что текстового слоя нет

SPRINTS = ["S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S9", "S10", "S11", "S12", "PHASE4"]

# --------------------------------------------------------------------------------------
# Правила тегирования. Порядок применения: SKIP -> UPDATE -> BASE.
# Ключи ищутся по нормализованному (нижнему) заголовку главы.
# --------------------------------------------------------------------------------------

SKIP_KEYWORDS = [
    # Куроуз-Росс и Петерсон-Дэви: чистые академические/физические разделы
    "peer-to-peer", "p2p", "bittorrent", "ftp", "smtp", "почтов", "email",
    "rdt", "конечные автоматы", "конечного автомата",
    "физическ", "physical layer", "мультиплексировани", "модуляц",
    "switch", "коммутатор", "csma", "mpls", "cdma",
    "wifi", "wi-fi", "wireless", "беспровод", "802.11", "wep", "wpa",
    "pgp",
    # Docker/K8s: мёртвые технологии
    "swarm", "docker swarm",
    # Шоттс: печать, вёрстка, железо
    "принтер", "printer", "lpr", "форматирование вывода", "groff", "troff",
    "cd-rom", "компакт-диск", "справочник",
    # Редактор и мелочи, которые уже отработаны
    "многооконн", "оконные буферы",
]

UPDATE_KEYWORDS = [
    # Go: устаревшие подходы, но идея главы полезна
    "gopath", "dep ", "ioutil", "рефлекси", "reflection", "unsafe",
    "cgo", "сборка мусора",
    # Сеть: проверить актуальность (TLS 1.3, QUIC)
    "tls", "ssl", "сертификат", "криптограф", "шифров", "encryption",
    "http/1", "http/2", "quic",
    # Контейнеры/K8s: устаревшие API и механизмы
    "podsecuritypolicy", "psp", "extensions/v1beta1",
    "seccomp", "apparmor", "namespaces", "cgroups", "rootless",
    "rbac", "network policy", "security context", "образ", "image security",
    # CI/CD и supply chain
    "ci/cd", "pipeline", "supply chain", "sbom", "подписи", "cosign",
    "github actions", "terraform", "ansible", "конфигурац",
    # БД
    "миграц", "резервное копирование", "бэкап", "backup", "индекс", "index",
    "транзакц", "transaction", "репликац", "replication",
]

BASE_KEYWORDS = [
    # Go-фундамент
    "срез", "slice", "map", "карт", "структур", "struct", "указател", "pointer",
    "интерфейс", "interface", "ошибки", "error", "функци", "function",
    "метод", "method", "generics", "обобщен",
    "goroutine", "горутин", "канал", "channel", "context", "контекст",
    "concurrency", "конкурент", "mutex", "мьютекс", "sync", "waitgroup",
    "тестирован", "test", "defer", "panic", "recover",
    # Linux/сеть
    "файлов", "навигац", "процесс", "process", "права", "permission",
    "bash", "скрипт", "оболочка", "shell", "pipe", "конвейер",
    "tcp", "udp", "dns", "сокет", "socket", "http", "openapi", "rest",
    "namespaces", "cgroups",
]




# --------------------------------------------------------------------------------------
# Нормализация и тегирование
# --------------------------------------------------------------------------------------

def norm(text: str) -> str:
    """Приводит заголовок к нижнему регистру для поиска ключевых слов."""
    return (text or "").strip().lower()


def classify(title: str) -> str:
    """Возвращает тег [BASE]/[UPDATE]/[SKIP] для заголовка главы."""
    t = norm(title)
    for kw in SKIP_KEYWORDS:
        if kw in t:
            return "SKIP"
    for kw in UPDATE_KEYWORDS:
        if kw in t:
            return "UPDATE"
    for kw in BASE_KEYWORDS:
        if kw in t:
            return "BASE"
    return "BASE" if len(t) else "UPDATE"


def tag_reason(title: str, tag: str) -> str:
    """Короткое обоснование тега по совпавшему ключевому слову."""
    t = norm(title)
    table = {"SKIP": SKIP_KEYWORDS, "UPDATE": UPDATE_KEYWORDS, "BASE": BASE_KEYWORDS}
    for kw in table.get(tag, []):
        if kw in t:
            if tag == "SKIP":
                return "устаревшее/академическое: " + kw
            if tag == "UPDATE":
                return "проверить актуальность: " + kw
            return "базовая тема: " + kw
    return "эвристика"


def title_from_filename(path: str) -> str:
    base = os.path.basename(path)
    base = re.sub(r"\.(pdf|docx)$", "", base, flags=re.IGNORECASE)
    return base.strip()



# --------------------------------------------------------------------------------------
# Извлечение данных из файлов
# --------------------------------------------------------------------------------------

def _pdf_page_of(reader, dest) -> int | None:
    """Определяет номер страницы (1-based) по объекту-назначению из закладки."""
    try:
        pg = reader.get_destination_page_number(dest)
        if isinstance(pg, int) and pg >= 0:
            return pg + 1
    except Exception:
        return None
    return None


def extract_pdf_meta(path: str) -> dict:
    """Быстрый этап: метаданные и закладки PDF, без чтения текста страниц."""
    from pypdf import PdfReader

    reader = PdfReader(path)
    npages = len(reader.pages)

    outline = []
    try:
        raw = reader.outline
        stack = [(o, 0) for o in raw]
        while stack:
            node, depth = stack.pop(0)
            if isinstance(node, list):
                stack = [(c, depth + 1) for c in node] + stack
                continue
            title = clean_line(getattr(node, "title", "") or "")
            page = _pdf_page_of(reader, node)
            if title:
                outline.append({"title": title[:MAX_LINE], "page": page, "depth": depth})
            if len(outline) >= MAX_CHAPTERS * 2:
                break
    except Exception:
        outline = []

    return {
        "kind": "pdf",
        "pages": npages,
        "encrypted": bool(reader.is_encrypted),
        "outline": outline,
        "first_text": "",
    }


def extract_pdf_text(path: str, npages_hint: int = 0) -> dict:
    """Медленный этап: текст первых страниц PDF (нужен только когда нет закладок)."""
    from pypdf import PdfReader

    reader = PdfReader(path)
    npages = len(reader.pages) or npages_hint
    first_text = ""
    for i in range(min(FIRST_PAGES, npages)):
        try:
            first_text += (reader.pages[i].extract_text() or "") + "\n\f"
        except Exception:
            first_text += "\n\f"
    return {"kind": "pdf", "pages": npages, "encrypted": False, "outline": [], "first_text": first_text}


def extract_docx(path: str) -> dict:
    """Читает DOCX через zipfile: заголовки (по стилю Heading) и первые абзацы."""
    with zipfile.ZipFile(path) as z:
        try:
            xml = z.read("word/document.xml").decode("utf-8", "replace")
        except KeyError:
            return {"kind": "docx", "pages": 0, "encrypted": False,
                    "outline": [], "first_text": "", "error": "word/document.xml не найден"}

    paragraphs = re.findall(r"<w:p[ >].*?</w:p>", xml, flags=re.DOTALL)
    headings, plain = [], []
    for p in paragraphs:
        text = clean_line("".join(re.findall(r"<w:t[^>]*>(.*?)</w:t>", p, flags=re.DOTALL))
                          .replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">"))
        if not text:
            continue
        style = re.search(r'w:val="([^"]*)"', p)
        style_val = (style.group(1) if style else "").lower()
        if "heading" in style_val or "заголовок" in style_val:
            headings.append(text[:MAX_LINE])
        plain.append(text)
        if len(plain) >= MAX_CHAPTERS * 3:
            break

    outline = [{"title": h, "page": None, "depth": 0} for h in headings]
    used_headings = bool(outline)
    if not outline:
        outline = [{"title": t, "page": None, "depth": 0} for t in plain[:MAX_CHAPTERS]]
    return {"kind": "docx", "pages": 0, "encrypted": False, "headings": used_headings,
            "outline": outline, "first_text": "\n".join(plain)}


CHAPTER_RE = re.compile(
    r"^\s*(?:chapter|глава|part|часть|раздел|section)\s+[\w\d]+"
    r"|^\s*\d{1,2}(?:\.\d{1,2}){0,2}\.?\s+\S",
    flags=re.IGNORECASE,
)


def toc_from_text(first_text: str) -> list[dict]:
    """Эвристика: вытаскивает строки, похожие на заголовки глав, из текста первых страниц."""
    found = []
    seen = set()
    for raw in first_text.splitlines():
        line = clean_line(raw)
        if not (6 <= len(line) <= MAX_LINE):
            continue
        if line.count(" ") > 14 or line.endswith((".", ",", ";")):
            continue
        if not CHAPTER_RE.match(line):
            continue
        key = norm(line)
        if key in seen:
            continue
        seen.add(key)
        found.append({"title": line, "page": None, "depth": 0})
        if len(found) >= MAX_CHAPTERS:
            break
    return found


def worker(kind: str, path: str, text_timeout: int, q) -> None:
    """Запускается в дочернем процессе, чтобы зависший файл не блокировал скан.

    Для PDF: сначала быстро берём закладки. Если оглавление из закладок достаточно
    подробное, текст страниц не читаем (на части книг он извлекается крайне медленно).
    """
    import logging
    logging.getLogger("pypdf").setLevel(logging.CRITICAL)
    try:
        if kind == "docx":
            q.put(("ok", extract_docx(path)))
            return
        meta = extract_pdf_meta(path)
        rich = len(meta.get("outline") or []) >= 5
        if not rich:
            try:
                text = extract_pdf_text(path, meta.get("pages", 0))
                meta["first_text"] = text.get("first_text", "")
            except Exception as exc:  # noqa: BLE001
                meta["text_error"] = f"{type(exc).__name__}: {exc}"
        q.put(("ok", meta))
    except Exception as exc:  # noqa: BLE001 - нужен любой сбой файла
        q.put(("err", f"{type(exc).__name__}: {exc}"))


def scan_file(kind: str, path: str, timeout: int, text_timeout: int) -> dict:
    """Сканирует один файл с жёстким таймаутом через дочерний процесс."""
    ctx = mp.get_context("spawn")
    q = ctx.Queue()
    proc = ctx.Process(target=worker, args=(kind, path, text_timeout, q), daemon=True)
    proc.start()
    proc.join(timeout)
    if proc.is_alive():
        proc.terminate()
        proc.join(5)
        if proc.is_alive():
            proc.kill()
        return {"kind": kind, "pages": 0, "encrypted": False, "outline": [],
                "first_text": "", "error": f"timeout>{timeout}s"}
    try:
        status, payload = q.get_nowait()
    except Exception:
        return {"kind": kind, "pages": 0, "encrypted": False, "outline": [],
                "first_text": "", "error": "процесс завершился без данных"}
    if status == "err":
        return {"kind": kind, "pages": 0, "encrypted": False, "outline": [],
                "first_text": "", "error": payload}
    return payload


def pick_outline_level(outline: list[dict]) -> list[dict]:
    """Выбирает уровень оглавления, наиболее похожий на список глав.

    В части книг верхний уровень — это «части», а главы лежат на уровень глубже.
    Берём уровень, у которого число заголовков близко к типичному числу глав (4..45),
    отдавая предпочтение уровню с большим числом заголовков, а при равенстве — верхнему.
    """
    if not outline:
        return outline
    counts: dict[int, int] = {}
    for ch in outline:
        d = ch.get("depth", 0)
        counts[d] = counts.get(d, 0) + 1
    candidates = [(n, d) for d, n in counts.items() if 4 <= n <= 45]
    if not candidates:
        depth = min(counts)
        return [ch for ch in outline if ch.get("depth", 0) == depth]
    candidates.sort(key=lambda x: (-x[0], x[1]))
    depth = candidates[0][1]
    return [ch for ch in outline if ch.get("depth", 0) == depth]


def analyze(path: str, data: dict, timeout: int) -> dict:
    """Собирает итоговую запись по книге: главы с тегами, статус извлечения."""
    rel = os.path.relpath(path, ROOT)
    entry = {
        "path": rel,
        "title": title_from_filename(path),
        "kind": data.get("kind", "pdf"),
        "pages": data.get("pages", 0),
        "encrypted": data.get("encrypted", False),
        "error": data.get("error"),
        "chapters": [],
        "extraction": "outline",
        "notes": [],
    }

    outline = data.get("outline") or []
    first_text = data.get("first_text") or ""
    text_yield = len(clean_line(first_text))

    if not outline:
        outline = toc_from_text(first_text)
        entry["extraction"] = "heuristic" if outline else "none"

    # Если есть закладки, выбираем уровень, наиболее похожий на список глав.
    outline = pick_outline_level(outline)

    # Чистим заголовки: убираем префикс "Chapter N:", отбрасываем служебные разделы.
    cleaned = []
    seen = set()
    for ch in outline:
        title = strip_prefix(ch["title"])
        if not title or len(title) < 3:
            continue
        if norm(title) in NOISE_TITLES:
            continue
        key = norm(title)
        if key in seen:
            continue
        seen.add(key)
        cleaned.append({"title": title[:MAX_LINE], "page": ch.get("page"), "depth": ch.get("depth", 0)})
    limit = HEURISTIC_MAX if entry["extraction"] == "heuristic" else MAX_CHAPTERS
    outline = cleaned[:limit]
    if entry["extraction"] == "heuristic" and len(cleaned) > limit:
        entry["notes"].append(f"Эвристика: строк много, оставлены первые {limit}.")

    if entry["kind"] == "docx" and not data.get("headings", False):
        entry["notes"].append("DOCX без стилей Heading: оглавление собрано из абзацев (черновое, разобрать вручную).")

    if data.get("encrypted"):
        entry["notes"].append("PDF зашифрован: извлечение ограничено.")
    if entry["kind"] == "pdf" and not outline and text_yield < MIN_TEXT_YIELD:
        entry["notes"].append("Нет закладок и нет текстового слоя (скан/картинки): нужен OCR.")
        entry["extraction"] = "scan-only"
    elif entry["kind"] == "pdf" and not outline and data.get("text_error"):
        entry["notes"].append("Не удалось прочитать текст страниц: " + data["text_error"])
        entry["extraction"] = "none"
    if not outline and entry["extraction"] not in ("scan-only", "none"):
        entry["extraction"] = "none"
        entry["notes"].append("Оглавление не извлечено: разобрать вручную.")

    for ch in outline[:MAX_CHAPTERS]:
        tag = classify(ch["title"])
        entry["chapters"].append({
            "title": ch["title"],
            "page": ch.get("page"),
            "tag": tag,
            "reason": tag_reason(ch["title"], tag),
        })
    return entry



# --------------------------------------------------------------------------------------
# Индекс "глава -> спринт" и рендер отчёта
# --------------------------------------------------------------------------------------

def load_chapter_map() -> dict:
    """Читает сохранённый индекс соответствия глав спринтам (если он есть)."""
    if os.path.exists(CHAPTER_MAP):
        try:
            with open(CHAPTER_MAP, encoding="utf-8") as fh:
                return json.load(fh)
        except Exception:
            return {}
    return {}


def save_chapter_map(entries: list[dict]) -> None:
    """Создаёт chapter_map.json при первом запуске. Существующий файл не трогает."""
    if os.path.exists(CHAPTER_MAP):
        return
    data = {
        "_comment": ("Индекс соответствия 'файл/глава -> спринт'. Заполняется вручную по "
                     "мере прохождения спринтов. Скрипт создаёт файл один раз и не перезаписывает."),
        "sprints": SPRINTS,
        "items": [],
    }
    for e in entries:
        for ch in e["chapters"]:
            data["items"].append({
                "book": e["path"],
                "chapter": ch["title"],
                "page": ch["page"],
                "tag": ch["tag"],
                "sprint": "",
                "status": "",
            })
    with open(CHAPTER_MAP, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)


def esc(text: str) -> str:
    return (text or "").replace("|", "\\|").replace("\n", " ")


def render(entries: list[dict], chapter_map: dict) -> str:
    lines = []
    today = dt.date.today().isoformat()
    counts = {"BASE": 0, "UPDATE": 0, "SKIP": 0}
    for e in entries:
        for ch in e["chapters"]:
            counts[ch["tag"]] = counts.get(ch["tag"], 0) + 1

    lines.append("# Каталог библиотеки книг (mentor)")
    lines.append("")
    lines.append(f"Сгенерировано: **{today}** автоматически скриптом "
                 f"`library_index/scan_books.py` (pypdf + zip).")
    lines.append("")
    lines.append("## Легенда")
    lines.append("")
    lines.append("| Тег | Значение | Действие |")
    lines.append("| :-- | :-- | :-- |")
    lines.append("| `[BASE]` | Фундаментальная теория | Читать в рамках спринта сплошняком |")
    lines.append("| `[UPDATE]` | Тема нужна, но подход в книге устарел | Читать, но сверять с актуальным стеком 2026 |")
    lines.append("| `[SKIP]` | Академическая/мёртвая тема | Пропустить, вернуться при необходимости |")
    lines.append("")
    lines.append(f"Всего файлов: **{len(entries)}**; распознанных глав: "
                 f"**{sum(len(e['chapters']) for e in entries)}**; "
                 f"BASE={counts.get('BASE', 0)}, UPDATE={counts.get('UPDATE', 0)}, SKIP={counts.get('SKIP', 0)}.")
    lines.append("")
    lines.append("Колонка «Извлечение»: `outline` — оглавление из встроенных закладок; "
                 "`heuristic` — заголовки угаданы по тексту первых страниц; "
                 "`scan-only` — нет текстового слоя (нужен OCR); `none` — оглавление не найдено, "
                 "разобрать вручную.")
    lines.append("")

    by_folder: dict[str, list[dict]] = {}
    for e in entries:
        folder = os.path.relpath(os.path.dirname(e["path"]), "books")
        by_folder.setdefault(folder, []).append(e)

    for folder in sorted(by_folder):
        lines.append(f"## books/{folder}")
        lines.append("")
        lines.append("| Книга | Стр. | Оглавление | Извлечение | Ошибка |")
        lines.append("| :-- | --: | --: | :-- | :-- |")
        for e in sorted(by_folder[folder], key=lambda x: x["title"].lower()):
            err = esc(e["error"]) if e["error"] else "-"
            pages = e["pages"] if e["pages"] else "-"
            lines.append(f"| {e['title']} | {pages} | {len(e['chapters'])} | "
                         f"{e['extraction']} | {err} |")
        lines.append("")

        for e in sorted(by_folder[folder], key=lambda x: x["title"].lower()):
            lines.append(f"### {e['title']}")
            lines.append("")
            lines.append(f"- Файл: `{e['path']}`")
            if e["notes"]:
                for note in e["notes"]:
                    lines.append(f"- Внимание: {note}")
            if not e["chapters"]:
                lines.append("- Оглавление извлечь не удалось. Разобрать книгу вручную и "
                             "вписать теги в `library_index/chapter_map.json`.")
                lines.append("")
                continue
            lines.append("")
            lines.append("| # | Глава/раздел | Стр. | Тег | Обоснование |")
            lines.append("| --: | :-- | --: | :-- | :-- |")
            for i, ch in enumerate(e["chapters"], 1):
                page = ch["page"] if ch["page"] else "-"
                lines.append(f"| {i} | {esc(ch['title'])} | {page} | [{ch['tag']}] | {esc(ch['reason'])} |")
            lines.append("")

    return "\n".join(lines) + "\n"


def clean_line(line: str) -> str:
    line = re.sub(r"[\x00-\x1f]", " ", line)
    line = re.sub(r"\.{2,}\s*\d*", " ", line)          # точки-выноски и номер страницы
    line = re.sub(r"\s+", " ", line).strip(" .·-—\t")
    line = re.sub(r"\s+\d{1,4}$", "", line)             # висячий номер страницы справа
    return line


CHAPTER_PREFIX = re.compile(r"^\s*(?:chapter|глава|part|часть)\s+[\w\d]+[:.\-–]?\s*", re.IGNORECASE)
NUM_PREFIX = re.compile(r"^\s*\d{1,3}\s*[:.)\-–]\s+")
NOISE_TITLES = {"summary", "technical requirements", "conclusion", "references",
                "contents", "table of contents", "about the author", "index",
                "about this edition", "about the authors", "preface",
                "содержание", "оглавление", "введение", "заключение", "предметный указатель"}


def strip_prefix(title: str) -> str:
    title = CHAPTER_PREFIX.sub("", title)
    title = NUM_PREFIX.sub("", title)
    return title.strip()


# --------------------------------------------------------------------------------------
# Точка входа
# --------------------------------------------------------------------------------------

def collect_files() -> list[tuple[str, str]]:
    """Возвращает список (kind, path) по всем PDF/DOCX в books/, кроме Windows-артефактов."""
    found = []
    for dirpath, _dirs, files in os.walk(BOOKS_DIR):
        for name in files:
            lower = name.lower()
            if "zone.identifier" in lower:
                continue
            if lower.endswith(".pdf"):
                found.append(("pdf", os.path.join(dirpath, name)))
            elif lower.endswith(".docx"):
                found.append(("docx", os.path.join(dirpath, name)))
    return sorted(found, key=lambda x: x[1].lower())


def main() -> int:
    parser = argparse.ArgumentParser(description="Сканер библиотеки книг для каталога")
    parser.add_argument("--timeout", type=int, default=120, help="таймаут на один файл, сек")
    parser.add_argument("--text-timeout", type=int, default=60,
                        help="таймаут на извлечение текста страниц (fallback без закладок), сек")
    parser.add_argument("--only", default="", help="фильтр подстроки пути (для отладки одного файла)")
    args = parser.parse_args()

    if not os.path.isdir(BOOKS_DIR):
        print(f"Нет папки {BOOKS_DIR}", file=sys.stderr)
        return 2

    files = collect_files()
    if args.only:
        files = [f for f in files if args.only.lower() in f[1].lower()]

    print(f"Найдено файлов: {len(files)} (таймаут {args.timeout}s на файл)")
    entries = []
    for kind, path in files:
        rel = os.path.relpath(path, ROOT)
        print(f"  сканирую: {rel} ...", flush=True)
        data = scan_file(kind, path, args.timeout, args.text_timeout)
        entry = analyze(path, data, args.timeout)
        status = entry["extraction"]
        if entry["error"]:
            status += f" ({entry['error']})"
        print(f"    -> глав: {len(entry['chapters'])}, извлечение: {status}", flush=True)
        entries.append(entry)

    chapter_map = load_chapter_map()
    os.makedirs(INDEX_DIR, exist_ok=True)
    with open(CATALOG, "w", encoding="utf-8") as fh:
        fh.write(render(entries, chapter_map))
    save_chapter_map(entries)

    print(f"Готово: {os.path.relpath(CATALOG, ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

