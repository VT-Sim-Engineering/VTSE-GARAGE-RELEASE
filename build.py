import json
import os
import urllib.request
from datetime import datetime
from html import escape
from pathlib import Path

REPO = "VT-Sim-Engineering/VTSE-GARAGE-RELEASE"
SITE = "https://garage.vtseracing.com"
ITEMS = [
    ("garage-v", "garage", "VTSE Garage", "VTSE Garage"),
    ("dfu-driver-v", "dfu-driver", "VTSE Garage", "STM32 DFU Driver"),
    ("bbox-fw-v", "bbox-fw", "Button Box", "Firmware"),
    ("esx-config-v", "esx-config", "ES/ESX Mod", "SimHub Config"),
]
PAGES = {
    "garage-appinstaller": "",
    "test-garage-appinstaller": "test/",
}


def get(url, accept):
    headers = {"Accept": accept, "User-Agent": "vtse-garage-build"}
    if os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers)) as r:
        return r.read()


def releases():
    out, page = [], 1
    while True:
        url = f"https://api.github.com/repos/{REPO}/releases?per_page=100&page={page}"
        batch = json.loads(get(url, "application/vnd.github.html+json"))
        if not batch:
            return out
        out += batch
        page += 1


def block(name, html, attrs=None):
    a = " " + json.dumps(attrs, separators=(",", ":")) if attrs else ""
    return f"<!-- wp:{name}{a} -->\n{html}\n<!-- /wp:{name} -->"


def heading(text, level):
    attrs = {"level": level} if level != 2 else None
    return block("heading", f'<h{level} class="wp-block-heading">{escape(text, False)}</h{level}>', attrs)


def para(html, small=False):
    if small:
        return block("paragraph", f'<p class="has-small-font-size">{html}</p>', {"fontSize": "small"})
    return block("paragraph", f"<p>{html}</p>")


def buttons(links):
    inner = "\n\n".join(
        block("button", f'<div class="wp-block-button"><a class="wp-block-button__link wp-element-button" href="{escape(url)}">{escape(text, False)}</a></div>')
        for text, url in links
    )
    return block("buttons", f'<div class="wp-block-buttons">{inner}</div>')


def details(summary, inner):
    return block("details", f'<details class="wp-block-details"><summary>{escape(summary, False)}</summary>{inner}</details>')


def indent(blocks):
    inner = "\n\n".join(blocks)
    attrs = {"style": {"spacing": {"padding": {"left": "1.5rem"}}, "border": {"left": {"color": "#cccccc", "style": "solid", "width": "2px"}}}, "layout": {"type": "default"}}
    style = "border-left-color:#cccccc;border-left-style:solid;border-left-width:2px;padding-left:1.5rem"
    return block("group", f'<div class="wp-block-group" style="{style}">{inner}</div>', attrs)


def version(rel, prefix):
    return "v" + rel["tag_name"][len(prefix):]


def date(rel):
    d = datetime.fromisoformat(rel["published_at"].replace("Z", "+00:00"))
    return f"{d.day} {d:%B %Y}"


def stamp(rel, prefix, slug, label=""):
    v = escape(version(rel, prefix))
    url = escape(f"{SITE}/release-notes/{slug}.html#{v}")
    return f'{label}{v} · {date(rel)} · <a href="{url}" target="_blank" rel="noreferrer noopener">Release notes</a>'


def size(n):
    return f"{n / 1048576:.1f} MB" if n >= 1048576 else f"{max(1, round(n / 1024))} KB"


def asset_buttons(rel, label):
    assets = rel["assets"]
    return buttons(
        [(f"{label} ({size(a['size'])})" if len(assets) == 1 else f"{label} {a['name']} ({size(a['size'])})", a["browser_download_url"]) for a in assets]
    )


def split(rels):
    stable = next((r for r in rels if not r["prerelease"]), None)
    beta = next((r for r in rels if r["prerelease"]), None)
    if stable and beta and beta["published_at"] <= stable["published_at"]:
        beta = None
    return stable, beta


def garage(rels, prefix, slug):
    stable, beta = split(rels)
    main = stable or beta
    out = [para(stamp(main, prefix, slug))]
    links = [("Download VTSE Garage", f"{SITE}/Garage.appinstaller")] if stable else []
    if beta:
        links.append(("Beta" if stable else "Download VTSE Garage Beta", f"{SITE}/Garage-beta.appinstaller"))
    out.append(buttons(links))
    if beta and stable:
        out.append(para(stamp(beta, prefix, slug, "Beta: "), small=True))
    out.append(para("Some school or work-managed PCs block installing apps from outside the Microsoft Store."))
    tpn = next((a for a in main["assets"] if a["name"] == "THIRD-PARTY-NOTICES.md"), None)
    if tpn:
        out.append(para(f'<a href="{escape(tpn["browser_download_url"])}">Licences</a>', small=True))
    return out


