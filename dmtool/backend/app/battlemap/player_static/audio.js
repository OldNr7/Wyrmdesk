// Sound on the beamer: plays what the server says plays (battlemap/audio.py).
//
// The server keeps what plays and since when; this page only follows. So a reload, a blackout or another scene
// never stops the sound: the page joins every piece at the point it has reached by now. Music and ambience fade
// in and out; effects play once, right away. With ?audio=0 in the address the page stays silent (a second
// beamer window, a preview), so the table never hears a sound twice.
//
// Plain <audio> elements, no Web Audio: long pieces stream instead of being decoded into memory (ten minutes
// of forest would be 200 MB), and they work alike in WebView2, WebKitGTK and the browsers.

import { MAX_VOLUME } from "./shared/sound.js";

const FADE_S = 1.5;      // music and ambience fade in and out over this long
const DUCK_S = 0.3;      // and go down this fast under an effect (settings.audio_duck), back up over FADE_S
const EFFECT_LATE_S = 3; // an effect that arrives later than this (slow network) is left out
const TICK_MS = 50;

export class AudioOutput {
  /** muted: never play anything. onBlocked(blocked): the browser wants a click before it plays sound. */
  constructor({ muted = false, onBlocked = () => {} } = {}) {
    this.muted = muted;
    this.onBlocked = onBlocked;
    this.blocked = false;
    this.levels = { music: 0.8, ambience: 0.8, effect: 1.0 };
    this.duck = 1;          // music and ambience times this while an effect plays
    this.duckUntil = 0;     // performance.now() until which an effect plays
    this.duckTimer = null;
    this.tracks = new Map(); // play_id -> {el, p, target, received, leaving}
    this.timer = null;
  }

  /** What plays now, from the server: {levels, playing: [...], now}. */
  apply(state) {
    if (this.muted || !state) return;
    const received = performance.now();
    this.levels = { ...this.levels, ...state.levels };
    if (state.duck != null) this.duck = state.duck;
    const wanted = new Map(state.playing.map((p) => [p.play_id, p]));
    for (const [id, track] of this.tracks) {
      if (!wanted.has(id)) this._leave(track);
    }
    for (const p of state.playing) {
      // How far the piece has got when this message arrived, by the server's clock.
      const at = { elapsed: Math.max(0, state.now - p.started), received };
      const track = this.tracks.get(p.play_id);
      if (track && !track.leaving) {
        track.p = p;
        track.el.loop = !!p.loop;
        track.target = this._target(p);
      } else if (!track) {
        this._start(p, at);
      }
    }
    this._tick();
  }

  /** An effect: once, now. */
  effect(p, now) {
    if (this.muted || !p) return;
    if (now - p.started > EFFECT_LATE_S) return;
    const el = new Audio(p.url);
    el.volume = this._clamp(this._volume(p));
    el.addEventListener("ended", () => el.removeAttribute("src"));
    this._play(el);
    if (this.duck < 1) this._duckFor((p.duration || 2) * 1000);
  }

  /** Music and ambience down while an effect plays, then back up. */
  _duckFor(ms) {
    this.duckUntil = Math.max(this.duckUntil, performance.now() + ms);
    this._retarget(DUCK_S);
    clearTimeout(this.duckTimer);
    this.duckTimer = setTimeout(() => this._retarget(FADE_S), this.duckUntil - performance.now());
  }

  _retarget(fade) {
    for (const track of this.tracks.values()) {
      if (track.leaving) continue;
      track.target = this._target(track.p);
      track.fade = fade;
    }
    this._tick();
  }

  /** A track's volume: the file's and its kind's, less under an effect. */
  _target(p) {
    const ducked = p.kind !== "effect" && performance.now() < this.duckUntil;
    return this._volume(p) * (ducked ? this.duck : 1);
  }

  /** After a click on the page: the browser allows sound now; everything joins where it should be. */
  unlock() {
    if (this.muted || !this.blocked) return;
    this.blocked = false;
    this.onBlocked(false);
    for (const track of this.tracks.values()) {
      if (track.leaving) continue;
      this._seek(track);
      this._play(track.el);
    }
  }

  _volume(p) {
    return (p.volume ?? 1) * (this.levels[p.kind] ?? 1);
  }

  _clamp(v) {
    return Math.min(MAX_VOLUME, Math.max(0, v));
  }

  _start(p, at) {
    const el = new Audio();
    el.preload = "auto";
    el.loop = !!p.loop;
    el.volume = 0;
    el.src = p.url;
    const track = { el, p, at, target: this._target(p), leaving: false };
    this.tracks.set(p.play_id, track);
    // Joining in the middle (a reload, a beamer that came later) needs the length first.
    el.addEventListener("loadedmetadata", () => {
      if (!this._seek(track)) return this._drop(track);
      this._play(el);
    }, { once: true });
    el.addEventListener("ended", () => this._drop(track));
    el.addEventListener("error", () => this._drop(track));
  }

  /** Puts the piece where it is by now. False if a piece that doesn't loop is over already. */
  _seek(track) {
    const { el, p, at } = track;
    const elapsed = at.elapsed + (performance.now() - at.received) / 1000;
    const duration = el.duration;
    if (!Number.isFinite(duration) || duration <= 0) return true;
    let pos = elapsed;
    if (pos >= duration) {
      if (!p.loop) return false;
      pos %= duration;
    }
    // A piece just started begins at the start; anything else joins where it has got to.
    if (pos > 0.5) {
      try { el.currentTime = pos; } catch {}
    }
    return true;
  }

  _play(el) {
    const result = el.play();
    if (result && result.catch) {
      result.catch((err) => {
        if (err && err.name === "NotAllowedError" && !this.blocked) {
          this.blocked = true;
          this.onBlocked(true);
        }
      });
    }
  }

  _leave(track) {
    track.leaving = true;
    track.target = 0;
    track.fade = FADE_S;
  }

  _drop(track) {
    track.el.pause();
    track.el.removeAttribute("src");
    track.el.load();
    this.tracks.delete(track.p.play_id);
  }

  // Volumes move towards their targets: fades in and out, and level changes without a jump.
  _tick() {
    if (this.timer) return;
    this.timer = setInterval(() => {
      let moving = false;
      for (const track of [...this.tracks.values()]) {
        const step = TICK_MS / 1000 / (track.fade || FADE_S);
        const target = this._clamp(track.target);
        const v = track.el.volume;
        if (Math.abs(v - target) > 0.001) {
          track.el.volume = v < target ? Math.min(target, v + step) : Math.max(target, v - step);
          moving = true;
        } else if (track.leaving) {
          this._drop(track);
        }
      }
      if (!moving) {
        clearInterval(this.timer);
        this.timer = null;
      }
    }, TICK_MS);
  }
}
