"""Publishes a release on GitHub: the steps after the tag (LIESMICH.md, "Versionen und Releases").

  python tools/release.py prepare    check everything, fetch the packages, build the GitHub commit (pushes nothing)
  python tools/release.py push       push that commit and the tag to GitHub (asks first; needs a GitHub login)
  python tools/release.py check      after the release page is up: commit, text, packages and website

Needs only Python and Git. Works on the tag of the version in VERSION and leaves everything in
dmtool/desktop/dist/release-<version>/ (not checked in): the three packages, the text for the release page,
the checklist. GitHub gets one commit per release, made from the tag's files without the internal ones (WITHOUT),
under the name and address of GitHub's last commit, so that no internal history, name or address leaves.

Set once per computer (the addresses are private, so they are not in the repository):
  git config wyrmdesk.gitea http://<gitea>:<port>/<owner>/dnd-tools     where the runners build the packages
  git config --add wyrmdesk.privateword <word>       more words that must never be published, e.g. host names
The scan also looks for the computer's and user's name, Git name and address, and the hosts of the remotes.
"""
import hashlib
import io
import json
import os
import platform
import re
import socket
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
GITHUB = "https://github.com/OldNr7/Wyrmdesk"
API = "https://api.github.com/repos/OldNr7/Wyrmdesk"
WEBSITE = "https://www.wyrmdesk.ch/{lang}/download"
WITHOUT = [".gitea", "renovate.json"]  # internal: own runners, own Renovate configuration
PACKAGES = ["Wyrmdesk-Setup-{v}.exe", "wyrmdesk_{v}_amd64.deb", "Wyrmdesk-{v}-x86_64.AppImage"]
MIRROR = ROOT / "dmtool" / "desktop" / "dist" / "github.git"
PRIVATE_IP = r"\b(10\.\d{1,3}|192\.168|172\.(1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b"
EMAIL = r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[a-z]{2,}\b"
# The same for git grep, which knows only POSIX classes; Python then checks each hit with the patterns above.
GREP_IP = r"(10|192\.168|172\.(1[6-9]|2[0-9]|3[01]))\.[0-9]{1,3}\.[0-9]{1,3}"
GREP_EMAIL = r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[a-z]{2,}"
FINE_EMAIL = re.compile(r"(noreply|example\.(org|com)|users\.noreply\.github\.com|@anthropic\.com)", re.I)
FINE_WORDS = {"localhost", "root", "user", "admin", "runner", "github.com", "www.wyrmdesk.ch", "wyrmdesk"}


class Stop(Exception):
    pass


def git(*args, cwd=ROOT, env=None, check=True) -> str:
    r = subprocess.run(["git", *args], cwd=cwd, env={**os.environ, **(env or {})}, capture_output=True,
                       text=True, encoding="utf-8")
    if check and r.returncode:
        raise Stop(f"git {' '.join(args)}: {r.stderr.strip()}")
    return r.stdout.strip()


def mirror(*args, env=None, check=True) -> str:
    return git(f"--git-dir={MIRROR}", *args, cwd=ROOT, env=env, check=check)


