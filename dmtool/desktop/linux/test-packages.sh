#!/bin/bash
# Runs INSIDE a test container (started by ../test-linux-packages.sh; repository at /src, packages at
# /packages): installs and starts both packages the way a user would and checks what only shows in the
# finished app. GTK 4 is installed next to GTK 3 on purpose, as on most desktops.
if [ "$(id -u)" = 0 ]; then
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -qq >/dev/null || exit 1
  if ! apt-get install -y -qq --no-install-recommends xvfb xauth dbus-x11 xdotool openbox curl python3 procps \
      gir1.2-gtk-4.0 gir1.2-webkit-6.0 libegl1 pulseaudio pulseaudio-utils lame /packages/wyrmdesk_*_amd64.deb >/tmp/apt.log 2>&1; then
    echo "  FEHLER  .deb lässt sich nicht installieren"; tail -15 /tmp/apt.log; exit 1
  fi
  useradd -m tester
  cp /packages/Wyrmdesk-*-x86_64.AppImage /tmp/w.AppImage && chmod 755 /tmp/w.AppImage
  (cd /tmp && su tester -c "/tmp/w.AppImage --appimage-extract >/dev/null")
  # Download links in the top left corner of the start page, to be clicked at known places.
  python3 - <<'PY' || exit 1
import glob
links = ["/api/library/import/example/monsters?lang=de&amp;format=txt",
         "/api/library/import/example/monsters?lang=de&amp;format=docx", "/api/backup"]
html = "".join(f'<a href="{u}" download style="position:fixed;left:0;top:{i * 100}px;width:400px;height:100px;'
               f'z-index:2147483647;background:#a00">Test {i}</a>' for i, u in enumerate(links))
pages = [p for root in ("/opt/wyrmdesk", "/tmp/squashfs-root") for p in glob.glob(f"{root}/**/app/static/index.html", recursive=True)]
assert len(pages) == 2, f"Startseite in beiden Paketen erwartet, gefunden: {pages}"
for page in pages:
    text = open(page, encoding="utf-8").read()
    open(page, "w", encoding="utf-8").write(text.replace("</body>", html + "</body>"))
PY
  exec su tester -c "bash $0"
fi

export LANG=C.UTF-8 LC_ALL=C.UTF-8 WEBKIT_DISABLE_SANDBOX_THIS_IS_DANGEROUS=1
export HOME=/home/tester DISPLAY=:77
cd "$HOME"
errors=0
ok() { echo "  ok      $*"; }
bad() { echo "  FEHLER  $*"; errors=$((errors + 1)); }
check() { local text=$1; shift; if "$@"; then ok "$text"; else bad "$text"; fi; }
status() { [ "$(curl -s -m 10 -o /dev/null -w '%{http_code}' "http://127.0.0.1:$1")" = 200 ]; }
contains() { curl -s -m 10 "http://127.0.0.1:$1" | grep -q "$2"; }
# Open dialogs: every visible named window but the app's two.
dialogs() { for w in $(xdotool search --onlyvisible --name . 2>/dev/null); do
  case "$(xdotool getwindowname "$w" 2>/dev/null)" in ""|"Wyrmdesk – "*|[Oo]penbox*) ;; *) echo "$w";; esac; done; }
wait_dialog() { local i; for i in $(seq 40); do [ -n "$(dialogs)" ] && return 0; sleep 0.25; done; return 1; }
alive() { kill -0 "$app" 2>/dev/null && status 8440/; }

# click <link no.> <key> <expected file or -> <text>: one click, one dialog, answered with the key.
click() {
  if ! alive; then bad "$4: App läuft nicht mehr"; return; fi
  local window; window=$(xdotool search --name "Wyrmdesk – Spielleiter" | tail -1)
  xdotool windowactivate --sync "$window" mousemove --window "$window" 100 $(($1 * 100 + 50)) click 1
  if ! wait_dialog; then bad "$4: kein Speichern-Dialog"; return; fi
  sleep 1
  local n; n=$(dialogs | wc -l)
  xdotool windowactivate --sync "$(dialogs | tail -1)" key "$2"
  sleep 3
  if [ "$n" != 1 ] || [ -n "$(dialogs)" ]; then
    bad "$4: mehr als ein Dialog"
    local i; for i in 1 2 3; do xdotool key Escape; sleep 0.5; done
  elif ! alive; then bad "$4: App danach abgestürzt"
  elif [ "$3" = - ]; then check "$4" test -z "$(ls Downloads)"
  else check "$4" test -s "$(ls -d Downloads/$3 2>/dev/null | head -1)"; fi
}

# What comes out of the (virtual) sound card within two seconds: is it a tone or silence?
heard() {
  timeout 2 parecord -d test.monitor --channels=1 --rate=8000 --raw > heard.raw 2>/dev/null
  python3 -c "import array; a = array.array('h', open('heard.raw', 'rb').read()); exit(not (len(a) > 4000 and max(a) > 500))"
}
silence() { ! heard; }
upload() { curl -s -X POST --data-binary @tone.mp3 "http://127.0.0.1:8440/map/api/audio?filename=tone.mp3&kind=$1&duration=30" |
  python3 -c "import json, sys; print(json.load(sys.stdin)['id'])"; }
