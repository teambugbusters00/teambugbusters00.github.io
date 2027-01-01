"""Build the public portfolio from the user's public GitHub README.
Only recognized public project rows and published CV buttons are synced.
If the format or upstream fetch fails, fail closed and retain the live site.
"""
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError
from html import escape
import os, re, json, hashlib, shutil

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "_site"
RAW = "https://raw.githubusercontent.com/teambugbusters00/Teambugbusters00/main/"
SITE = "https://teambugbusters00.github.io/"
PUBLIC_FILES = ("index.html", "portrait.svg", "robots.txt", "sitemap.xml",
                "google8f51ccfdc349b1bd.html", ".nojekyll", "llms.txt")

def fetch(url, max_bytes=2_000_000):
    with urlopen(Request(url, headers={"User-Agent":"Vijay-Portfolio-Sync/1.0"}), timeout=20) as res:
        data = res.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError("Upstream asset too large")
    return data

def md_inline(s):
    safe = escape(s)
    safe = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", safe)
    return re.sub(r"\[([^\]]+)\]\((https://[^)\s]+)\)",
                  lambda m: f'<a href="{m[2]}">{m[1]} ↗</a>', safe)

def replace_marker(doc, name, value):
    pattern = rf"(<!-- SYNC:{name}:START -->).*?(<!-- SYNC:{name}:END -->)"
    doc, n = re.subn(pattern, lambda m: m[1] + value + m[2], doc, flags=re.S)
    if n != 1:
        raise ValueError(f"Expected exactly one {name} marker; found {n}")
    return doc

def project_rows(readme):
    rows = []
    for line in readme.splitlines():
        m = re.fullmatch(r"\| \[\*\*(.*?)\*\*\]\((https://github\.com/teambugbusters00/[^)\s]+)\)\s*(.*?)\s*\|\s*(.*?)\s*\|", line)
        if m:
            name, url, tag, body = m.groups()
            rows.append((name, url, tag.removeprefix("· ").strip(), body))
    if not rows or len(rows) > 250:
        raise ValueError("Invalid project rows; will not replace the live portfolio")
    if len({row[1] for row in rows}) != len(rows):
        raise ValueError("Duplicate project links")
    return rows

def cv_links(readme):
    result = {}
    for label, url in re.findall(r'<a href="(https://drive\.google\.com/file/d/[A-Za-z0-9_-]+/view[^"]*)"><img src="\./assets/(research|sde)-cv-button\.svg"', readme):
        result[url] = label
    if set(result) != {"research", "sde"}:
        raise ValueError("Both direct public CV links must remain present")
    return result

def build(readme, portrait):
    if not portrait.startswith(b"<svg") or b"data:image/jpeg;base64," not in portrait:
        raise ValueError("Unexpected portrait asset")
    rows = project_rows(readme)
    cvs = cv_links(readme)
    OUT.mkdir(exist_ok=True)
    for name in PUBLIC_FILES:
        shutil.copyfile(ROOT / name, OUT / name)
    doc = (ROOT / "index.html").read_text()
    cards = []
    for n, (name, url, tag, body) in enumerate(rows, 1):
        tag_html = f'<p class="tag">{escape(tag)}</p>' if tag else ""
        cards.append(f'<article class="card"><div class="number">{n:02d} / RESEARCH</div>'
                     f'<h3><a href="{escape(url)}">{escape(name)} <span aria-hidden="true">↗</span></a></h3>'
                     f'{tag_html}<p>{md_inline(body)}</p><a class="repo" href="{escape(url)}">Explore repository →</a></article>')
    doc = replace_marker(doc, "PROJECTS", "\n".join(cards))
    doc = replace_marker(doc, "COUNT", f"{len(rows)} research projects")
    doc = replace_marker(doc, "CV", f'<a class="btn primary" href="{escape(cvs["research"])}">Research CV ↗</a>'
                         f'<a class="btn" href="{escape(cvs["sde"])}">SDE CV ↗</a>'
                         '<a class="btn" href="https://github.com/teambugbusters00">GitHub ↗</a>')
    (OUT / "index.html").write_text(doc)
    (OUT / "portrait.svg").write_bytes(portrait)
    refs = "# Vijay Ramdev — open-source research portfolio\n\n> Public benchmark evidence and software engineering. Results are scoped to their evaluations.\n\n"
    refs += "## Profiles and CVs\n- [Instagram](https://www.instagram.com/unknoww.n.n/)\n- [Portfolio](" + SITE + ")\n- [GitHub](https://github.com/teambugbusters00)\n"
    refs += f'- [Research CV]({cvs["research"]})\n- [SDE CV]({cvs["sde"]})\n\n## Research repositories\n'
    refs += "\n".join(f"- [{name}]({url}): {body.replace('**','')}" for name,url,tag,body in rows) + "\n"
    (OUT / "llms.txt").write_text(refs)
    digest = hashlib.sha256()
    for p in sorted(OUT.iterdir()):
        if p.name != "profile-version.json":
            digest.update(p.name.encode()); digest.update(p.read_bytes())
    version = digest.hexdigest()
    (OUT / "profile-version.json").write_text(json.dumps({"sha256": version}) + "\n")
    return version, len(rows)

if __name__ == "__main__":
    readme = fetch(RAW + "README.md").decode("utf-8")
    portrait = fetch(RAW + "assets/profile-framed.svg")
    version, count = build(readme, portrait)
    changed = True
    if os.environ.get("GITHUB_EVENT_NAME") == "schedule":
        try:
            changed = json.loads(fetch(SITE + "profile-version.json")).get("sha256") != version
        except (URLError, HTTPError, ValueError):
            changed = True
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a") as f:
            f.write(f"changed={str(changed).lower()}\n")
    print(f"Validated {count} research projects, both CVs, portrait, sitemap and verification file. Changed: {changed}")