def item(rels, prefix, slug):
    stable, beta = split(rels)
    main = stable or beta
    out = [para(stamp(main, prefix, slug))]
    out.append(asset_buttons(main, "Download" if stable else "Beta"))
    if beta and stable:
        out.append(para(stamp(beta, prefix, slug, "Beta: ")))
        out.append(asset_buttons(beta, "Beta"))
    older = [r for r in rels if not r["prerelease"] and r is not stable]
    if older:
        rows = "\n\n".join(
            para(f"{escape(version(r, prefix))} · {date(r)} · " + ", ".join(f'<a href="{escape(a["browser_download_url"])}">{escape(a["name"])}</a> ({size(a["size"])})' for a in r["assets"]))
            for r in older
        )
        out.append(details("Previous versions", rows))
    return out


def groups(rels):
    for prefix, slug, sec, name in ITEMS:
        mine = sorted((r for r in rels if r["tag_name"].startswith(prefix)), key=lambda r: r["published_at"], reverse=True)
        if mine:
            yield prefix, slug, sec, name, mine


def downloads(rels):
    blocks, section = [], None
    for prefix, slug, sec, name, mine in groups(rels):
        if sec != section:
            if section:
                blocks.append(block("separator", '<hr class="wp-block-separator has-alpha-channel-opacity is-style-wide"/>', {"className": "is-style-wide"}))
            blocks.append(heading(sec, 2))
            section = sec
        body = garage(mine, prefix, slug) if prefix == "garage-v" else item(mine, prefix, slug)
        if name != sec:
            body = [indent([heading(name, 3)] + body)]
        blocks += body
    return "\n\n".join(blocks) + "\n"


STYLE = """body{margin:0;background:#fff;color:#000;font:400 1.05rem/1.6 Inter,system-ui,sans-serif}
header,main{max-width:760px;margin:0 auto;padding:24px 20px}
header{padding-bottom:0}
h1,h2{font-weight:600;line-height:1.2}
h1{font-size:2.5rem;margin:16px 0 8px}
h2{font-size:1.5rem;border-top:1px solid #e0e0e0;padding-top:24px}
h2 small{color:#636363;font-size:.9rem;font-weight:400;margin-left:8px}
a{color:#000}
.beta{display:inline-block;background:#000;color:#fff;font-size:.75rem;padding:2px 8px;border-radius:4px;vertical-align:middle}
pre{overflow:auto;background:#f5f5f5;padding:12px}
img{max-width:100%}"""


def release_notes(prefix, name, rels):
    sections = "\n".join(
        f'<section id="{escape(version(r, prefix))}">\n<h2>{escape(version(r, prefix))}'
        + (' <span class="beta">Beta</span>' if r["prerelease"] else "")
        + f' <small>{date(r)}</small></h2>\n{(r.get("body_html") or "").strip()}\n</section>'
        for r in rels
    )
    return (
        f'<!doctype html>\n<html lang="en">\n<meta charset="utf-8">\n'
        f'<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{escape(name)} release notes · VTSE</title>\n"
        f'<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600&display=swap">\n'
        f"<style>\n{STYLE}\n</style>\n"
        f'<header><a href="https://vtseracing.com"><img src="https://vtseracing.com/wp-content/uploads/2024/12/SiteLogo-300x240.png" alt="VTSE" width="100" height="80"></a></header>\n'
        f'<main>\n<a href="https://vtseracing.com/download-center/">← Download Center</a>\n'
        f"<h1>{escape(name)} release notes</h1>\n{sections}\n</main>\n"
    )


def pages(rels, shelf):
    root = Path("out/pages")
    root.mkdir(parents=True, exist_ok=True)
    (root / "index.html").write_text(
        '<!doctype html>\n<meta charset="utf-8">\n<title>VTSE Garage</title>\n'
        '<meta http-equiv="refresh" content="0; url=https://vtseracing.com/download-center/">\n'
        '<link rel="canonical" href="https://vtseracing.com/download-center/">\n'
        '<a href="https://vtseracing.com/download-center/">VTSE Download Center</a>\n'
    )
    (root / "release-notes").mkdir(exist_ok=True)
    for prefix, slug, _, name, mine in groups(shelf):
        (root / "release-notes" / f"{slug}.html").write_text(release_notes(prefix, name, mine))
    for tag, sub in PAGES.items():
        rel = next((r for r in rels if r["tag_name"] == tag), None)
        for a in rel["assets"] if rel else []:
            if a["name"] in ("Garage.appinstaller", "Garage-beta.appinstaller"):
                dest = root / sub / a["name"]
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(get(a["url"], "application/octet-stream"))


rels = [r for r in releases() if not r["draft"]]
shelf = [r for r in rels if any(r["tag_name"].startswith(p) for p, *_ in ITEMS)]
Path("out").mkdir(exist_ok=True)
Path("out/downloads.html").write_text(downloads(shelf))
pages(rels, shelf)
