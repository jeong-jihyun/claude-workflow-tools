#!/usr/bin/env python3
"""docs 폴더 요약 도구.

저장소 docs/ 의 docx·md·html을 한 번만 읽어 '짧은 요약본'(docs_digest.md)을 만든다.
10단계 개발 중 매 단계마다 큰 docx를 통째로 다시 읽지 않고 이 요약본만 보면 된다 (토큰 절약).
원본 파일이 바뀌지 않았으면 다시 만들지 않는다 (캐시).

사용:  python docs_digest.py --docs 저장소/docs [--out 저장소/.claude/docs_digest.md]
"""
import argparse, hashlib, re, subprocess, sys
from pathlib import Path

KEEP = re.compile(r"^(#{1,3} |\s*[-*] |\|)|\b(F-\d{3}|S-\d{2,3}|SCR-|GET|POST|PUT|PATCH|DELETE)\b|#[0-9A-Fa-f]{6}\b")


def to_md(p: Path) -> str:
    if p.suffix.lower() in (".md", ".txt"):
        return p.read_text(encoding="utf-8", errors="ignore")
    if p.suffix.lower() == ".docx":
        r = subprocess.run(["pandoc", str(p), "-t", "gfm", "--wrap=none"], capture_output=True, text=True)
        return r.stdout
    if p.suffix.lower() == ".html":
        t = p.read_text(encoding="utf-8", errors="ignore")
        titles = re.findall(r"<(?:h1|h2|h3)[^>]*>(.*?)</", t, re.S)
        tabs = re.findall(r"data-(?:tab|screen|go|nav)=[\"']([^\"']+)", t)
        colors = sorted(set(re.findall(r"--[\w-]+:\s*#[0-9A-Fa-f]{3,6}", t)))[:20]
        return ("# 화면 제목\n" + "\n".join(f"- {re.sub('<[^>]+>', '', x).strip()}" for x in titles[:60]) +
                "\n# 이동 대상\n- " + ", ".join(sorted(set(tabs))[:60]) +
                "\n# 색 변수\n" + "\n".join(f"- {c}" for c in colors))
    return ""


def squeeze(md: str, limit: int) -> str:
    out = []
    for line in md.splitlines():
        s = line.rstrip()
        if not s or set(s) <= set("|-: "):
            continue
        if KEEP.search(s):
            out.append(s[:220])
    text = "\n".join(out)
    return text if len(text) <= limit else text[:limit] + "\n…(잘림)"


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--docs", required=True)
    a.add_argument("--out")
    a.add_argument("--per-file", type=int, default=6000, help="파일당 최대 글자 수")
    o = a.parse_args()
    docs = Path(o.docs)
    out = Path(o.out) if o.out else docs.parent / ".claude" / "docs_digest.md"
    files = sorted(p for p in docs.rglob("*") if p.suffix.lower() in (".docx", ".md", ".txt", ".html"))
    if not files:
        sys.exit(f"docs 파일 없음: {docs}")
    h = hashlib.sha1(b"".join(p.read_bytes() for p in files)).hexdigest()[:12]
    if out.exists() and f"hash:{h}" in out.read_text(encoding="utf-8")[:200]:
        print(f"변경 없음 → 기존 요약 사용: {out} ({out.stat().st_size//1024}KB)")
        return
    parts = [f"<!-- hash:{h} -->\n# docs 요약 (원본 {len(files)}개)\n"]
    other = [p.name for p in docs.rglob("*") if p.is_file() and p not in files]
    for p in files:
        body = squeeze(to_md(p), o.per_file)
        parts.append(f"\n## 📄 {p.relative_to(docs)}\n{body}\n")
    if other:
        parts.append("\n## 그 밖의 파일 (시안 이미지 등 — 화면 작업 전에 직접 열어 볼 것)\n" + "\n".join(f"- {x}" for x in other))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(parts), encoding="utf-8")
    raw = sum(p.stat().st_size for p in files)
    print(f"요약 생성: {out} ({out.stat().st_size//1024}KB, 원본 {raw//1024}KB, 파일 {len(files)}개)")
    if other:
        print("직접 볼 파일: " + ", ".join(other))


if __name__ == "__main__":
    main()
