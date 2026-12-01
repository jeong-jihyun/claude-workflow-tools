#!/usr/bin/env python3
"""설계 산출물 패키지 도구.

마크다운 4개 + 프로토타입 HTML → 통일된 서식의 docx 4종 + 미리보기 PNG + 영문 zip.
Claude는 docx 코드를 매번 새로 쓰지 않고 마크다운만 쓰면 된다 (토큰 절약).

사용:
  python design_pack.py --src 작업폴더 --prj PRJ-0025 --name "노쇼 방지 예약 알림" \
      --ver v2.0 --zip noshow-zero-mobile-design_v2.0.zip

작업폴더 안에 있어야 하는 파일:
  ui.md, features.md, api.md, design-system.md, prototype.html
출력은 결과 요약만 찍는다.
"""
import argparse, datetime, os, shutil, subprocess, sys, tempfile, zipfile
from pathlib import Path

DOCS = [  # (입력 md, 출력 이름 조각, 문서 제목)
    ("ui.md", "UI-설계서", "UI 설계서"),
    ("features.md", "기능정의서", "기능정의서"),
    ("api.md", "API-설계서", "API 설계서"),
    ("design-system.md", "디자인-시스템", "디자인 시스템"),
]
FONT = "Malgun Gothic"


def make_reference(path: Path):
    """pandoc 기본 서식에 한글 글꼴·색만 입힌 reference.docx."""
    subprocess.run(["pandoc", "-o", str(path), "--print-default-data-file", "reference.docx"], check=True)
    from docx import Document
    from docx.shared import Pt, RGBColor
    from docx.oxml.ns import qn
    d = Document(str(path))
    for st in d.styles:
        try:
            f = st.font
        except AttributeError:
            continue
        f.name = FONT
        rpr = st.element.get_or_add_rPr()
        fonts = rpr.find(qn("w:rFonts"))
        if fonts is None:
            fonts = rpr.makeelement(qn("w:rFonts"), {})
            rpr.append(fonts)
        fonts.set(qn("w:eastAsia"), FONT)
    d.styles["Normal"].font.size = Pt(10.5)
    for name, size in (("Title", 24), ("Heading 1", 16), ("Heading 2", 13), ("Heading 3", 11.5)):
        s = next((x for x in d.styles if x.name.lower() == name.lower()), None)
        if s is not None:
            s.font.size = Pt(size)
            s.font.bold = True
            s.font.color.rgb = RGBColor(0x2B, 0x2B, 0x52)
    d.save(str(path))


def md_to_docx(md: Path, out: Path, title: str, prj: str, name: str, ver: str, ref: Path):
    today = datetime.date.today().isoformat()
    head = (f"---\ntitle: \"{title}\"\nsubtitle: \"{prj} · {name}\"\n"
            f"date: \"{ver} · {today}\"\nlang: ko-KR\n---\n\n")
    body = md.read_text(encoding="utf-8")
    if body.startswith("---"):  # 사용자가 front matter를 넣었으면 그대로 사용
        head = ""
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as t:
        t.write(head + body)
    subprocess.run(["pandoc", t.name, "-o", str(out), "--reference-doc", str(ref)], check=True)
    os.unlink(t.name)
    from docx import Document
    d = Document(str(out))
    for tb in d.tables:  # 표 테두리
        tbl = tb._tbl
        from docx.oxml import parse_xml
        from docx.oxml.ns import nsdecls
        borders = parse_xml(f'<w:tblBorders {nsdecls("w")}>' + "".join(
            f'<w:{b} w:val="single" w:sz="4" w:color="BFBFD9"/>' for b in
            ("top", "left", "bottom", "right", "insideH", "insideV")) + "</w:tblBorders>")
        tbl.tblPr.append(borders)
        for c in tb.rows[0].cells:  # 머리 줄 배경색
            c._tc.get_or_add_tcPr().append(parse_xml(
                f'<w:shd {nsdecls("w")} w:val="clear" w:color="auto" w:fill="E9E8F7"/>'))
    d.save(str(out))
    return len(d.tables), sum(1 for p in d.paragraphs if p.style.name.lower().startswith("heading"))