def get(url: str, data: bool = False):
    req = urllib.request.Request(url, headers={"User-Agent": "wyrmdesk-release", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        body = r.read()
    return body if data else json.loads(body)


def say(ok: bool, text: str) -> bool:
    print(f"  {'ok    ' if ok else 'FEHLER'}  {text}")
    return ok


def version() -> str:
    return (ROOT / "VERSION").read_text(encoding="utf-8").strip()


def number(text: str) -> tuple:
    return tuple(int(n) for n in re.findall(r"\d+", text)[:3])


def folder(v: str) -> Path:
    return ROOT / "dmtool" / "desktop" / "dist" / f"release-{v}"


def release_text(v: str) -> str:
    """The version's section of CHANGELOG.md, lines joined (GitHub keeps line breaks)."""
    log = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    m = re.search(rf"^## {re.escape(v)} [–-].*?\n(.*?)(?=^## )", log, re.S | re.M)
    if not m:
        raise Stop(f"CHANGELOG.md hat keinen Abschnitt „## {v} – …“")
    lines = []
    for line in m.group(1).strip().split("\n"):
        if lines and line.startswith("  ") and not line.lstrip().startswith("- "):
            lines[-1] += " " + line.strip()
        elif lines and lines[-1] and line and not line.startswith(("-", "#", " ")) and not lines[-1].startswith("#"):
            lines[-1] += " " + line
        else:
            lines.append(line)
    return "\n".join(lines) + "\n"


def private_words() -> set[str]:
    words = set(git("config", "--get-all", "wyrmdesk.privateword", check=False).split("\n"))
    words |= {git("config", "user.name", check=False), git("config", "user.email", check=False),
              os.environ.get("USERNAME", ""), os.environ.get("USER", ""), platform.node(), socket.gethostname()}
    for remote in git("remote").split():
        for url in git("remote", "get-url", "--all", remote).split("\n") + git("remote", "get-url", "--push", "--all", remote).split("\n"):
            host = urlsplit(url if "://" in url else "ssh://" + url.replace(":", "/", 1)).hostname
            words.add(host or "")
    gitea = git("config", "wyrmdesk.gitea", check=False)
    words.add(urlsplit(gitea).hostname or "")
    return {w.strip() for w in words if len(w.strip()) >= 4 and w.strip().lower() not in FINE_WORDS}


def scan(tree: str) -> list[str]:
    """Places in the tree that look private: private addresses, e-mail addresses, the private words."""
    found = []
    words = sorted(private_words())
    patterns = [GREP_IP, GREP_EMAIL] + [re.escape(w) for w in words]
    out = mirror("grep", "-I", "-n", "-i", "-E", "|".join(patterns), tree, "--", check=False)
    for line in out.split("\n"):
        if not line:
            continue
        hit = line.split(":", 3)[-1]
        foreign = "/vendor/" in line  # bundled libraries: their authors' addresses are part of the licence
        if re.search(PRIVATE_IP, hit) or any(w.lower() in hit.lower() for w in words) or \
                (not foreign and any(not FINE_EMAIL.search(e) for e in re.findall(EMAIL, hit))):
            found.append(line[len(tree) + 1:][:200])
    for name in mirror("ls-tree", "-r", "--name-only", tree).split("\n"):
        if any(w.lower() in name.lower() for w in words):
            found.append(f"Dateiname: {name}")
    return found


def tag_commit(v: str) -> str:
    sha = git("rev-parse", "-q", "--verify", f"refs/tags/v{v}^{{commit}}", check=False)
    if not sha:
        raise Stop(f"Tag v{v} fehlt. Erst „Ein Release“ in LIESMICH.md bis zum Tag durchgehen.")
    return sha


def github_tree(v: str) -> tuple[str, str, str]:
    """Fetches GitHub into the local mirror and builds the tree of the tag without WITHOUT: (tree, parent, tag on GitHub)."""
    if not MIRROR.exists():
        git("init", "-q", "--bare", str(MIRROR))
    mirror("fetch", "-q", "--force", "--tags", GITHUB + ".git", "+refs/heads/main:refs/remotes/github/main")
    mirror("fetch", "-q", "--no-tags", str(ROOT), f"+refs/tags/v{v}:refs/internal/v{v}")
    top = mirror("ls-tree", "-z", f"refs/internal/v{v}^{{tree}}").split("\0")
    keep = [e for e in top if e and e.split("\t", 1)[1] not in WITHOUT]  # WITHOUT holds top-level names only
    tree = subprocess.run(["git", f"--git-dir={MIRROR}", "mktree", "-z"], input="\0".join(keep) + "\0",
                          capture_output=True, text=True, encoding="utf-8", check=True).stdout.strip()
    on_github = mirror("rev-parse", "-q", "--verify", f"refs/tags/v{v}^{{commit}}", check=False)
    return tree, mirror("rev-parse", "refs/remotes/github/main"), on_github


def fetch_packages(v: str, sha: str, out: Path) -> bool:
    gitea = git("config", "wyrmdesk.gitea", check=False).rstrip("/")
    if not gitea:
        raise Stop("Adresse der Bauläufe fehlt: git config wyrmdesk.gitea http://<gitea>:<port>/<owner>/dnd-tools")
    host, path = gitea.split("://", 1)[0] + "://" + urlsplit(gitea).netloc, urlsplit(gitea).path
    api = f"{host}/api/v1/repos{path}"
    ok = True
    runs = get(f"{api}/actions/tasks?limit=50")["workflow_runs"]
    for workflow, what in (("linux-pakete.yml", "Linux-Pakete gebaut und getestet"), ("windows-installer.yml", "Windows-Installer gebaut")):
        mine = [r for r in runs if r["workflow_id"] == workflow and r["head_sha"] == sha]
        state = mine[0]["status"] if mine else "kein Lauf"
        ok &= say(state == "success", f"{what} ({state}{', ' + mine[0]['url'] if mine and state != 'success' else ''})")
    for name in (f"wyrmdesk-linux-{v}", f"wyrmdesk-windows-{v}"):
        found = [a for a in get(f"{api}/actions/artifacts?name={name}")["artifacts"]
                 if a["workflow_run"]["head_sha"] == sha and not a["expired"]]
        if not say(bool(found), f"Pakete {name} vom Tag"):
            ok = False
            continue
        zipfile.ZipFile(io.BytesIO(get(found[-1]["archive_download_url"], data=True))).extractall(out)
    return ok


def prepare() -> None:
    v = version()
    out = folder(v)
    out.mkdir(parents=True, exist_ok=True)
    print(f"Wyrmdesk {v} für GitHub vorbereiten\n")
    sha = tag_commit(v)
    ok = True
    ok &= say(git("status", "--porcelain", "--untracked-files=no") == "", "keine offenen Änderungen")
    ok &= say(all((ROOT / p).read_text(encoding="utf-8").strip() == v for p in
                  ("dmtool/backend/app/VERSION", "charcreator/backend/app/VERSION")), "VERSION überall gleich")
    ok &= say(git("rev-parse", f"v{v}:VERSION") == git("rev-parse", "HEAD:VERSION") and
              git("show", f"v{v}:VERSION").strip() == v, f"Tag v{v} trägt die Version {v}")
    for remote in git("remote", "get-url", "--push", "--all", "origin").split("\n"):
        there = git("ls-remote", remote, f"refs/tags/v{v}^{{}}", check=False).split("\t")[0]
        ok &= say(there == sha, f"Tag auf {urlsplit(remote).hostname or remote}")
    text = release_text(v)
    (out / f"release-text-{v}.md").write_text(text, encoding="utf-8")
    say(True, f"Text für die Release-Seite aus CHANGELOG.md ({len(text.splitlines())} Zeilen)")
    older = [t.lstrip("v") for t in git("tag", "--list", "v*").split() if number(t) < number(v)]
    if older:
        last = max(older, key=number)
        for part in ("dmtool", "charcreator"):
            ok &= say((ROOT / part / "backend" / "tests" / "upgrade" / f"{last}.sql").exists(),
                      f"Daten der Vorversion {last} für den Update-Test ({part})")

    ok &= fetch_packages(v, sha, out)
    for name in PACKAGES:
        p = out / name.format(v=v)
        ok &= say(p.exists() and p.stat().st_size > 10_000_000, f"{p.name}" + (f", {p.stat().st_size // 2**20} MB" if p.exists() else ""))

    tree, parent, on_github = github_tree(v)
    hits = scan(tree)
    ok &= say(not hits, "keine privaten Angaben in den Dateien für GitHub")
    for h in hits[:40]:
        print(f"            {h}")
    if on_github:
        same = mirror("rev-parse", f"{on_github}^{{tree}}") == tree
        say(same, f"v{v} ist schon auf GitHub" + (", mit genau diesen Dateien" if same else ", aber mit anderen Dateien"))
        raise Stop("Nichts zu pushen." if same else "GitHub hat einen anderen Stand dieses Tags. Von Hand klären.")
    names = dict(zip(("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL"), mirror("log", "-1", "--format=%an%n%ae", parent).split("\n")))
    names.update(GIT_COMMITTER_NAME=names["GIT_AUTHOR_NAME"], GIT_COMMITTER_EMAIL=names["GIT_AUTHOR_EMAIL"])
    commit = mirror("commit-tree", tree, "-p", parent, "-m", f"Wyrmdesk {v}", env=names)
    mirror("update-ref", f"refs/heads/release-{v}", commit)
    changed = mirror("diff", "--shortstat", parent, commit)
    say(True, f"Commit für GitHub: „Wyrmdesk {v}“ von {names['GIT_AUTHOR_NAME']}, {changed.strip()}")
    (out / "github-commit").write_text(commit + "\n" if ok else "", encoding="utf-8")
    write_checklist(v, out)
    if not ok:
        raise Stop("Nicht bereit: siehe FEHLER oben.")
    print(f"\nBereit. Weiter mit: python tools/release.py push\nCheckliste: {out / 'CHECKLISTE.md'}")


def push() -> None:
    v = version()
    out = folder(v)
    commit = (out / "github-commit").read_text(encoding="utf-8").strip() if (out / "github-commit").exists() else ""
    if not commit:
        raise Stop("Erst python tools/release.py prepare (ohne FEHLER).")
    print(f"Wird öffentlich auf {GITHUB}:\n  main und Tag v{v} → {commit[:12]} „{mirror('log', '-1', '--format=%s (%an)', commit)}“")
    print("  Das lässt sich nicht zurücknehmen. Mit „ja“ bestätigen:", end=" ", flush=True)
    if input().strip().lower() != "ja":
        raise Stop("Abgebrochen, nichts gepusht.")
    subprocess.run(["git", f"--git-dir={MIRROR}", "push", "--atomic", GITHUB + ".git",
                    f"{commit}:refs/heads/main", f"{commit}:refs/tags/v{v}"], check=True)
    print(f"\nGepusht. Jetzt die Release-Seite anlegen (Schritte in {out / 'CHECKLISTE.md'}), danach:"
          "\n  python tools/release.py check")


def check() -> None:
    v = version()
    out = folder(v)
    print(f"Wyrmdesk {v} auf GitHub prüfen\n")
    ok = True
    tree, _, on_github = github_tree(v)
    ok &= say(bool(on_github), f"Tag v{v} auf GitHub")
    if on_github:
        ok &= say(mirror("rev-parse", f"{on_github}^{{tree}}") == tree, "Dateien wie im Tag (ohne " + ", ".join(WITHOUT) + ")")
        ok &= say(mirror("rev-parse", "refs/remotes/github/main") == on_github, "main zeigt auf den Tag")
    try:
        rel = get(f"{API}/releases/tags/v{v}")
    except Exception:
        say(False, "Release-Seite zum Tag (noch nicht da?)")
        raise Stop("Nicht fertig.")
    ok &= say(rel["name"] == f"Wyrmdesk {v}", f"Titel „{rel['name']}“")
    ok &= say(not rel["draft"], "veröffentlicht, kein Entwurf")
    say(True, "als Vorabversion markiert" if rel["prerelease"] else "als stabile Version markiert")
    want = (out / f"release-text-{v}.md")
    norm = lambda s: " ".join(s.split())
    ok &= say(want.exists() and norm(rel["body"] or "") == norm(want.read_text(encoding="utf-8")),
              "Text wie aus CHANGELOG.md" + ("" if want.exists() else " (erst prepare laufen lassen)"))
    assets = {a["name"]: a for a in rel["assets"]}
    for name in (p.format(v=v) for p in PACKAGES):
        a, local = assets.get(name), out / name
        if not a:
            ok &= say(False, f"{name} angehängt")
            continue
        digest = hashlib.sha256(local.read_bytes()).hexdigest() if local.exists() else None
        ok &= say(a.get("digest") == f"sha256:{digest}", f"{name} gleich wie vom Runner")
    for lang in ("de", "en"):
        try:
            page = get(WEBSITE.format(lang=lang), data=True).decode()
            ok &= say(f"/releases/download/v{v}/" in page, f"Website ({lang}) verlinkt {v}"
                      + ("" if f"/v{v}/" in page else ": config/wyrmdesk.php im Repo wyrmdesk-webseite nachführen und deployen"))
        except Exception as e:
            ok &= say(False, f"Website ({lang}): {e}")
    if not ok:
        raise Stop("Noch nicht alles in Ordnung, siehe FEHLER.")
    print("\nAlles in Ordnung.")


def write_checklist(v: str, out: Path) -> None:
    (out / "CHECKLISTE.md").write_text(f"""# Release {v}: nach dem Tag

1. [ ] `python tools/release.py prepare` ohne FEHLER (Bauläufe, Pakete, Text, Commit für GitHub, keine privaten Angaben)
2. [ ] Windows-Installer aus diesem Ordner von Hand: über die Vorversion installieren, Daten bleiben, eine Sicherung
       und eine Vorlage im Importfenster herunterladen (Speichern-Dialog). Linux prüft der Baulauf selbst.
3. [ ] `python tools/release.py push` (öffentlich; braucht eine GitHub-Anmeldung)
4. [ ] Release-Seite: {GITHUB}/releases/new?tag=v{v}
       - Titel: Wyrmdesk {v}
       - Text: ganzer Inhalt von release-text-{v}.md aus diesem Ordner
       - die drei Pakete aus diesem Ordner anhängen
       - „Set as a pre-release“, solange die Version mit 0. beginnt
5. [ ] Website (Repo wyrmdesk-webseite): `version` in config/wyrmdesk.php auf {v}, `sh tools/sync-handbuch.sh`,
       committen, pushen, deployen
6. [ ] `python tools/release.py check` ohne FEHLER
7. [ ] Daten dieser Version für die Update-Tests, committen und pushen:
       `<Python des Kampagnenbuchs> tools/upgrade-data.py v{v} dmtool`
       `<Python der Charaktererstellung> tools/upgrade-data.py v{v} charcreator`
""", encoding="utf-8")


def main() -> None:
    commands = {"prepare": prepare, "push": push, "check": check}
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        sys.exit(__doc__)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        commands[sys.argv[1]]()
    except Stop as e:
        sys.exit(f"\n{e}")


if __name__ == "__main__":
    main()
