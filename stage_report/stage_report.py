#!/usr/bin/env python3
"""단계 마감 보고 도구.

한 번 실행으로: 시험(빌드·테스트) 실행 → 바뀐 파일 요약 → 블로그 글 파일 작성 → 보고용 요약 출력.
push·배포는 하지 않는다 (사용자 확인 뒤 Claude가 진행).

사용:
  python stage_report.py --repo 저장소 --stage 3 --title "3단계: 문장표" \
     --done "CSV 가져오기" --done "직접 입력" --check "폰에서 CSV 올리기" \
     --url https://앱.vercel.app [--blog 블로그저장소] [--slug lingobook-step3] [--no-test]
"""
import argparse, datetime, json, os, re, subprocess
from pathlib import Path
from zoneinfo import ZoneInfo


def sh(cmd, cwd, timeout=600):
    try:
        r = subprocess.run(cmd, cwd=cwd, shell=True, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout + r.stderr)
    except subprocess.TimeoutExpired:
        return 124, "시간 초과"


def find_tests(repo: Path):
    """저장소 안의 package.json·pytest 를 찾아 (이름, 폴더, 명령) 목록을 만든다."""
    jobs = []
    for pj in [p for p in repo.rglob("package.json") if "node_modules" not in p.parts][:6]:
        s = json.loads(pj.read_text(encoding="utf-8")).get("scripts", {})
        for k in ("test", "build"):
            if k in s and "no test specified" not in s[k]:
                jobs.append((f"{pj.parent.relative_to(repo) or '.'} npm {k}", pj.parent, f"npm run {k} --silent"))
    if any(repo.rglob("test_*.py")):
        jobs.append(("pytest", repo, "python -m pytest -q"))
    return jobs


def last_line(text):
    lines = [l for l in text.strip().splitlines() if l.strip()]
    hit = [l for l in lines if re.search(r"passed|failed|Tests?:|✓|error|built in", l, re.I)]
    return (hit or lines or ["(출력 없음)"])[-1][:120]


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--repo", default=".")
    a.add_argument("--stage", required=True)
    a.add_argument("--title", required=True)
    a.add_argument("--done", action="append", default=[], help="이번에 된 것 (여러 번)")
    a.add_argument("--check", action="append", default=[], help="폰·실제 환경에서 사용자가 확인할 것")
    a.add_argument("--url", default="", help="배포 주소")
    a.add_argument("--blog", default="", help="블로그 저장소 경로 (주면 _posts에 글 작성)")
    a.add_argument("--slug", default="")
    a.add_argument("--base", default="origin/HEAD", help="비교 기준 (기본: 원격 최신)")
    a.add_argument("--no-test", action="store_true")
    o = a.parse_args()
    repo = Path(o.repo).resolve()
    name = repo.name
    remote = sh("git config --get remote.origin.url", repo)[1].strip()
    gh = re.sub(r"(\.git)?$", "", re.sub(r"^git@github.com:", "https://github.com/", remote))
    gh = re.sub(r"https://[^@/]+@", "https://", gh)
    if gh:
        name = gh.rstrip("/").split("/")[-1]

    # 1) 시험
    results = []
    if not o.no_test:
        for label, cwd, cmd in find_tests(repo):
            if "npm" in cmd and not (cwd / "node_modules").exists():
                sh("npm install --silent --no-audit --no-fund", cwd)
            if cmd.startswith("python -m pytest"):
                for req in [repo / "requirements.txt", *repo.glob("*/requirements.txt")]:
                    if req.exists():
                        sh(f"python -m pip install -q -r {req} --break-system-packages || python -m pip install -q -r {req}", repo)
            code, out = sh(cmd, cwd)
            results.append((label, "통과" if code == 0 else f"실패({code})", last_line(out)))

    # 2) 바뀐 내용 (커밋 안 한 것 포함)
    base = o.base if sh(f"git rev-parse {o.base}", repo)[0] == 0 else "HEAD~1"
    stat = sh(f"git diff --stat {base}", repo)[1].strip().splitlines()
    summary = stat[-1].strip() if stat else "변경 없음"
    changed = [l.split("|")[0].strip() for l in stat[:-1]][:15]
    untracked = sh("git ls-files --others --exclude-standard", repo)[1].split()
    head = sh("git rev-parse --short HEAD", repo)[1].strip()

    # 3) 블로그 글
    blog_url = ""
    if o.blog:
        now = datetime.datetime.now(ZoneInfo("Asia/Seoul"))
        slug = o.slug or f"{name}-step{o.stage}"
        post = Path(o.blog) / "_posts" / f"{now:%Y-%m-%d}-{slug}.md"
        rows = "\n".join(f"| {l} | {r} |" for l, r, _ in results) or "| (시험 생략) | - |"
        post.write_text(
            f"---\ntitle: \"{name} {o.title}\"\nlayout: post\ndate: {now:%Y-%m-%d %H:%M:%S} +0900\n---\n\n"
            f"| 저장소 | 단계 |\n|---|---|\n| [{name}]({gh}) | {o.stage}단계 |\n\n"
            "## 새로 된 것\n\n" + "\n".join(f"- {d}" for d in o.done or ["(작성 필요)"]) +
            f"\n\n## 확인한 것\n\n| 시험 | 결과 |\n|---|---|\n{rows}\n" +
            (f"\n- 써 보기: [{o.url}]({o.url})\n" if o.url else "") +
            ("\n## 사람이 확인할 것\n\n" + "\n".join(f"- {c}" for c in o.check) + "\n" if o.check else ""),
            encoding="utf-8")
        blog_url = f"https://jeong-jihyun.github.io/{slug}/"

    # 4) 보고 요약 (이것만 출력 → 토큰 절약)
    print(f"## {o.stage}단계 마감 · {name} ({head})")
    print(f"- 바뀐 파일: {summary}" + (f", 새 파일 {len(untracked)}개" if untracked else ""))
    for c in changed:
        print(f"  - {c}")
    print("- 시험:")
    for l, r, s in results or [("(없음)", "-", "")]:
        print(f"  - {l}: {r} — {s}")
    if o.url:
        print(f"- 배포 주소: {o.url}")
    if blog_url:
        print(f"- 블로그 글 파일: {post.name} → 올리면 {blog_url}")
    if o.check:
        print("- 폰에서 확인할 것: " + " / ".join(o.check))
    print("- 다음: push 전 위 내용을 사용자에게 보여 주고 확인받기")


if __name__ == "__main__":
    main()
