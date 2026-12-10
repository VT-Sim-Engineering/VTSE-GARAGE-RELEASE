import json
import os
import urllib.request
from datetime import datetime
from html import escape
from pathlib import Path

REPO = "VT-Sim-Engineering/VTSE-GARAGE-RELEASE"
SITE = "https://garage.vtseracing.com"
ITEMS = [
    ("garage-v", "VTSE Garage", "VTSE Garage"),
    ("dfu-driver-v", "VTSE Garage", "STM32 DFU Driver"),
    ("bbox-fw-v", "Button Box", "Firmware"),
    ("esx-config-v", "ES/ESX Mod", "SimHub Config"),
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


def notes(title, rel):
    body = (rel.get("body_html") or "").strip()
    return [details(title, block("html", body))] if body else []


def version(rel, prefix):
    return "v" + rel["tag_name"][len(prefix):]


def date(rel):
    d = datetime.fromisoformat(rel["published_at"].replace("Z", "+00:00"))
    return f"{d.day} {d:%B %Y}"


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


def garage(rels, prefix):
    stable, beta = split(rels)
    main = stable or beta
    out = [para(f"{escape(version(main, prefix))} · {date(main)}")]
    links = [("Download VTSE Garage", f"{SITE}/Garage.appinstaller")] if stable else []
    if beta:
        links.append(("Beta" if stable else "Download VTSE Garage Beta", f"{SITE}/Garage-beta.appinstaller"))
    out.append(buttons(links))
    if beta and stable:
        out.append(para(f"Beta: {escape(version(beta, prefix))} · {date(beta)}", small=True))
    out.append(para("Some school or work-managed PCs block installing apps from outside the Microsoft Store."))
    tpn = next((a for a in main["assets"] if a["name"] == "THIRD-PARTY-NOTICES.md"), None)
    if tpn:
        out.append(para(f'<a href="{escape(tpn["browser_download_url"])}">Licences</a>', small=True))
    out += notes("What's new", main)
    if beta and stable:
        out += notes("What's new in Beta", beta)
    return out


def item(rels, prefix):
    stable, beta = split(rels)
    main = stable or beta
    out = [para(f"{escape(version(main, prefix))} · {date(main)}")]
    out.append(asset_buttons(main, "Download" if stable else "Beta"))
    if beta and stable:
        out.append(para(f"Beta: {escape(version(beta, prefix))} · {date(beta)}"))
        out.append(asset_buttons(beta, "Beta"))
    out += notes("What's new", main)
    if beta and stable:
        out += notes("What's new in Beta", beta)
    older = [r for r in rels if not r["prerelease"] and r is not stable]
    if older:
        rows = "\n\n".join(
            para(f"{escape(version(r, prefix))} · {date(r)} · " + ", ".join(f'<a href="{escape(a["browser_download_url"])}">{escape(a["name"])}</a> ({size(a["size"])})' for a in r["assets"]))
            for r in older
        )
        out.append(details("Previous versions", rows))
    return out


def downloads(rels):
    blocks, section = [], None
    for prefix, sec, name in ITEMS:
        mine = sorted((r for r in rels if r["tag_name"].startswith(prefix)), key=lambda r: r["published_at"], reverse=True)
        if not mine:
            continue
        if sec != section:
            blocks.append(heading(sec, 2))
            section = sec
        if name != sec:
            blocks.append(heading(name, 3))
        blocks += garage(mine, prefix) if prefix == "garage-v" else item(mine, prefix)
    return "\n\n".join(blocks) + "\n"


def pages(rels):
    root = Path("out/pages")
    root.mkdir(parents=True, exist_ok=True)
    (root / "index.html").write_text(
        '<!doctype html>\n<meta charset="utf-8">\n<title>VTSE Garage</title>\n'
        '<meta http-equiv="refresh" content="0; url=https://vtseracing.com/download-center/">\n'
        '<link rel="canonical" href="https://vtseracing.com/download-center/">\n'
        '<a href="https://vtseracing.com/download-center/">VTSE Download Center</a>\n'
    )
    for tag, sub in PAGES.items():
        rel = next((r for r in rels if r["tag_name"] == tag), None)
        for a in rel["assets"] if rel else []:
            if a["name"] in ("Garage.appinstaller", "Garage-beta.appinstaller"):
                dest = root / sub / a["name"]
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(get(a["url"], "application/octet-stream"))


rels = [r for r in releases() if not r["draft"]]
shelf = [r for r in rels if any(r["tag_name"].startswith(p) for p, _, _ in ITEMS)]
Path("out").mkdir(exist_ok=True)
Path("out/downloads.html").write_text(downloads(shelf))
pages(rels)