audio() { curl -s -m 10 -o /dev/null -X POST "http://127.0.0.1:8440/map/api/$1"; }

# Sound on the beamer without anyone clicking there: music, then a second piece (WebKitGTK may free only one), an effect.
sound() {
  local music effect; music=$(upload music); effect=$(upload effect)
  check "Ton: vorher still" silence
  audio "audio/$music/play"; sleep 3; check "Ton: Musik ohne Klick" heard
  audio audio-stop-all; sleep 3; check "Ton: Alles stoppen" silence
  audio "audio/$music/play"; sleep 3; check "Ton: Musik zum zweiten Mal" heard
  audio audio-stop-all; sleep 3
  audio "audio/$effect/play"; sleep 1; check "Ton: Effekt" heard
}

# The page process runs on the system's libraries, not on those in the package (launcher.py, LD_LIBRARY_PATH).
own_libraries() { local p; for p in $(pgrep -f WebKitWebProcess); do
  tr '\0' '\n' < "/proc/$p/environ" | grep -q "^LD_LIBRARY_PATH=.*_internal" && return 1; done; return 0; }

run() { # <name> <command>
  echo "  -- $1"
  rm -rf .local .config .pywebview .cache Downloads; mkdir -p Downloads .config .local/share/Wyrmdesk
  echo 'XDG_DOWNLOAD_DIR="$HOME/Downloads"' > .config/user-dirs.dirs
  # The newest sample database of an older release (tools/upgrade-data.py)
  python3 - "$HOME/.local/share/Wyrmdesk/dmtool.db" <<'PY'
import re, sqlite3, sys
from pathlib import Path
number = lambda s: tuple(int(n) for n in re.findall(r"\d+", s)[:3])
version = number(next(Path("/packages").glob("wyrmdesk_*_amd64.deb")).name.split("_")[1])
dump = max((p for p in Path("/src/dmtool/backend/tests/upgrade").glob("*.sql") if number(p.stem) < version), key=lambda p: number(p.stem))
sqlite3.connect(sys.argv[1]).executescript(dump.read_text(encoding="utf-8"))
print("  Daten aus Version", dump.stem)
PY
  dbus-launch --exit-with-session true 2>/dev/null
  $2 > app.log 2>&1 &
  app=$!
  local i; for i in $(seq 60); do kill -0 "$app" 2>/dev/null || break; status 8441/beamer/ && break; sleep 1; done
  if ! alive; then bad "App startet nicht"; tail -12 app.log; return; fi
  for i in $(seq 40); do [ -n "$(xdotool search --onlyvisible --name 'Wyrmdesk – Beamer')" ] && break; sleep 0.5; done
  sleep 5
  check "beide Fenster" test "$(xdotool search --onlyvisible --name '^Wyrmdesk – (Spielleiter|Beamer)$' | wc -l)" = 2
  for i in 8440/ 8440/tracker/ 8440/map/ 8440/handbuch/de/ 8440/handbuch/en/ 8441/beamer/ 8441/spieler/; do
    status "$i" || bad "Seite $i"
  done
  check "alte Daten: Charakter" contains "8440/api/characters?campaign_id=1" Aria
  check "alte Daten: Szene" contains 8440/map/api/scenes "Alter Wald"
  click 0 Escape - "Download abbrechen"
  click 0 Return wyrmdesk-vorlage-monsters.txt "Download Textvorlage"
  click 1 Return wyrmdesk-vorlage-monsters.docx "Download Wordvorlage"
  click 2 Return "*.zip" "Download Sicherung"
  sound
  check "WebKit mit den Bibliotheken des Systems" own_libraries
  check "App läuft noch" alive
  if grep -qE "^Traceback|Segmentation" app.log; then bad "Fehler im Protokoll"; grep -E "^Traceback|Segmentation" -A12 app.log | tail -20; fi
  kill "$app" 2>/dev/null; wait "$app" 2>/dev/null
  for i in $(seq 20); do status 8440/ || break; sleep 0.5; done
}

. /etc/os-release; echo "  $PRETTY_NAME, WebKitGTK $(dpkg-query -W -f '${Version}' libwebkit2gtk-4.1-0)"
Xvfb :77 -screen 0 1600x1000x24 >/dev/null 2>&1 &
sleep 2
openbox >/dev/null 2>&1 &
export XDG_RUNTIME_DIR=/tmp/runtime; mkdir -p -m 700 "$XDG_RUNTIME_DIR"
pulseaudio --daemonize --exit-idle-time=-1 2>/dev/null
pactl load-module module-null-sink sink_name=test >/dev/null && pactl set-default-sink test
python3 - <<'PY'
import math, struct, wave
with wave.open("tone.wav", "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(44100)
    w.writeframes(b"".join(struct.pack("<h", int(12000 * math.sin(i * 0.0627))) for i in range(44100 * 30)))
PY
lame --quiet tone.wav tone.mp3
run ".deb" wyrmdesk
run "AppImage" /tmp/squashfs-root/AppRun
[ "$errors" = 0 ]