def screenshot(html: Path, out: Path, shots: int):
    """프로토타입 첫 화면 + 하단 탭을 차례로 눌러 찍은 화면을 한 장으로 합친다."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return "playwright 없음 → 미리보기 PNG 생략"
    from PIL import Image
    imgs, tmp = [], Path(tempfile.mkdtemp())
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=1)
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(html.resolve().as_uri())
        pg.wait_for_timeout(600)
        f = tmp / "0.png"; pg.screenshot(path=str(f)); imgs.append(f)
        sel = "nav button, nav a, [role=tab], .tabbar button, .tab-bar button, .bottom-nav button, .tabbar a, .tabs button, [data-tab]"
        tabs = [t for t in pg.query_selector_all(sel) if t.is_visible()]
        box = lambda t: (t.bounding_box() or {}).get("y", 0)
        bottom = [t for t in tabs if box(t) > 844 * 0.8] or tabs   # 하단 탭 우선
        for i, t in enumerate(bottom[1:shots]):
            try:
                t.click(timeout=1500); pg.wait_for_timeout(400)
                f = tmp / f"{i+1}.png"; pg.screenshot(path=str(f)); imgs.append(f)
            except Exception:
                pass
        b.close()
    ims = [Image.open(i) for i in imgs]
    gap = 24
    W = sum(i.width for i in ims) + gap * (len(ims) + 1)
    H = max(i.height for i in ims) + gap * 2
    sheet = Image.new("RGB", (W, H), (240, 241, 247))
    x = gap
    for im in ims:
        sheet.paste(im, (x, gap)); x += im.width + gap
    sheet.save(out)
    shutil.rmtree(tmp)
    msg = f"{len(ims)}개 화면 (탭 {len(tabs)}개 찾음)"
    if errors:
        msg += f" · 스크립트 오류 {len(errors)}건: {errors[0][:80]}"
    return msg


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--src", required=True)
    a.add_argument("--prj", required=True)
    a.add_argument("--name", required=True)
    a.add_argument("--ver", default="v1.0")
    a.add_argument("--zip", required=True, help="영문 zip 파일 이름")
    a.add_argument("--out", default=None)
    a.add_argument("--shots", type=int, default=5)
    o = a.parse_args()
    if not o.zip.isascii():
        sys.exit("zip 이름은 영문이어야 합니다")
    src = Path(o.src); out = Path(o.out or src / "dist"); out.mkdir(parents=True, exist_ok=True)
    ref = out / "_reference.docx"; make_reference(ref)
    lines, files = [], []
    for md, part, title in DOCS:
        p = src / md
        if not p.exists():
            lines.append(f"- 없음: {md}"); continue
        dst = out / f"{o.prj}_{part}_{o.ver}.docx"
        nt, nh = md_to_docx(p, dst, title, o.prj, o.name, o.ver, ref)
        files.append(dst); lines.append(f"- {dst.name}: 제목 {nh}개, 표 {nt}개, {dst.stat().st_size//1024}KB")
    ref.unlink()
    html = src / "prototype.html"
    if html.exists():
        hdst = out / f"{o.prj}_모바일_인터랙티브_프로토타입_디자인_시안용.html"
        shutil.copy(html, hdst); files.append(hdst)
        png = out / f"{o.prj}_모바일_UI_미리보기.png"
        lines.append(f"- 미리보기: {screenshot(hdst, png, o.shots)}")
        if png.exists():
            files.append(png)
    else:
        lines.append("- 없음: prototype.html")
    readme = out / f"README_{o.prj}.txt"
    readme.write_text(f"{o.prj} {o.name} 산출물 {o.ver}\n" + "\n".join(f"- {f.name}" for f in files) + "\n", encoding="utf-8")
    files.append(readme)
    z = out / o.zip
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in files:
            zf.write(f, f.name)
    print("\n".join(lines))
    print(f"ZIP: {z} ({len(files)}개 파일, {z.stat().st_size//1024}KB)")


if __name__ == "__main__":
    main()
