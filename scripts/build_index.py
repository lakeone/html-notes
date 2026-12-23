#!/usr/bin/env python3
"""Scan notes/**/*.html and generate index.html and notes.json."""

from __future__ import annotations

import datetime as dt
import html
import json
import re
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
NOTES_DIR = ROOT / "notes"
INDEX_HTML = ROOT / "index.html"
NOTES_JSON = ROOT / "notes.json"

SITE_TITLE = "技术笔记库"
SITE_SUBTITLE = "HTML 技术文档、原理剖析与交互式可视化归档"


class NoteMetadataParser(HTMLParser):
    """Fast streaming HTML parser that skips heavy style/script/base64 payloads."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title_parts: list[str] = []
        self.h1_parts: list[str] = []
        self.paragraphs: list[str] = []
        self._current_p: list[str] = []
        self.meta: dict[str, str] = {}
        self.has_script = False
        self.has_canvas = False
        self.has_svg = False
        self.text_chars = 0

        self._in_title = False
        self._in_h1 = False
        self._in_p = False
        self._skip_depth = 0
        self._in_body = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in ("style", "script"):
            self._skip_depth += 1
            if t == "script":
                self.has_script = True
            return
        if t == "canvas":
            self.has_canvas = True
        elif t == "svg":
            self.has_svg = True
        elif t == "body":
            self._in_body = True
        elif t == "title":
            self._in_title = True
        elif t == "h1" and not self.h1_parts:
            self._in_h1 = True
        elif t == "p" and self._in_body and len(self.paragraphs) < 8:
            self._in_p = True
            self._current_p = []
        elif t == "meta":
            attr_map = {k.lower(): (v or "") for k, v in attrs}
            name = attr_map.get("name", "").strip().lower()
            content = attr_map.get("content", "").strip()
            if name and content and name not in self.meta:
                self.meta[name] = content

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in ("style", "script"):
            self._skip_depth = max(0, self._skip_depth - 1)
            return
        if t == "title":
            self._in_title = False
        elif t == "h1":
            self._in_h1 = False
        elif t == "p" and self._in_p:
            self._in_p = False
            text = re.sub(r"\s+", " ", "".join(self._current_p)).strip()
            if len(text) >= 18:
                self.paragraphs.append(text)
            self._current_p = []

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        if self._in_title:
            self.title_parts.append(data)
        if self._in_h1:
            self.h1_parts.append(data)
        if self._in_p:
            self._current_p.append(data)
        if self._in_body:
            stripped = re.sub(r"\s+", "", data)
            self.text_chars += len(stripped)


def get_git_timestamp(file_path: Path) -> str | None:
    """Return ISO timestamp of the last git commit touching file_path, if available."""
    try:
        rel = file_path.relative_to(ROOT).as_posix()
        out = subprocess.check_output(
            ["git", "log", "-1", "--format=%cI", "--", rel],
            cwd=ROOT,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
        ).strip()
        return out or None
    except Exception:
        return None


def format_size(size_bytes: int) -> str:
    if size_bytes < 1024:
        return f"{size_bytes} B"
    if size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    return f"{size_bytes / (1024 * 1024):.2f} MB"


def parse_note(file_path: Path) -> dict:
    rel_from_notes = file_path.relative_to(NOTES_DIR)
    rel_from_root = file_path.relative_to(ROOT).as_posix()

    raw_html = file_path.read_text(encoding="utf-8", errors="ignore")
    parser = NoteMetadataParser()
    parser.feed(raw_html)

    title = (
        re.sub(r"\s+", " ", "".join(parser.title_parts)).strip()
        or re.sub(r"\s+", " ", "".join(parser.h1_parts)).strip()
        or file_path.stem.replace("_", " ")
    )

    # Category: <meta name="category"> > subfolder under notes/ > 未分类
    folder_category = rel_from_notes.parent.as_posix()
    if folder_category == ".":
        folder_category = "未分类"
    category = parser.meta.get("category") or folder_category

    # Description: <meta name="description"> > best paragraph snippet
    summary = parser.meta.get("description", "").strip()
    if not summary and parser.paragraphs:
        # Prefer the first paragraph that looks like body text rather than pure metadata
        summary = parser.paragraphs[0]
        for p in parser.paragraphs:
            if not re.match(r"^(作者|日期|来源|参考|标签|分类|Date|Author)\s*[:：]", p):
                summary = p
                break
    if len(summary) > 150:
        summary = summary[:147].rstrip() + "..."

    # Tags from <meta name="keywords">
    raw_tags = parser.meta.get("keywords", "")
    tags = [t.strip() for t in re.split(r"[,，、;；]+", raw_tags) if t.strip()]

    # Timestamp: prefer git commit date (consistent in CI), fallback to file mtime
    iso_time = get_git_timestamp(file_path)
    if iso_time:
        try:
            parsed_dt = dt.datetime.fromisoformat(iso_time.replace("Z", "+00:00"))
            sort_ts = parsed_dt.timestamp()
            date_str = parsed_dt.strftime("%Y-%m-%d")
        except ValueError:
            mtime = file_path.stat().st_mtime
            sort_ts = mtime
            date_str = dt.datetime.fromtimestamp(mtime).strftime("%Y-%m-%d")
    else:
        mtime = file_path.stat().st_mtime
        sort_ts = mtime
        date_str = dt.datetime.fromtimestamp(mtime).strftime("%Y-%m-%d")

    size_bytes = file_path.stat().st_size
    read_minutes = max(1, round(parser.text_chars / 450))

    # URL-encode each path segment for reliable links on GitHub Pages
    encoded_href = "/".join(quote(part) for part in rel_from_root.split("/"))

    return {
        "title": title,
        "summary": summary,
        "category": category,
        "tags": tags,
        "path": rel_from_root,
        "href": encoded_href,
        "filename": file_path.name,
        "date": date_str,
        "sort_ts": sort_ts,
        "size_bytes": size_bytes,
        "size_label": format_size(size_bytes),
        "char_count": parser.text_chars,
        "read_minutes": read_minutes,
        "interactive": bool(parser.has_script or parser.has_canvas or parser.has_svg),
    }


def collect_notes() -> list[dict]:
    if not NOTES_DIR.exists():
        NOTES_DIR.mkdir(parents=True, exist_ok=True)
        return []

    html_files = sorted(
        p
        for p in NOTES_DIR.rglob("*.html")
        if not any(part.startswith(".") for part in p.relative_to(NOTES_DIR).parts)
    )
    notes = [parse_note(p) for p in html_files]
    notes.sort(key=lambda n: (-n["sort_ts"], n["title"]))
    return notes


def render_index_html(notes: list[dict]) -> str:
    notes_json_embedded = json.dumps(notes, ensure_ascii=False).replace("</", "<\\/")
    generated_at = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    title_escaped = html.escape(SITE_TITLE)
    subtitle_escaped = html.escape(SITE_SUBTITLE)

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{title_escaped}</title>
<style>
  :root {{
    --bg: #f8fafc;
    --surface: #ffffff;
    --surface-hover: #f1f5f9;
    --text: #0f172a;
    --text-secondary: #475569;
    --muted: #64748b;
    --primary: #2563eb;
    --primary-soft: #eff6ff;
    --border: #e2e8f0;
    --badge-bg: #f1f5f9;
    --badge-text: #334155;
    --interactive-bg: #ecfdf5;
    --interactive-text: #047857;
    --shadow: 0 4px 20px rgba(15, 23, 42, 0.05);
    --shadow-hover: 0 10px 28px rgba(37, 99, 235, 0.12);
    --hero-bg: linear-gradient(135deg, #0f172a 0%, #1e3a8a 100%);
  }}
  [data-theme="dark"] {{
    --bg: #0b1120;
    --surface: #111827;
    --surface-hover: #1e293b;
    --text: #f1f5f9;
    --text-secondary: #cbd5e1;
    --muted: #94a3b8;
    --primary: #60a5fa;
    --primary-soft: rgba(59, 130, 246, 0.16);
    --border: #1e293b;
    --badge-bg: #1e293b;
    --badge-text: #cbd5e1;
    --interactive-bg: rgba(16, 185, 129, 0.16);
    --interactive-text: #34d399;
    --shadow: 0 4px 20px rgba(0, 0, 0, 0.35);
    --shadow-hover: 0 10px 28px rgba(0, 0, 0, 0.5);
    --hero-bg: linear-gradient(135deg, #020617 0%, #172554 100%);
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    font-family: "PingFang SC", "Microsoft YaHei", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    background: var(--bg);
    color: var(--text);
    line-height: 1.6;
    transition: background 0.2s ease, color 0.2s ease;
  }}
  .wrap {{
    max-width: 1080px;
    margin: 0 auto;
    padding: 28px 18px 64px;
  }}
  .hero {{
    background: var(--hero-bg);
    color: #f8fafc;
    border-radius: 18px;
    padding: 30px 32px;
    margin-bottom: 24px;
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 16px;
    flex-wrap: wrap;
    box-shadow: var(--shadow);
  }}
  .hero h1 {{
    margin: 0 0 8px;
    font-size: 28px;
    letter-spacing: -0.02em;
  }}
  .hero p {{
    margin: 0;
    color: #cbd5e1;
    font-size: 14.5px;
  }}
  .hero-actions {{
    display: flex;
    align-items: center;
    gap: 10px;
  }}
  .stat-pill {{
    background: rgba(255, 255, 255, 0.12);
    border: 1px solid rgba(255, 255, 255, 0.18);
    color: #e2e8f0;
    padding: 6px 12px;
    border-radius: 999px;
    font-size: 13px;
    white-space: nowrap;
  }}
  .theme-btn {{
    background: rgba(255, 255, 255, 0.14);
    border: 1px solid rgba(255, 255, 255, 0.22);
    color: #ffffff;
    padding: 7px 13px;
    border-radius: 10px;
    font-size: 13px;
    cursor: pointer;
    transition: background 0.15s ease;
  }}
  .theme-btn:hover {{
    background: rgba(255, 255, 255, 0.24);
  }}
  .toolbar {{
    display: flex;
    gap: 12px;
    flex-wrap: wrap;
    align-items: center;
    margin-bottom: 16px;
  }}
  .search-box {{
    flex: 1 1 280px;
    position: relative;
  }}
  .search-box input {{
    width: 100%;
    padding: 11px 42px 11px 16px;
    border-radius: 12px;
    border: 1px solid var(--border);
    background: var(--surface);
    color: var(--text);
    font-size: 14.5px;
    outline: none;
    transition: border-color 0.15s ease, box-shadow 0.15s ease;
  }}
  .search-box input:focus {{
    border-color: var(--primary);
    box-shadow: 0 0 0 3px var(--primary-soft);
  }}
  .search-hint {{
    position: absolute;
    right: 12px;
    top: 50%;
    transform: translateY(-50%);
    font-size: 12px;
    color: var(--muted);
    border: 1px solid var(--border);
    border-radius: 5px;
    padding: 1px 6px;
    pointer-events: none;
  }}
  .sort-select {{
    padding: 11px 14px;
    border-radius: 12px;
    border: 1px solid var(--border);
    background: var(--surface);
    color: var(--text);
    font-size: 14px;
    cursor: pointer;
    outline: none;
  }}
  .categories {{
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
    margin-bottom: 22px;
  }}
  .cat-btn {{
    border: 1px solid var(--border);
    background: var(--surface);
    color: var(--text-secondary);
    padding: 6px 14px;
    border-radius: 999px;
    font-size: 13.5px;
    cursor: pointer;
    transition: all 0.15s ease;
  }}
  .cat-btn:hover {{
    border-color: var(--primary);
    color: var(--primary);
  }}
  .cat-btn.active {{
    background: var(--primary);
    border-color: var(--primary);
    color: #ffffff;
  }}
  .grid {{
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(310px, 1fr));
    gap: 16px;
  }}
  .card {{
    display: flex;
    flex-direction: column;
    text-decoration: none;
    color: inherit;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 16px;
    padding: 20px 22px;
    box-shadow: var(--shadow);
    transition: transform 0.18s ease, box-shadow 0.18s ease, border-color 0.18s ease;
  }}
  .card:hover {{
    transform: translateY(-3px);
    box-shadow: var(--shadow-hover);
    border-color: var(--primary);
  }}
  .card-top {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    margin-bottom: 10px;
    flex-wrap: wrap;
  }}
  .cat-badge {{
    display: inline-block;
    background: var(--primary-soft);
    color: var(--primary);
    font-size: 12px;
    font-weight: 600;
    padding: 3px 10px;
    border-radius: 999px;
  }}
  .interactive-badge {{
    display: inline-block;
    background: var(--interactive-bg);
    color: var(--interactive-text);
    font-size: 11.5px;
    font-weight: 600;
    padding: 2px 9px;
    border-radius: 999px;
  }}
  .card h2 {{
    margin: 0 0 8px;
    font-size: 17.5px;
    line-height: 1.4;
    color: var(--text);
  }}
  .card-summary {{
    margin: 0 0 14px;
    font-size: 13.5px;
    color: var(--text-secondary);
    flex: 1;
    display: -webkit-box;
    -webkit-line-clamp: 3;
    -webkit-box-orient: vertical;
    overflow: hidden;
  }}
  .tags {{
    display: flex;
    gap: 6px;
    flex-wrap: wrap;
    margin-bottom: 12px;
  }}
  .tag {{
    background: var(--badge-bg);
    color: var(--badge-text);
    font-size: 11.5px;
    padding: 2px 8px;
    border-radius: 6px;
  }}
  .card-meta {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
    font-size: 12.5px;
    color: var(--muted);
    border-top: 1px solid var(--border);
    padding-top: 11px;
  }}
  .empty {{
    text-align: center;
    padding: 56px 20px;
    color: var(--muted);
    background: var(--surface);
    border: 1px dashed var(--border);
    border-radius: 16px;
  }}
  footer {{
    margin-top: 40px;
    text-align: center;
    font-size: 12.5px;
    color: var(--muted);
  }}
  @media (max-width: 640px) {{
    .hero {{ padding: 22px 20px; }}
    .hero h1 {{ font-size: 22px; }}
    .grid {{ grid-template-columns: 1fr; }}
  }}
</style>
</head>
<body>
<div class="wrap">
  <header class="hero">
    <div>
      <h1>{title_escaped}</h1>
      <p>{subtitle_escaped}</p>
    </div>
    <div class="hero-actions">
      <span class="stat-pill" id="countPill">0 篇笔记</span>
      <button class="theme-btn" id="themeToggle" type="button">深色模式</button>
    </div>
  </header>

  <div class="toolbar">
    <div class="search-box">
      <input id="searchInput" type="search" placeholder="搜索标题、摘要、分类或标签..." autocomplete="off" />
      <span class="search-hint">/</span>
    </div>
    <select id="sortSelect" class="sort-select" aria-label="排序方式">
      <option value="newest">最新更新</option>
      <option value="oldest">最早更新</option>
      <option value="title">标题 A-Z</option>
    </select>
  </div>

  <div class="categories" id="categoryBar"></div>
  <main id="notesGrid" class="grid"></main>
  <div id="emptyState" class="empty" style="display:none;">没有找到匹配的笔记，换个关键词或分类试试。</div>

  <footer>最近索引生成：{generated_at} · 由 scripts/build_index.py 自动构建</footer>
</div>

<script>
const NOTES = {notes_json_embedded};

const state = {{
  query: "",
  category: "全部",
  sort: "newest"
}};

const searchInput = document.getElementById("searchInput");
const sortSelect = document.getElementById("sortSelect");
const categoryBar = document.getElementById("categoryBar");
const notesGrid = document.getElementById("notesGrid");
const emptyState = document.getElementById("emptyState");
const countPill = document.getElementById("countPill");
const themeToggle = document.getElementById("themeToggle");

function escapeHtml(str) {{
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}}

function applyTheme(theme) {{
  document.documentElement.setAttribute("data-theme", theme);
  themeToggle.textContent = theme === "dark" ? "浅色模式" : "深色模式";
  try {{ localStorage.setItem("notes-theme", theme); }} catch (_) {{}}
}}

(function initTheme() {{
  let saved = null;
  try {{ saved = localStorage.getItem("notes-theme"); }} catch (_) {{}}
  if (saved === "dark" || saved === "light") {{
    applyTheme(saved);
  }} else if (window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches) {{
    applyTheme("dark");
  }}
}})();

themeToggle.addEventListener("click", () => {{
  const current = document.documentElement.getAttribute("data-theme");
  applyTheme(current === "dark" ? "light" : "dark");
}});

function renderCategories() {{
  const counts = new Map();
  counts.set("全部", NOTES.length);
  for (const n of NOTES) {{
    counts.set(n.category, (counts.get(n.category) || 0) + 1);
  }}
  categoryBar.innerHTML = "";
  for (const [cat, count] of counts.entries()) {{
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "cat-btn" + (state.category === cat ? " active" : "");
    btn.textContent = `${{cat}} (${{count}})`;
    btn.addEventListener("click", () => {{
      state.category = cat;
      renderCategories();
      renderNotes();
    }});
    categoryBar.appendChild(btn);
  }}
}}

function renderNotes() {{
  const q = state.query.trim().toLowerCase();
  let list = NOTES.filter(n => {{
    if (state.category !== "全部" && n.category !== state.category) return false;
    if (!q) return true;
    const hay = [n.title, n.summary, n.category, n.filename, ...(n.tags || [])].join(" ").toLowerCase();
    return hay.includes(q);
  }});

  if (state.sort === "newest") {{
    list.sort((a, b) => b.sort_ts - a.sort_ts || a.title.localeCompare(b.title, "zh-CN"));
  }} else if (state.sort === "oldest") {{
    list.sort((a, b) => a.sort_ts - b.sort_ts || a.title.localeCompare(b.title, "zh-CN"));
  }} else {{
    list.sort((a, b) => a.title.localeCompare(b.title, "zh-CN"));
  }}

  countPill.textContent = `共 ${{list.length}} / ${{NOTES.length}} 篇`;

  if (list.length === 0) {{
    notesGrid.innerHTML = "";
    emptyState.style.display = "block";
    return;
  }}

  emptyState.style.display = "none";
  notesGrid.innerHTML = list.map(n => {{
    const tagsHtml = (n.tags && n.tags.length)
      ? `<div class="tags">${{n.tags.map(t => `<span class="tag">#${{escapeHtml(t)}}</span>`).join("")}}</div>`
      : "";
    const interactiveHtml = n.interactive
      ? `<span class="interactive-badge">交互图表</span>`
      : "";
    return `
      <a class="card" href="${{n.href}}">
        <div class="card-top">
          <span class="cat-badge">${{escapeHtml(n.category)}}</span>
          ${{interactiveHtml}}
        </div>
        <h2>${{escapeHtml(n.title)}}</h2>
        <p class="card-summary">${{escapeHtml(n.summary || "点击查看完整 HTML 笔记")}}</p>
        ${{tagsHtml}}
        <div class="card-meta">
          <span>${{escapeHtml(n.date)}} · 约 ${{n.read_minutes}} 分钟</span>
          <span>${{escapeHtml(n.size_label)}}</span>
        </div>
      </a>
    `;
  }}).join("");
}}

searchInput.addEventListener("input", (e) => {{
  state.query = e.target.value;
  renderNotes();
}});

sortSelect.addEventListener("change", (e) => {{
  state.sort = e.target.value;
  renderNotes();
}});

document.addEventListener("keydown", (e) => {{
  if (e.key === "/" && document.activeElement !== searchInput) {{
    e.preventDefault();
    searchInput.focus();
  }}
}});

renderCategories();
renderNotes();
</script>
</body>
</html>
"""


def main() -> int:
    notes = collect_notes()
    NOTES_JSON.write_text(
        json.dumps(notes, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    INDEX_HTML.write_text(render_index_html(notes), encoding="utf-8")
    print(f"Indexed {len(notes)} HTML note(s) -> {INDEX_HTML.name} & {NOTES_JSON.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
