"""Builds the v3 keynote film: video/index.html + video/compositions/*.html.

Inputs (all real): video/storyboard.json (beats), video/assets/voice3/<beat>.wav (Gemini TTS,
loudness-normalised), video/data/live_telemetry.json (fresh live SIE run), video/data/ui_cues.json +
video/assets/ui/<beat>.mp4 (Playwright walkthrough). Every scene's length = its beats' voice + 0.45 s.

  python video/tools/build_v3.py durations   # write data/beat_durations.json (before recording)
  python video/tools/build_v3.py             # write the compositions
"""
from __future__ import annotations

import html
import json
import shutil
import subprocess
import sys
from pathlib import Path

V = Path(__file__).resolve().parents[1]
COMP = V / "compositions"
DATA = V / "data"
SB = json.loads((V / "storyboard.json").read_text(encoding="utf-8"))
BEATS = {b["beat_id"]: b for b in SB["beats"]}
BREATH = SB["breath_s"]
LEAD = 0.15
PRINCIPLES = [("Independent cross-checks", 72), ("One stage ablated at a time", 470), ("₹0.42 per case", 924)]

BG, PANEL, LINE, INK, MUTED = "#07090C", "#0F141A", "#1F2937", "#E9EEF2", "#8B98A5"
AMBER, TEAL, EMERALD, RED, HUD = "#F2B33D", "#2DD4BF", "#34D399", "#F87171", "#090C10"
W, H = 1920, 1080
STAGE_W = 1306  # 68% main stage; rail = 614
RAIL_X = 1306


def esc(s: str) -> str:
    return html.escape(s, quote=True)


def probe(p: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                         capture_output=True, text=True, check=True).stdout
    return float(out.strip())


def durations() -> dict[str, float]:
    d = {bid: round(probe(V / "assets" / "voice3" / f"{bid}.wav") + BREATH, 3) for bid in BEATS}
    (DATA / "beat_durations.json").write_text(json.dumps(d, indent=1), encoding="utf-8")
    return d


def word_time(bid: str, needle: str, dur: float) -> float:
    """Approximate when a phrase is spoken: character position in the line, scaled to the voice."""
    text = BEATS[bid]["text"]
    i = text.find(needle)
    if i < 0:
        raise KeyError(f"{needle!r} not in {bid}")
    return LEAD + (dur - BREATH) * (i / max(1, len(text)))


# ---------------------------------------------------------------- shared css / scene shell
BASE = f"""
#root{{position:absolute;inset:0;background:{BG};overflow:hidden;font-family:Inter,sans-serif;color:{INK}}}
#root .mono{{font-family:'JetBrains Mono',monospace;font-variant-numeric:tabular-nums}}
#root .callout{{position:absolute;left:72px;top:56px;font-weight:900;letter-spacing:.08em;font-size:30px;color:{INK};
  padding:10px 22px 10px 18px;border-left:6px solid {AMBER};background:rgba(7,9,12,.82);white-space:nowrap}}
#root .kicker{{font-weight:700;letter-spacing:.22em;font-size:20px;color:{AMBER};text-transform:uppercase}}
#root .rail{{position:absolute;left:{RAIL_X}px;top:0;width:{W - RAIL_X}px;height:{H}px;background:{HUD};border-left:1px solid {LINE}}}
#root .rail .rh{{position:absolute;left:28px;right:28px;top:30px;height:44px;display:flex;align-items:center;gap:14px;font-size:17px;color:{MUTED}}}
#root .rail .live{{display:flex;align-items:center;gap:10px;color:{EMERALD};font-weight:700;letter-spacing:.12em;font-size:16px}}
#root .rail .dot{{width:12px;height:12px;border-radius:50%;background:{EMERALD};box-shadow:0 0 12px {EMERALD}}}
#root .rail .badge{{margin-left:auto;border:1px solid {LINE};border-radius:6px;padding:4px 10px;font-size:14px;color:{INK};letter-spacing:.06em}}
#root .rail .meta{{position:absolute;left:28px;right:28px;top:84px;font-size:15px;color:{MUTED}}}
#root .rail .stage{{position:absolute;left:28px;top:122px;display:flex;gap:8px;flex-wrap:wrap;width:560px}}
#root .rail .pill{{font-size:14px;padding:5px 10px;border-radius:999px;border:1px solid {LINE};color:{MUTED};letter-spacing:.04em}}
#root .rail .win{{position:absolute;left:20px;right:20px;top:208px;bottom:118px;overflow:hidden;border-top:1px solid {LINE};border-bottom:1px solid {LINE}}}
#root .rail .list{{position:absolute;left:0;right:0;top:0}}
#root .rail .row{{position:absolute;left:0;right:0;height:56px;padding:6px 10px;font-size:15px;line-height:22px;color:#C9D3DC;border-left:3px solid transparent;opacity:0}}
#root .rail .row b{{color:{TEAL};font-weight:400}}
#root .rail .row i{{font-style:normal;color:{AMBER}}}
#root .rail .row .ok{{color:{EMERALD}}}
#root .rail .row .tg{{color:#fff;background:#1A2430;border-radius:4px;padding:0 6px}}
#root .rail .ft{{position:absolute;left:28px;right:28px;bottom:26px;height:72px;display:flex;align-items:center;justify-content:space-between}}
#root .rail .ft .lbl{{font-size:15px;color:{MUTED};letter-spacing:.08em}}
#root .rail .ft .big{{font-size:34px;font-weight:700;color:{INK}}}
#root .rail .note{{position:absolute;left:28px;right:28px;top:230px;font-size:17px;line-height:26px;color:{MUTED};opacity:0}}
"""


def scene(cid: str, css: str, body: str, js: str) -> str:
    return f"""<template>
  <style>{BASE}{css}</style>
  <div id="root" data-composition-id="{cid}" data-width="{W}" data-height="{H}">
{body}
  </div>
  <script>
    window.__timelines = window.__timelines || {{}};
    const tl = gsap.timeline({{ paused: true }});
{js}
    window.__timelines["{cid}"] = tl;
  </script>
</template>
"""


def fades(cid: str, dur: float, fin: float = 0.4, fout: float = 0.35) -> str:
    return (f'tl.fromTo("#{cid}-all",{{opacity:0}},{{opacity:1,duration:{fin},ease:"power1.out"}},0);\n'
            f'tl.to("#{cid}-all",{{opacity:0,duration:{fout},ease:"power1.in"}},{dur - fout - 0.02:.3f});\n')


def callout_js(cid: str, i: int, t_on: float, t_off: float) -> str:
    return (f'tl.fromTo("#{cid}-co{i}",{{opacity:0,x:-28}},{{opacity:1,x:0,duration:0.45,ease:"power3.out"}},{t_on:.3f});\n'
            f'tl.to("#{cid}-co{i}",{{opacity:0,x:-12,duration:0.3,ease:"power2.in"}},{t_off:.3f});\n')


# ---------------------------------------------------------------- telemetry
TEL = json.loads((DATA / "live_telemetry.json").read_text(encoding="utf-8"))
CALLS = TEL["calls"]
STAGE_ORDER = ["classify", "ocr", "translate", "redact", "extract", "photo_check", "match", "decide", "reply", "guard"]


def pick_rows(cases: list[str] | None = None, models: list[str] | None = None, limit: int = 40,
              bge_every: int = 6) -> list[dict]:
    rows, k = [], 0
    for c in CALLS:
        if cases and c["case"] not in cases:
            continue
        if models and c["model"] not in models:
            continue
        if c["model"] == "BAAI/bge-m3" and not models:
            k += 1
            if k % bge_every:
                continue
        rows.append(c)
    if len(rows) > limit:
        step = len(rows) / limit
        rows = [rows[int(i * step)] for i in range(limit)]
    return rows


def short_cost(x: float | None) -> str:
    return "$0" if not x else f"${x:.5f}"


def rail(cid: str, rows: list[dict], t0: float, t1: float, title: str, note: str | None = None,
         ticker: tuple[str, float] | None = None, win_bottom: int = 118) -> tuple[str, str]:
    """Black live-telemetry rail: rows appear between t0 and t1 (scene-local), newest at the bottom."""
    RH = 60
    VIS = (H - 208 - win_bottom) // RH
    body = [f'    <div id="{cid}-rail" class="rail">',
            (f'      <div class="rh"><span class="live"><span id="{cid}-dot" class="dot"></span>LIVE</span>'
            f'<span class="mono" style="color:{INK}">SIE Serverless telemetry</span>'
            f'<span class="badge mono">{esc(TEL["source_badge"])}</span></div>'),
            f'      <div class="meta mono">captured {TEL["captured_on"]} · {TEL["window"][0][:8]}–{TEL["window"][1][:8]} IST · C4 + C5</div>',
            '      <div class="stage">' + "".join(f'<span id="{cid}-st-{s}" class="pill mono">{s}</span>' for s in STAGE_ORDER) + "</div>",
            f'      <div class="win" style="bottom:{win_bottom}px"><div id="{cid}-list" class="list">']
    js = []
    for i, r in enumerate(rows):
        hit = " · cache" if r.get("cache_hit") else ""
        body.append(
            f'        <div id="{cid}-r{i}" class="row mono" style="top:{i * RH}px">[{r["ts"]}] POST /sie · <b>{esc(r["model"])}</b><br>'
            f'&nbsp;&nbsp;{r["stage"]} · <i>{r["latency_ms"]} ms</i> · <span class="ok">{esc(r["http"])}</span> · '
            f'{short_cost(r["cost_usd"])}{hit} · <span class="tg">{esc(r["tag"])}</span></div>')
    body.append("      </div></div>")
    if note:
        body.append(f'      <div id="{cid}-note" class="note">{note}</div>')
    tick_lbl, tick_to = ticker or ("RUNNING COST", sum((r["cost_usd"] or 0) for r in rows))
    body.append(f'      <div class="ft"><span class="lbl mono">{esc(tick_lbl)}</span><span id="{cid}-cost" class="big mono">$0.00000</span></div>')
    body.append("    </div>")
    js.append(f'tl.fromTo("#{cid}-dot",{{opacity:1}},{{opacity:0.25,duration:0.6,ease:"sine.inOut",yoyo:true,repeat:{int((t1 + 2) / 1.2)}}},0);')
    n = len(rows)
    if n:
        span = max(0.5, t1 - t0)
        for i, r in enumerate(rows):
            t = t0 + span * i / max(1, n)
            js.append(f'tl.fromTo("#{cid}-r{i}",{{opacity:0,x:16,borderLeftColor:"{TEAL}",backgroundColor:"rgba(45,212,191,.12)"}},'
                      f'{{opacity:1,x:0,duration:0.22,ease:"power2.out"}},{t:.3f});')
            js.append(f'tl.to("#{cid}-r{i}",{{borderLeftColor:"rgba(0,0,0,0)",backgroundColor:"rgba(0,0,0,0)",duration:0.5}},{t + 0.3:.3f});')
            if i >= VIS:
                js.append(f'tl.to("#{cid}-list",{{y:{-(i - VIS + 1) * RH},duration:0.22,ease:"power2.out"}},{t:.3f});')
            st = r["stage"] if r["stage"] in STAGE_ORDER else None
            if st:
                js.append(f'tl.set("#{cid} .stage .pill",{{color:"{MUTED}",borderColor:"{LINE}",backgroundColor:"rgba(0,0,0,0)"}},{t:.3f});'
                          .replace(f"#{cid} .stage", f"#{cid}-rail .stage"))
                js.append(f'tl.set("#{cid}-st-{st}",{{color:"#06110F",borderColor:"{TEAL}",backgroundColor:"{TEAL}"}},{t:.3f});')
        js.append(f'const {cid.replace("-", "_")}_c={{v:0}};')
        js.append(f'tl.to({cid.replace("-", "_")}_c,{{v:{tick_to},duration:{span:.3f},ease:"none",onUpdate:()=>{{'
                  f'document.querySelector("#{cid}-cost").textContent="$"+{cid.replace("-", "_")}_c.v.toFixed(5);}}}},{t0:.3f});')
    if note:
        js.append(f'tl.fromTo("#{cid}-note",{{opacity:0}},{{opacity:1,duration:0.4}},{t0:.3f});')
    return "\n".join(body), "\n".join("    " + j for j in js)


# ---------------------------------------------------------------- scenes
def s_hook(cid: str, d: float) -> tuple[str, str, str]:
    bubbles = [("customer", "Bill attached. Name on it: Harprit Kaur", 0.18), ("crew", "Inverter sticker photo, a bit blurry 🙏", 0.36),
               ("crew", "Panels: SOLARX SX-M550-MONO", 0.54), ("customer", "Please use my NEW bank account for the subsidy", 0.72)]
    css = f"""
#{cid}-ph{{position:absolute;left:72px;top:170px;width:1040px;height:600px;border-radius:22px;overflow:hidden;border:1px solid {LINE}}}
#{cid}-ph img{{position:absolute;left:0;top:0;width:1040px;height:571px;object-fit:cover}}
#{cid}-cr{{position:absolute;left:72px;top:786px;font-size:16px;color:{MUTED}}}
#{cid}-wa{{position:absolute;left:1170px;top:170px;width:680px;height:600px;border-radius:22px;background:#0B141A;border:1px solid {LINE}}}
#{cid}-wa .hd{{height:64px;border-bottom:1px solid #1E2A30;display:flex;align-items:center;padding:0 24px;font-size:22px;font-weight:700;color:#DDE6EA}}
#{cid} .bub{{position:absolute;left:24px;max-width:560px;font-size:24px;line-height:32px;padding:14px 18px;border-radius:14px;opacity:0}}
#{cid} .customer{{background:#1F2C33;color:#E9EEF2}}
#{cid} .crew{{background:#005C4B;color:#E9EEF2;left:auto;right:24px}}
#{cid} .who{{display:block;font-size:18px;color:#D5E6E0;margin-bottom:2px;letter-spacing:.04em}}
#{cid}-q{{position:absolute;left:72px;top:880px;font-size:46px;font-weight:900;letter-spacing:-.01em}}
#{cid}-q span{{color:{AMBER}}}
""".replace(f"#{cid} ", "#root ")
    body = [f'    <div id="{cid}-all" style="position:absolute;inset:0">',
            f'    <div id="{cid}-ph"><img id="{cid}-img" src="assets/images/rooftop-mehsana-wide.jpg" alt=""></div>',
            f'    <div id="{cid}-cr">Photo: rooftop solar in Mehsana, Gujarat · Nizil Shah, Wikimedia Commons, CC BY-SA 4.0</div>',
            f'    <div id="{cid}-wa"><div class="hd">Installer WhatsApp · Case files</div>']
    for i, (who, txt, _f) in enumerate(bubbles):
        body.append(f'      <div id="{cid}-b{i}" class="bub {who}" style="top:{96 + i * 122}px"><span class="who">{who}</span>{esc(txt)}</div>')
    body += ["    </div>", f'    <div id="{cid}-q">Panels up. <span>₹78,000 subsidy stuck.</span></div>',
             f'    <div id="{cid}-co0" class="callout">PANELS UP. SUBSIDY STUCK.</div>', "    </div>"]
    js = [f'tl.fromTo("#{cid}-img",{{scale:1.0,x:0,y:0}},{{scale:1.16,x:-40,y:-10,duration:{d:.2f},ease:"none"}},0);']
    for i, (_w, _t, f) in enumerate(bubbles):
        js.append(f'tl.fromTo("#{cid}-b{i}",{{opacity:0,y:18,scale:.97}},{{opacity:1,y:0,scale:1,duration:0.45,ease:"back.out(1.6)"}},{d * f:.2f});')
    js.append(f'tl.fromTo("#{cid}-q",{{opacity:0,y:20}},{{opacity:1,y:0,duration:0.6,ease:"power3.out"}},{word_time("b01", "but their", d):.2f});')
    js.append(callout_js(cid, 0, 0.5, d - 0.6))
    js.append(f'tl.set("#{cid}-all",{{opacity:1}},0);')
    js.append(f'tl.to("#{cid}-all",{{opacity:0,duration:0.35,ease:"power1.in"}},{d - 0.37:.3f});')
    return css, "\n".join(body), "\n".join("    " + j for j in js)


def s_scale(cid: str, d: float) -> tuple[str, str, str]:
    stats = [("65.26 lakh", "homes benefiting (2 Nov 2026)", 6526, " lakh", 2), ("₹75,021 Cr", "scheme outlay", 75021, " Cr", 0),
             ("₹35,800 Cr", "subsidy transferred", 35800, " Cr", 0), ("19.1 GW", "rooftop capacity commissioned", 191, " GW", 1)]
    cfa = [("1 kW", "₹30,000"), ("2 kW", "₹60,000"), ("3 kW+", "₹78,000 cap")]
    probs = ["Name spelled 3 ways", "Serial unreadable", "Module not on ALMM", "Bank account swapped"]
    css = f"""
#root .st{{position:absolute;top:210px;width:400px;height:250px;border-radius:18px;background:{PANEL};border:1px solid {LINE};padding:34px 30px}}
#root .st .n{{font-size:64px;font-weight:900;letter-spacing:-.02em;color:{INK}}}
#root .st .l{{font-size:22px;color:{MUTED};margin-top:10px}}
#root .cfa{{position:absolute;top:520px;width:540px;height:120px;border-radius:16px;border:1px solid {LINE};padding:22px 28px}}
#root .cfa .k{{font-size:22px;color:{MUTED}}} #root .cfa .v{{font-size:40px;font-weight:900;color:{AMBER};margin-top:4px}}
#root .pb{{position:absolute;top:720px;height:64px;padding:0 26px;border-radius:999px;border:2px solid {RED};color:#FFD8D8;font-size:26px;font-weight:700;display:flex;align-items:center}}
#root .src{{position:absolute;left:96px;bottom:44px;font-size:17px;color:{MUTED}}}
#root .ttl{{position:absolute;left:96px;top:120px}}
"""
    body = [f'    <div id="{cid}-all" style="position:absolute;inset:0">',
            '    <div class="ttl kicker">PM Surya Ghar: Muft Bijli Yojana</div>']
    for i, (_n, lbl, _v, _u, _dp) in enumerate(stats):
        body.append(f'    <div id="{cid}-s{i}" class="st" style="left:{96 + i * 436}px"><div id="{cid}-n{i}" class="n mono">0</div><div class="l">{esc(lbl)}</div></div>')
    for i, (k, v) in enumerate(cfa):
        body.append(f'    <div id="{cid}-c{i}" class="cfa" style="left:{96 + i * 584}px"><div class="k">CFA subsidy · {k}</div><div class="v mono">{v}</div></div>')
    x = 96
    for i, p in enumerate(probs):
        body.append(f'    <div id="{cid}-p{i}" class="pb" style="left:{x}px">{esc(p)}</div>')
        x += 40 + 15 * len(p) + 52
    body += ['    <div class="src">Sources: PIB factsheet, 13 Nov 2026 · MNRE CFA guidelines · docs/PM_SURYA_GHAR_SCHEME.md</div>',
             f'    <div id="{cid}-co0" class="callout">65.26 LAKH HOMES</div>', "    </div>"]
    js = []
    for i, (txt, _l, v, u, dp) in enumerate(stats):
        t = 0.3 + i * 0.35
        js.append(f'tl.fromTo("#{cid}-s{i}",{{opacity:0,y:30}},{{opacity:1,y:0,duration:0.5,ease:"power3.out"}},{t:.2f});')
        pre = "₹" if txt.startswith("₹") else ""
        val = "(o.v/100).toFixed(2)" if dp == 2 else ("(o.v/10).toFixed(1)" if dp == 1 else "Math.round(o.v).toLocaleString('en-IN')")
        js.append(f'{{const o={{v:0}};tl.to(o,{{v:{v},duration:1.4,ease:"power2.out",onUpdate:()=>{{document.querySelector("#{cid}-n{i}").textContent="{pre}"+{val}+"{u}";}}}},{t:.2f});}}')
    for i in range(3):
        js.append(f'tl.fromTo("#{cid}-c{i}",{{opacity:0,y:24}},{{opacity:1,y:0,duration:0.45,ease:"power3.out"}},{2.2 + i * 0.3:.2f});')
    tp = word_time("b02", "misspelled", d)
    for i in range(4):
        js.append(f'tl.fromTo("#{cid}-p{i}",{{opacity:0,scale:.9}},{{opacity:1,scale:1,duration:0.35,ease:"back.out(2)"}},{tp + i * 0.75:.2f});')
    js.append(callout_js(cid, 0, 0.4, d - 0.6))
    for i in range(4):
        js.append(f'tl.to("#{cid}-s{i}",{{y:-8,duration:{d - 2.5:.2f},ease:"sine.inOut"}},2.0);')
    for i in range(3):
        js.append(f'tl.to("#{cid}-c{i}",{{y:-6,duration:{d - 4.2:.2f},ease:"sine.inOut"}},3.7);')
    js.append(fades(cid, d))
    return css, "\n".join(body), "\n".join("    " + j for j in js)


def s_intro(cid: str, d: float) -> tuple[str, str, str]:
    css = f"""
#root .nm{{position:absolute;left:0;right:0;top:250px;text-align:center;font-size:132px;font-weight:900;letter-spacing:-.03em}}
#root .nm span{{color:{AMBER}}}
#root .by{{position:absolute;left:0;right:0;top:430px;text-align:center;font-size:34px;color:#C9D3DC}}
#root .eq{{position:absolute;left:0;right:0;top:580px;display:flex;justify-content:center;align-items:center;gap:56px}}
#root .eq .a{{font-size:92px;font-weight:900;color:{TEAL}}} #root .eq .b{{font-size:92px;font-weight:900;color:{AMBER}}}
#root .eq .m{{font-size:30px;color:{MUTED};letter-spacing:.2em}}
#root .eq small{{display:block;font-size:22px;color:{MUTED};font-weight:400;text-align:center;letter-spacing:0}}
"""
    body = f"""    <div id="{cid}-all" style="position:absolute;inset:0">
    <div id="{cid}-nm" class="nm">Surya <span>Desk</span></div>
    <div id="{cid}-by" class="by">Swarit Sharma · Team BilotaAI (Solo Developer)</div>
    <div class="eq"><div id="{cid}-a" class="a mono">₹0.42<small>SIE per case ($0.005)</small></div><div id="{cid}-m" class="m">PROTECTS</div><div id="{cid}-b" class="b mono">₹78,000<small>subsidy per home</small></div></div>
    <div id="{cid}-co0" class="callout">₹0.42 PROTECTS ₹78,000</div>
    </div>"""
    t = word_time("b03", "forty-two", d)
    js = [f'tl.fromTo("#{cid}-nm",{{opacity:0,y:30,scale:1.06}},{{opacity:1,y:0,scale:1,duration:0.9,ease:"power3.out"}},0.2);',
          f'tl.fromTo("#{cid}-by",{{opacity:0,y:16}},{{opacity:1,y:0,duration:0.6,ease:"power2.out"}},{word_time("b03", "Swarit", d):.2f});',
          f'tl.fromTo("#{cid}-a",{{opacity:0,x:-40}},{{opacity:1,x:0,duration:0.5,ease:"power3.out"}},{t:.2f});',
          f'tl.fromTo("#{cid}-m",{{opacity:0}},{{opacity:1,duration:0.4}},{t + 0.6:.2f});',
          f'tl.fromTo("#{cid}-b",{{opacity:0,x:40}},{{opacity:1,x:0,duration:0.5,ease:"power3.out"}},{word_time("b03", "protecting", d):.2f});',
          f'tl.to("#{cid}-nm",{{scale:1.03,duration:{d - 1.2:.2f},ease:"none"}},1.1);',
          callout_js(cid, 0, word_time("b03", "forty-two", d) - 0.2, d - 0.6), fades(cid, d)]
    return css, body, "\n".join("    " + j for j in js)


def s_hud(cid: str, d: float, offs: dict[str, float], durs: dict[str, float]) -> tuple[str, str, str]:
    """Act 2: full-stage black telemetry window (C4 then C5) + live verdict cards."""
    c4 = pick_rows(["C4"], limit=72, bge_every=7)
    c5 = pick_rows(["C5"], limit=40, bge_every=7)
    rows = c4 + c5
    RH, VIS = 31, 22
    c4_cost = TEL["cases"]["C4"]["cost_usd"]
    c5_cost = TEL["cases"]["C5"]["cost_usd"]
    t_c5 = offs["b05"] + word_time("b05", "Case five", durs["b05"])
    t0, t_end = 0.8, d - 1.6
    css = f"""
#root .term{{position:absolute;left:60px;top:150px;width:1160px;height:870px;background:{HUD};border:1px solid {LINE};border-radius:16px;overflow:hidden}}
#root .term .bar{{height:52px;border-bottom:1px solid {LINE};display:flex;align-items:center;gap:12px;padding:0 20px;font-size:16px;color:{MUTED}}}
#root .term .bar .l{{width:13px;height:13px;border-radius:50%;background:#2A323C}}
#root .term .win{{position:absolute;left:0;right:0;top:100px;bottom:70px;overflow:hidden}}
#root .term .hdr{{position:absolute;left:22px;right:22px;top:64px;font-size:14px;color:{MUTED};letter-spacing:.1em;white-space:pre}}
#root .term .row{{position:absolute;left:22px;right:22px;height:{RH}px;font-size:16px;line-height:{RH}px;white-space:pre;color:#C9D3DC;opacity:0}}
#root .term .row b{{font-weight:400;color:{TEAL}}} #root .term .row i{{font-style:normal;color:{AMBER}}} #root .term .row u{{text-decoration:none;color:{EMERALD}}}
#root .term .ft{{position:absolute;left:22px;right:22px;bottom:0;height:64px;border-top:1px solid {LINE};display:flex;align-items:center;gap:30px;font-size:18px;color:{MUTED}}}
#root .term .ft .v{{color:{INK};font-size:26px;font-weight:700}}
#root .live{{display:flex;align-items:center;gap:10px;color:{EMERALD};font-weight:700;letter-spacing:.12em}}
#root .dot{{width:12px;height:12px;border-radius:50%;background:{EMERALD};box-shadow:0 0 12px {EMERALD}}}
#root .vc{{position:absolute;left:1250px;width:610px;border-radius:14px;background:{PANEL};border:1px solid {LINE};padding:18px 22px;opacity:0}}
#root .vc .r{{font-size:16px;color:{MUTED};letter-spacing:.06em}}
#root .vc .s{{font-size:28px;font-weight:900;margin-top:4px}}
#root .vc .c{{font-size:18px;color:#C9D3DC;margin-top:4px}}
#root .hold{{border-left:6px solid {AMBER}}} #root .fraud{{border-left:6px solid {RED}}} #root .ask{{border-left:6px solid {TEAL}}}
#root .tot{{position:absolute;left:1250px;top:880px;width:610px;height:140px;border-radius:14px;border:1px solid {EMERALD};background:rgba(52,211,153,.08);padding:20px 24px;opacity:0}}
#root .tot .a{{font-size:44px;font-weight:900;color:{INK}}} #root .tot .b{{font-size:18px;color:{MUTED};margin-top:4px}}
#root .vh{{position:absolute;left:1250px;top:150px;font-size:18px;color:{MUTED};letter-spacing:.16em}}
"""
    hdr = f"{'TIME (IST)':<16}{'CASE':<6}{'STAGE':<13}{'SIE SERVERLESS MODEL':<44}{'LATENCY':>9}  {'HTTP':<8}{'COST':>9}  RESULT"
    body = [f'    <div id="{cid}-all" style="position:absolute;inset:0">',
            (f'    <div class="term"><div class="bar"><span class="l"></span><span class="l"></span><span class="l"></span>'
            f'<span class="live" style="margin-left:14px"><span id="{cid}-dot" class="dot"></span>LIVE</span>'
            f'<span class="mono" style="color:{INK}">POST /sie · Superlinked SIE Serverless</span>'
            f'<span class="mono" style="margin-left:auto">{esc(TEL["source_badge"])} · captured {TEL["captured_on"]} · replayed ~6×</span></div>'),
            f'      <div class="hdr mono">{esc(hdr)}</div><div class="win"><div id="{cid}-list" style="position:absolute;left:0;right:0;top:0">']
    for i, r in enumerate(rows):
        model = r["model"] if len(r["model"]) <= 42 else r["model"][:41] + "…"
        cost = short_cost(r["cost_usd"])
        line = (f'[{r["ts"]}]  {r["case"]:<5} {r["stage"]:<12} <b>{esc(model):<43}</b><i>{r["latency_ms"]:>6} ms</i>  '
                f'<u>{"200 OK":<8}</u>{cost:>9}  {esc(r["tag"])}{" ·cache" if r["cache_hit"] else ""}')
        body.append(f'        <div id="{cid}-r{i}" class="row mono" style="top:{i * RH}px">{line}</div>')
    body.append("      </div></div>")
    body.append(f'      <div class="ft mono"><span>CASE</span><span id="{cid}-case" class="v">C4</span><span>CALLS</span>'
                f'<span id="{cid}-calls" class="v">0</span><span>COST</span><span id="{cid}-cost" class="v">$0.00000</span>'
                f'<span id="{cid}-inr" style="margin-left:auto">≈ ₹0.00</span></div></div>')
    cards = [("MOD-ALMM", "HOLD", "ALMM_NOT_LISTED · SOLARX SX-M550-MONO → no match", "hold", "approved list"),
             ("MOD-DCR-DECLARED", "HOLD", "DCR_MISSING", "hold", "DCR declaration"),
             ("DOC-CONSUMER-NO", "HOLD", "METER_NUMBER_SWAP", "hold", "meter number"),
             ("DOC-BANK-CHANGE", "FRAUD HOLD", "BANK_ACCOUNT_CHANGED · fraud_flag · approval pending", "fraud", "Case five")]
    body.append('    <div class="vh mono">LIVE VERDICTS · rules/claims</div>')
    for i, (rid, st, code, k, _cue) in enumerate(cards):
        col = RED if k == "fraud" else AMBER
        body.append(f'    <div id="{cid}-v{i}" class="vc {k}" style="top:{196 + i * 160}px"><div class="r mono">{"C5" if k == "fraud" else "C4"} · {rid}</div>'
                    f'<div class="s" style="color:{col}">{st}</div><div class="c mono">{esc(code)}</div></div>')
    body.append(f'    <div id="{cid}-tot" class="tot"><div class="a mono">{TEL["total_calls"]} calls · {len(TEL["models_called"])} models</div>'
                f'<div class="b mono">${TEL["total_cost_usd"]:.4f} metered for both cases · ≈ $0.005 / ₹0.42 per case</div></div>')
    body += [f'    <div id="{cid}-co0" class="callout" style="top:60px">REAL CALLS. REAL TIMESTAMPS.</div>',
             f'    <div id="{cid}-co1" class="callout" style="top:60px">SOLARX: BLOCKED · BANK SWAP: FRAUD HOLD</div>',
             f'    <div id="{cid}-co2" class="callout" style="top:60px">350 CALLS · 11 MODELS · $0.010</div>', "    </div>"]
    js = [f'tl.fromTo("#{cid}-dot",{{opacity:1}},{{opacity:0.25,duration:0.6,ease:"sine.inOut",yoyo:true,repeat:{int(d / 0.6)}}},0);']
    # C4 rows stream until "Case five", C5 rows after
    n4, n5 = len(c4), len(c5)
    t4a, t4b = t0, t_c5 - 0.3
    t5a, t5b = t_c5, t_end
    times = [t4a + (t4b - t4a) * i / n4 for i in range(n4)] + [t5a + (t5b - t5a) * i / n5 for i in range(n5)]
    for i, t in enumerate(times):
        js.append(f'tl.fromTo("#{cid}-r{i}",{{opacity:0,color:"#FFFFFF"}},{{opacity:1,color:"#C9D3DC",duration:0.5,ease:"power1.out"}},{t:.3f});')
        if i >= VIS:
            js.append(f'tl.to("#{cid}-list",{{y:{-(i - VIS + 1) * RH},duration:0.18,ease:"power1.out"}},{t:.3f});')
    # counters: calls and cost are cumulative over ALL calls of that case (rows shown are a sample)
    js.append('const k4={c:0,v:0},k5={c:0,v:0};')
    js.append(f'tl.to(k4,{{c:{TEL["cases"]["C4"]["calls"]},v:{c4_cost},duration:{t4b - t4a:.3f},ease:"none",onUpdate:()=>{{'
              f'document.querySelector("#{cid}-calls").textContent=Math.round(k4.c);document.querySelector("#{cid}-cost").textContent="$"+k4.v.toFixed(5);'
              f'document.querySelector("#{cid}-inr").textContent="≈ ₹"+(k4.v*85).toFixed(2);}}}},{t4a:.3f});')
    js.append(f'tl.set("#{cid}-case",{{textContent:"C5"}},{t5a:.3f});')
    js.append(f'tl.to(k5,{{c:{TEL["cases"]["C5"]["calls"]},v:{c5_cost},duration:{t5b - t5a:.3f},ease:"none",onUpdate:()=>{{'
              f'document.querySelector("#{cid}-calls").textContent=Math.round(k5.c);document.querySelector("#{cid}-cost").textContent="$"+k5.v.toFixed(5);'
              f'document.querySelector("#{cid}-inr").textContent="≈ ₹"+(k5.v*85).toFixed(2);}}}},{t5a:.3f});')
    b5 = offs["b05"]
    cue_t = [word_time("b05", "approved list", durs["b05"]), word_time("b05", "DCR", durs["b05"]),
             word_time("b05", "meter number", durs["b05"]), word_time("b05", "fraud hold", durs["b05"])]
    for i, ct in enumerate(cue_t):
        js.append(f'tl.fromTo("#{cid}-v{i}",{{opacity:0,x:60}},{{opacity:1,x:0,duration:0.45,ease:"power3.out"}},{b5 + ct:.3f});')
    js.append(f'tl.fromTo("#{cid}-tot",{{opacity:0,y:20}},{{opacity:1,y:0,duration:0.5,ease:"power3.out"}},{offs["b06"] + 0.2:.3f});')
    js.append(callout_js(cid, 0, 0.4, offs["b05"] - 0.3))
    js.append(callout_js(cid, 1, offs["b05"] + 0.1, offs["b06"] - 0.3))
    js.append(callout_js(cid, 2, offs["b06"] + 0.1, d - 0.5))
    js.append(fades(cid, d))
    return css, "\n".join(body), "\n".join("    " + j for j in js)


MODELS = {
 "ch1": ("Perception", "5 models", [
  ("google/siglip-so400m-patch14-384", "SigLIP", "Zero-shot photo & document typing", "Plain-text labels, no fine-tuning · 103/104 types right, live", "SigLIP"),
  ("zai-org/GLM-OCR", "GLM-OCR", "Reads bill, Aadhaar, passbook, nameplate fields", "Built for phone photos (Docling cut: not PDFs) · 238/238 fields, live", "GLM-OCR"),
  ("lightonai/LightOnOCR-2-1B", "LightOnOCR-2", "Independent second read of serials", "Two OCRs disagree → ask, don't guess (C3)", "LightOnOCR"),
  ("IDEA-Research/grounding-dino-base", "Grounding DINO", "Boxes every panel, counts modules", "Boxes suffice, lighter than SAM 3 · 15/16 counts, live", "Grounding DINO"),
  ("google/owlv2-base-patch16-ensemble", "OWLv2", "Second-detector ablation", "Boxed whole arrays: asked on 16/16 → DINO ships alone", "OWLv2")],
  [("Module count · DINO only", 15, 16, "shipped"), ("DINO + OWLv2 agreement", 0, 16, "asked 16/16")]),
 "ch2": ("Language & Privacy", "4 models", [
  ("openai/whisper-large-v3-turbo", "Whisper large-v3-turbo", "Hindi & Hinglish voice notes → text", "Parakeet: European languages only, no Hindi", "Whisper"),
  ("google/madlad400-3b-mt", "MADLAD-400", "hi ↔ en working copy + back-translation", "EN→HI kept the ask 2/3 vs Hy-MT2 1/3 (T00)", "MADLAD"),
  ("tencent/Hy-MT2-1.8B", "Hy-MT2", "Kept as the measured benchmark", "Turned “kilowatt” into “kilogram” · voice-note count 2/4 vs 1/4 (open)", "Hy-MT2"),
  ("superlinked/pii-redact", "PII Redact", "Masks Aadhaar, phone, account no., names", "Runs before any generation · scan_pii = 0", "PII-redact")],
  [("EN→HI ask kept · MADLAD", 2, 3, "shipped"), ("EN→HI ask kept · Hy-MT2", 1, 3, "benchmark")]),
 "ch3": ("Matching & Extraction", "4 models", [
  ("knowledgator/gliclass-instruct-large-v1.0", "GLiClass", "WhatsApp message intent", "Zero-shot scores we can threshold, no LLM drift", "GLiClass"),
  ("fastino/gliner2-large-v1", "GLiNER2", "Consumer no., load, IFSC, serials", "Typed character spans = provenance for every field", "GLiNER2"),
  ("BAAI/bge-m3", "BGE-M3", "Multilingual retrieval: names, ALMM catalogue", "Calibrated score: C2 “H. K. Sandhu” 0.899 < 0.90 → ask", "BGE-M3"),
  ("Qwen/Qwen3-Reranker-0.6B", "Qwen3-Reranker", "Re-scores the top-20 shortlist", "ALMM top-1 16/16 vs 15/16 embedding-only", "Qwen3 reranker")],
  [("ALMM top-1 · BGE-M3 → reranker", 16, 16, "shipped"), ("ALMM top-1 · embedding only", 15, 16, "ablation")]),
 "ch4": ("Reasoning & Guard", "2 models", [
  ("Qwen/Qwen3.8-27B-FP8", "Qwen3.8-27B · thinking off", "EN + HI quotes and polite asks", "Phrases rule-verified facts only; an unverified number → template · 10/10 quotes", "Qwen3.8"),
  ("Qwen/Qwen3Guard-Gen-4B", "Qwen3Guard-Gen-4B", "Independent check of every outgoing message", "Blocked 2/2 bait texts (T00) · 30/30 clean replies passed", "Qwen3Guard")],
  [("Guard · bait blocked (T00)", 2, 2, "caught"), ("Guard · clean replies passed", 30, 30, "0 false blocks")]),
}
CH_INDEX = {"ch1": (1, 5), "ch2": (6, 9), "ch3": (10, 13), "ch4": (14, 15)}


def s_chapter(cid: str, d: float, bid: str) -> tuple[str, str, str]:
    name, count, cards, bars = MODELS[cid]
    first, _last = CH_INDEX[cid]
    rows = pick_rows(models=BEATS[bid]["telemetry"]["models"], limit=14) if BEATS[bid]["telemetry"]["models"] else []
    missing = [m for m, *_ in cards if not any(c["model"] == m for c in CALLS)]
    note = None
    if missing:
        note = ("<span style='color:#E9EEF2'>Not called in the C4/C5 run:</span><br>" + "<br>".join(f"· {esc(m)}" for m in missing)
                + "<br><br>Verified live on 7 Dec 2026 (D-015); numbers from the live eval and ablations.")
    card_h = {5: 116, 4: 140, 2: 180}[len(cards)]
    gap = 10 if len(cards) == 5 else 14
    top0 = 196
    css = f"""
#root .ch{{position:absolute;left:72px;top:112px;display:flex;align-items:baseline;gap:18px}}
#root .ch .t{{font-size:44px;font-weight:900}} #root .ch .c{{font-size:22px;color:{MUTED}}}
#root .card{{position:absolute;left:72px;width:1170px;height:{card_h}px;border-radius:14px;background:{PANEL};border:1px solid {LINE};overflow:hidden;opacity:0}}
#root .card .n{{position:absolute;left:0;top:0;bottom:0;width:72px;background:#141B23;display:flex;align-items:center;justify-content:center;font-size:30px;font-weight:900;color:{AMBER}}}
#root .card .id{{position:absolute;left:96px;top:16px;font-size:18px;color:{TEAL}}}
#root .card .nm{{position:absolute;left:96px;top:{40 if card_h < 120 else 44}px;font-size:30px;font-weight:900}}
#root .card .job{{position:absolute;left:600px;top:{14 if card_h < 120 else 20}px;right:24px;font-size:22px;color:{INK}}}
#root .card .why{{position:absolute;left:600px;top:{52 if card_h < 150 else 70}px;right:24px;font-size:20px;line-height:28px;color:#AAB6C2}}
#root .card .job em, #root .card .why em{{font-style:normal;color:{MUTED};font-size:15px;letter-spacing:.14em;margin-right:10px}}
#root .bars{{position:absolute;left:72px;right:{W - STAGE_W + 64}px;bottom:52px;height:{150 if len(cards) >= 4 else 230}px}}
#root .bar{{position:absolute;left:0;right:0;height:56px}}
#root .bar .l{{position:absolute;left:0;top:0;width:430px;font-size:20px;color:{INK}}}
#root .bar .tr{{position:absolute;left:440px;right:180px;top:4px;height:26px;border-radius:6px;background:#17202A}}
#root .bar .f{{position:absolute;left:0;top:0;bottom:0;border-radius:6px;transform-origin:0 50%}}
#root .bar .v{{position:absolute;right:0;top:0;width:170px;text-align:right;font-size:22px;font-weight:700}}
#root .on{{border-color:{TEAL} !important;box-shadow:0 0 0 1px {TEAL},0 0 30px rgba(45,212,191,.18)}}
"""
    body = [f'    <div id="{cid}-all" style="position:absolute;inset:0">',
            f'    <div class="ch"><span class="kicker">Chapter {list(MODELS).index(cid) + 1} / 4</span><span class="t">{name}</span><span class="c">{count}</span></div>']
    for i, (mid, nm, job, why, _cue) in enumerate(cards):
        body.append(f'    <div id="{cid}-k{i}" class="card" style="top:{top0 + i * (card_h + gap)}px"><div class="n mono">{first + i}</div>'
                    f'<div class="id mono">{esc(mid)}</div><div class="nm">{esc(nm)}</div>'
                    f'<div class="job"><em>JOB</em>{esc(job)}</div><div class="why"><em>WHY</em>{esc(why)}</div></div>')
    body.append('    <div class="bars">')
    for i, (lbl, a, b, tag) in enumerate(bars):
        col = TEAL if i == 0 else "#5B6B7A"
        body.append(f'      <div class="bar" style="top:{i * 62}px"><div class="l">{esc(lbl)}</div><div class="tr"><div id="{cid}-f{i}" class="f" style="width:{100 * a / b:.1f}%;background:{col}"></div></div>'
                    f'<div class="v mono" style="color:{col if i == 0 else INK}">{a}/{b} <span style="font-size:15px;color:{MUTED};font-weight:400">{esc(tag)}</span></div></div>')
    body.append("    </div>")
    body.append(f'    <div id="{cid}-co0" class="callout" style="top:40px;font-size:24px">{esc(BEATS[bid]["callout"])}</div>')
    rb, rj = rail(cid, rows, 0.6, d - 1.2, f"{name} models", note=note if not rows else None,
                  ticker=("THESE CALLS · COST", sum((r["cost_usd"] or 0) for r in rows)),
                  win_bottom=330 if (rows and note) else 118)
    if rows and note:
        rb = rb.replace('<div class="ft">', f'<div id="{cid}-note" class="note" style="top:auto;bottom:120px;height:196px;font-size:16px;line-height:23px">{note}</div><div class="ft">', 1)
        rj += f'\n    tl.fromTo("#{cid}-note",{{opacity:0}},{{opacity:1,duration:0.4}},1.0);'
    body.append(rb)
    body.append("    </div>")
    js = []
    prev = 0.15
    for i, (_m, _n, _j, _w, cue) in enumerate(cards):
        try:
            t = max(0.4, word_time(bid, cue, d) - 0.25)
        except KeyError:  # on screen only (not named aloud): follow the previous card
            t = prev + 0.9
        prev = t
        js.append(f'tl.fromTo("#{cid}-k{i}",{{opacity:0,x:-40}},{{opacity:1,x:0,duration:0.5,ease:"power3.out"}},{t:.3f});')
        js.append(f'tl.call(()=>{{}},[],{t:.3f});')
        js.append(f'tl.fromTo("#{cid}-k{i}",{{borderColor:"{TEAL}",boxShadow:"0 0 0 1px {TEAL}, 0 0 30px rgba(45,212,191,.25)"}},'
                  f'{{borderColor:"{LINE}",boxShadow:"0 0 0 0px rgba(0,0,0,0), 0 0 0px rgba(0,0,0,0)",duration:1.6,ease:"power1.out"}},{t + 0.5:.3f});')
    tb = d * 0.55
    for i in range(len(bars)):
        js.append(f'tl.fromTo("#{cid}-f{i}",{{scaleX:0}},{{scaleX:1,duration:1.0,ease:"power3.out"}},{tb + i * 0.35:.3f});')
    js.append(callout_js(cid, 0, 0.3, d - 0.6))
    js.append(rj.strip())
    js.append(fades(cid, d))
    return css, "\n".join(body), "\n".join("    " + j if not j.startswith("    ") else j for j in js)


def s_why(cid: str, d: float) -> tuple[str, str, str]:
    proofs = [("PIXEL BOX", "Grounding DINO · [412, 188, 96, 141]", "box"), ("CHARACTER SPAN", "GLiNER2 · consumer_no chars 118–130", "span"),
              ("CALIBRATED SCORE", "BGE-M3 · 0.899 vs 0.90 bar → ask", "score")]
    css = f"""
#root .mono1{{position:absolute;left:72px;top:190px;width:560px;height:560px;border-radius:24px;background:#1A1F26;border:1px solid {LINE};
  display:flex;align-items:center;justify-content:center;font-size:40px;font-weight:900;color:{MUTED};text-align:center;line-height:1.2}}
#root .tile{{position:absolute;width:132px;height:132px;border-radius:14px;background:{PANEL};border:1px solid {LINE};display:flex;align-items:center;justify-content:center;
  font-size:15px;font-weight:700;color:{TEAL};text-align:center;padding:8px;opacity:0}}
#root .pf{{position:absolute;left:800px;width:440px;height:128px;border-radius:14px;border:1px solid {LINE};background:{PANEL};padding:18px 22px;opacity:0}}
#root .pf .k{{font-size:16px;color:{AMBER};letter-spacing:.16em}} #root .pf .v{{font-size:21px;margin-top:8px;line-height:1.3}}
#root .pr{{position:absolute;top:700px;height:56px;padding:0 22px;border-radius:28px;border:1px solid {TEAL};color:{TEAL};
  font-size:20px;font-weight:700;display:flex;align-items:center;opacity:0}}
#root .q{{position:absolute;left:72px;top:110px;font-size:44px;font-weight:900}}
"""
    names = ["SigLIP", "GLM-OCR", "LightOnOCR-2", "Grounding DINO", "OWLv2", "Whisper", "MADLAD-400", "Hy-MT2", "PII Redact",
             "GLiClass", "GLiNER2", "BGE-M3", "Qwen3 Reranker", "Qwen3.8", "Qwen3Guard"]
    body = [f'    <div id="{cid}-all" style="position:absolute;inset:0">',
            f'    <div id="{cid}-q" class="q">15 specialists, not one frontier model</div>',
            f'    <div id="{cid}-mono" class="mono1">one frontier LLM<br><span style="font-size:24px;font-weight:400">opaque · self-graded</span></div>']
    for i, n in enumerate(names):
        x, y = 72 + (i % 5) * 148, 190 + (i // 5) * 148
        body.append(f'    <div id="{cid}-t{i}" class="tile" style="left:{x}px;top:{y}px">{esc(n)}</div>')
    for i, (k, v, _c) in enumerate(proofs):
        body.append(f'    <div id="{cid}-p{i}" class="pf" style="top:{190 + i * 148}px"><div class="k mono">{k}</div><div class="v mono">{esc(v)}</div></div>')
    for i, (txt, x) in enumerate(PRINCIPLES):
        body.append(f'    <div id="{cid}-r{i}" class="pr" style="left:{x}px">{esc(txt)}</div>')
    body.append(f'    <div id="{cid}-co0" class="callout" style="top:40px;font-size:24px">AUDITABLE BY DESIGN</div>')
    rb, rj = rail(cid, pick_rows(limit=14, bge_every=12), 0.5, d - 1.0, "all stages, C4 + C5")
    body += [rb, "    </div>"]
    tsplit = word_time("b07", "Each returns", d)
    js = [f'tl.fromTo("#{cid}-q",{{opacity:0,y:16}},{{opacity:1,y:0,duration:0.5}},0.2);',
          f'tl.fromTo("#{cid}-mono",{{opacity:0,scale:.94}},{{opacity:1,scale:1,duration:0.6,ease:"power3.out"}},0.3);',
          f'tl.to("#{cid}-mono",{{opacity:0,scale:1.08,duration:0.5,ease:"power2.in"}},{tsplit:.2f});']
    for i in range(15):
        js.append(f'tl.fromTo("#{cid}-t{i}",{{opacity:0,scale:.6}},{{opacity:1,scale:1,duration:0.4,ease:"back.out(2)"}},{tsplit + 0.2 + i * 0.07:.2f});')
    tp = word_time("b07", "a box", d)
    for i in range(3):
        js.append(f'tl.fromTo("#{cid}-p{i}",{{opacity:0,x:-30}},{{opacity:1,x:0,duration:0.45,ease:"power3.out"}},{tp + i * 0.8:.2f});')
    for i in range(len(PRINCIPLES)):
        js.append(f'tl.fromTo("#{cid}-r{i}",{{opacity:0,y:14}},{{opacity:1,y:0,duration:0.4,ease:"power3.out"}},{min(tp + 2.6 + i * 0.5, d - 1.2):.2f});')
    js += [callout_js(cid, 0, tp - 0.3, d - 0.6), rj.strip(), fades(cid, d)]
    return css, "\n".join(body), "\n".join("    " + j if not j.startswith("    ") else j for j in js)


def s_privacy(cid: str, d: float, offs: dict[str, float], durs: dict[str, float]) -> tuple[str, str, str]:
    """Act 4: compartmentalised chambers; pii-redact gate masks tokens before any downstream model."""
    chambers = [("SigLIP", "sees: one image → its type"), ("GLM-OCR", "sees: one document crop"),
                ("GLiNER2", "sees: redacted text"), ("BGE-M3", "sees: one name string"),
                ("Qwen3.8", "sees: verified, redacted facts"), ("Qwen3Guard", "sees: one draft message")]
    # synthetic values (test-range Aadhaar starting 1/0, no +91 prefix) so tools/scan_pii.py stays at 0
    toks = [("Aadhaar", "1821 6630 9184", "XXXX XXXX 9184"), ("Mobile", "98000 00751", "XXXXX XX751"),
            ("A/c no.", "0810 0045 7762", "XXXX XXXX 7762"), ("Name", "Harpreet Kaur Sandhu", "[PERSON]")]
    t13 = offs["b13"]
    css = f"""
#root .dos{{position:absolute;left:72px;top:190px;width:400px;height:640px;border-radius:20px;background:{PANEL};border:1px solid {LINE};padding:26px}}
#root .dos .h{{font-size:22px;font-weight:900}} #root .dos .s{{font-size:16px;color:{MUTED};margin-top:4px}}
#root .tk{{position:absolute;left:26px;width:348px;height:96px;border-radius:12px;background:#141B23;border:1px solid {LINE};padding:14px 18px}}
#root .tk .k{{font-size:15px;color:{MUTED};letter-spacing:.12em}} #root .tk .v{{position:absolute;left:18px;top:44px;font-size:26px;color:{INK}}}
#root .tk .m{{position:absolute;left:18px;top:44px;font-size:26px;color:{EMERALD};opacity:0}}
#root .gate{{position:absolute;left:540px;top:170px;width:120px;height:680px;border-radius:16px;border:2px solid {EMERALD};background:rgba(52,211,153,.07)}}
#root .gate .l{{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%) rotate(-90deg);white-space:nowrap;font-size:22px;font-weight:700;color:{EMERALD};letter-spacing:.1em}}
#root .cham{{position:absolute;left:730px;width:500px;height:92px;border-radius:14px;border:1px solid {LINE};background:{PANEL};padding:14px 22px;opacity:0}}
#root .cham .n{{font-size:26px;font-weight:900}} #root .cham .s{{font-size:19px;color:#AAB6C2;margin-top:2px}}
#root .pk{{position:absolute;width:26px;height:18px;border-radius:4px;background:{AMBER};box-shadow:0 0 14px {AMBER};opacity:0}}
#root .shield{{position:absolute;left:72px;top:170px;width:1160px;height:700px;border-radius:28px;background:#0B1013;border:2px solid {EMERALD};opacity:0;padding:46px 56px}}
#root .shield .t{{font-size:44px;font-weight:900}} #root .shield .t span{{color:{EMERALD}}}
#root .shield .it{{margin-top:26px;font-size:28px;line-height:40px;color:#D5DEE6;display:flex;gap:18px;align-items:flex-start;opacity:0}}
#root .shield .it b{{color:{EMERALD};font-weight:900;min-width:30px}}
#root .shield .it small{{display:block;font-size:19px;color:{MUTED}}}
"""
    body = [f'    <div id="{cid}-all" style="position:absolute;inset:0">',
            f'    <div id="{cid}-dos" class="dos"><div class="h">Customer dossier</div><div class="s">synthetic · WhatsApp trail</div>']
    for i, (k, v, m) in enumerate(toks):
        body.append(f'      <div class="tk" style="top:{100 + i * 122}px"><div class="k mono">{k}</div><div id="{cid}-tv{i}" class="v mono">{esc(v)}</div><div id="{cid}-tm{i}" class="m mono">{esc(m)}</div></div>')
    body.append("    </div>")
    body.append(f'    <div id="{cid}-gate" class="gate"><div class="l mono">superlinked/pii-redact</div></div>')
    for i, (n, s) in enumerate(chambers):
        body.append(f'    <div id="{cid}-c{i}" class="cham" style="top:{170 + i * 116}px"><div class="n">{n}</div><div class="s">{esc(s)}</div></div>')
    for i in range(8):
        body.append(f'    <div id="{cid}-pk{i}" class="pk"></div>')
    items = [("Stateless calls", "each call gets one input and returns one result"),
             ("One network module, test-enforced", "src/surya/sie_client.py · tests/test_no_network.py"),
             ("No portal egress", "every form stamped MOCK · nothing submitted"),
             ("Self-hostable", "open-source SIE (Apache-2.0) can run in an Indian VPC")]
    body.append(f'    <div id="{cid}-sh" class="shield"><div class="t">Private <span>by structure</span></div>')
    for i, (a, b) in enumerate(items):
        body.append(f'      <div id="{cid}-it{i}" class="it"><b>✓</b><div>{esc(a)}<small class="mono">{esc(b)}</small></div></div>')
    body.append("    </div>")
    body.append(f'    <div id="{cid}-co0" class="callout" style="top:60px">NO MODEL SEES THE FULL DOSSIER.</div>')
    body.append(f'    <div id="{cid}-co1" class="callout" style="top:60px">STATELESS · ONE EGRESS · NO PORTAL</div>')
    rows = pick_rows(models=["superlinked/pii-redact"], limit=11)
    rb, rj = rail(cid, rows, 0.8, t13 - 0.5, "pii-redact calls", ticker=("PII-REDACT · COST", sum((r["cost_usd"] or 0) for r in rows)))
    body += [rb, "    </div>"]
    tg = word_time("b12", "PII-redact", durs["b12"])
    js = [f'tl.fromTo("#{cid}-dos",{{opacity:0,x:-30}},{{opacity:1,x:0,duration:0.5}},0.2);',
          f'tl.fromTo("#{cid}-gate",{{opacity:0,scaleY:.6}},{{opacity:1,scaleY:1,duration:0.6,ease:"power3.out"}},0.5);']
    for i in range(6):
        js.append(f'tl.fromTo("#{cid}-c{i}",{{opacity:0,x:30}},{{opacity:1,x:0,duration:0.4,ease:"power3.out"}},{0.8 + i * 0.25:.2f});')
    for i in range(4):
        t = tg - 0.4 + i * 0.35
        js.append(f'tl.to("#{cid}-tv{i}",{{opacity:0,duration:0.25}},{t:.2f});')
        js.append(f'tl.fromTo("#{cid}-tm{i}",{{opacity:0}},{{opacity:1,duration:0.3}},{t + 0.15:.2f});')
    # packets: dossier → gate → one chamber each (never all to one model)
    for i in range(8):
        y0 = 250 + (i % 4) * 122
        tgt = 170 + (i % 6) * 116 + 37
        t = 1.4 + i * ((t13 - 3.0) / 8)
        js.append(f'tl.fromTo("#{cid}-pk{i}",{{opacity:0,x:470,y:{y0}}},{{opacity:1,x:588,y:{y0},duration:0.5,ease:"power1.in"}},{t:.2f});')
        js.append(f'tl.to("#{cid}-pk{i}",{{x:712,y:{tgt},backgroundColor:"{EMERALD}",boxShadow:"0 0 14px {EMERALD}",duration:0.6,ease:"power2.out"}},{t + 0.5:.2f});')
        js.append(f'tl.to("#{cid}-pk{i}",{{opacity:0,duration:0.25}},{t + 1.15:.2f});')
        js.append(f'tl.set("#{cid}-c{i % 6}",{{borderColor:"{EMERALD}"}},{t + 1.05:.2f});')
        js.append(f'tl.to("#{cid}-c{i % 6}",{{borderColor:"{LINE}",duration:0.9}},{t + 1.07:.2f});')
    js.append(f'tl.to(["#{cid}-dos","#{cid}-gate"' + "".join(f',"#{cid}-c{i}"' for i in range(6)) + f'],{{opacity:0,duration:0.4}},{t13 - 0.2:.2f});')
    js.append(f'tl.fromTo("#{cid}-sh",{{opacity:0,scale:.96}},{{opacity:1,scale:1,duration:0.6,ease:"power3.out"}},{t13 + 0.1:.2f});')
    keys = ["stateless", "one test-enforced", "government portal", "open-source"]
    for i, k in enumerate(keys):
        js.append(f'tl.fromTo("#{cid}-it{i}",{{opacity:0,x:-20}},{{opacity:1,x:0,duration:0.4}},{t13 + max(0.5, word_time("b13", k, durs["b13"]) - 0.2):.2f});')
    js += [callout_js(cid, 0, 0.3, t13 - 0.3), callout_js(cid, 1, t13 + 0.1, d - 0.6), rj.strip(), fades(cid, d)]
    return css, "\n".join(body), "\n".join("    " + j if not j.startswith("    ") else j for j in js)


UI_PATH = {"b14": "/Inferathon/", "b15": "/Inferathon/runs/report/index.html", "b16": "/Inferathon/runs/report/index.html",
           "b17": "/Inferathon/runs/report/index.html#verify", "b18": "/Inferathon/runs/report/index.html#verify",
           "b19": "/Inferathon/runs/report/index.html#comms", "b20": "/Inferathon/runs/report/index.html#trace"}
UPATHS = sorted({*UI_PATH.values(), "/Inferathon/scheme.html", "/Inferathon/guide.html", "/Inferathon/runs/report/C5.html"})
PUNCH = {  # cue → zoom factor (camera punch-in on the cue's rect)
    "drag_roof": 1.22, "rescue": 1.45, "quote": 1.25, "c2": 1.45, "c5_after": 1.4, "trace": 1.12,
    "comms": 1.2, "scale": 1.3, "preset_5kw": 1.22,
}


def s_ui(cid: str, d: float, beats: list[str], offs: dict[str, float], durs: dict[str, float]) -> tuple[str, str, str]:
    cues = json.loads((DATA / "ui_cues.json").read_text(encoding="utf-8"))
    CW, CH = cues["clip"]["w"], cues["clip"]["h"]
    fx, fy = 33, 118  # clip origin on stage
    css = f"""
#root .win{{position:absolute;left:{fx - 1}px;top:{fy - 52}px;width:{CW + 2}px;height:{CH + 53}px;border-radius:14px;border:1px solid {LINE};background:#0D1117;overflow:hidden}}
#root .win .bar{{position:absolute;left:0;right:0;top:0;height:52px;background:#161B22;display:flex;align-items:center;gap:10px;padding:0 18px}}
#root .win .bar .l{{width:13px;height:13px;border-radius:50%;background:#2A323C}}
#root .win .url{{margin-left:18px;height:32px;flex:1;border-radius:8px;background:#0D1117;color:#C9D3DC;font-size:16px;display:flex;align-items:center;padding:0 14px}}
#root .vp{{position:absolute;left:{fx}px;top:{fy}px;width:{CW}px;height:{CH}px;overflow:hidden}}
#root .cam{{position:absolute;left:0;top:0;width:{CW}px;height:{CH}px;transform-origin:0 0}}
#root .cam video{{position:absolute;left:0;top:0;width:{CW}px;height:{CH}px}}
#root .callout{{left:{fx + 24}px;top:{fy + CH - 84}px;font-size:26px;background:rgba(7,9,12,.9)}}
#root .pp{{position:relative;display:inline-block;width:760px;height:20px}}
#root .up{{position:absolute;left:0;top:0;opacity:0;white-space:nowrap;color:{MUTED}}}
"""
    body = [f'    <div id="{cid}-all" style="position:absolute;inset:0">',
            ('    <div class="win"><div class="bar"><span class="l"></span><span class="l"></span><span class="l"></span>'
            '<div class="url mono">swaritbkp.github.io<span class="pp">' + "".join(
                f'<span id="{cid}-u{i}" class="up">{esc(pth)}</span>' for i, pth in enumerate(UPATHS)) + '</span></div></div></div>'),
            f'    <div class="vp"><div id="{cid}-cam" class="cam">']
    for b in beats:
        body.append(f'      <video id="{cid}-v{b}" class="clip" src="assets/ui/{b}.mp4" muted playsinline data-start="{offs[b]:.3f}" '
                    f'data-duration="{durs[b]:.3f}" data-track-index="1"></video>')
    body.append("    </div></div>")
    for b in beats:
        body.append(f'    <div id="{cid}-co{b}" class="callout">{esc(BEATS[b]["callout"])}</div>')
    # one continuous rail across the walkthrough: rows per beat, filtered to what is on screen
    allrows, spans, used = [], [], set()
    for b in beats:
        tm = BEATS[b]["telemetry"] or {}
        n = 5 if tm.get("models") else 4
        rows = [r for r in pick_rows(cases=tm.get("cases"), models=tm.get("models") or None, limit=60, bge_every=9)
                if (r["ts"], r["model"]) not in used]
        rows = [rows[int(i * len(rows) / n)] for i in range(min(n, len(rows)))]
        used |= {(r["ts"], r["model"]) for r in rows}
        spans.append((offs[b] + 0.4, offs[b] + durs[b] - 0.6, len(rows)))
        allrows += rows
    rb, _rj = rail(cid, allrows, 0, 1, "rows follow what is on screen",
                   ticker=("SHOWN CALLS · COST", sum((r["cost_usd"] or 0) for r in allrows)))
    body += [rb, "    </div>"]
    js = []
    # rail rows: per-beat windows instead of one even spread
    RH, VIS = 60, 12
    k = 0
    for (a, z, n) in spans:
        for j in range(n):
            t = a + (z - a) * j / max(1, n)
            js.append(f'tl.fromTo("#{cid}-r{k}",{{opacity:0,x:16,borderLeftColor:"{TEAL}",backgroundColor:"rgba(45,212,191,.12)"}},'
                      f'{{opacity:1,x:0,duration:0.22,ease:"power2.out"}},{t:.3f});')
            js.append(f'tl.to("#{cid}-r{k}",{{borderLeftColor:"rgba(0,0,0,0)",backgroundColor:"rgba(0,0,0,0)",duration:0.5}},{t + 0.3:.3f});')
            if k >= VIS:
                js.append(f'tl.to("#{cid}-list",{{y:{-(k - VIS + 1) * RH},duration:0.22,ease:"power2.out"}},{t:.3f});')
            st = allrows[k]["stage"]
            if st in STAGE_ORDER:
                js.append(f'tl.set("#{cid}-rail .stage .pill",{{color:"{MUTED}",borderColor:"{LINE}",backgroundColor:"rgba(0,0,0,0)"}},{t:.3f});')
                js.append(f'tl.set("#{cid}-st-{st}",{{color:"#06110F",borderColor:"{TEAL}",backgroundColor:"{TEAL}"}},{t:.3f});')
            k += 1
    js.append(f'tl.fromTo("#{cid}-dot",{{opacity:1}},{{opacity:0.25,duration:0.6,ease:"sine.inOut",yoyo:true,repeat:{int(d / 0.6)}}},0);')
    js.append(f'const uc={{v:0}};tl.to(uc,{{v:{sum((r["cost_usd"] or 0) for r in allrows)},duration:{d - 1:.2f},ease:"none",onUpdate:()=>{{document.querySelector("#{cid}-cost").textContent="$"+uc.v.toFixed(5);}}}},0.4);')
    for b in beats:
        o = offs[b]
        js.append(callout_js(cid, b, o + 0.3, o + durs[b] - 0.5))  # type: ignore[arg-type]
    # url bar follows the page on screen: beat starts, the recorded page flashes, and the scheduled return
    ev = [(offs[b], UI_PATH[b]) for b in beats]
    for c in cues["cues"]:
        if c["beat"] in beats and c.get("url"):
            ev.append((offs[c["beat"]] + c["t"] - 0.6, "/Inferathon/" + c["url"]))
        if c["beat"] in beats and c["cue"] == "open_workbench":
            ev.append((offs[c["beat"]] + c["t"] + 0.6, "/Inferathon/runs/report/index.html"))
    for b in beats:
        for a in BEATS[b]["ui"]:
            if a["do"] == "goto_back":
                ev.append((offs[b] + a["at"] * durs[b] + 0.2, "/Inferathon/"))
    for t_ev, pth in sorted(ev):
        js.append(f'tl.set("#{cid}-all .up",{{opacity:0}},{max(0, t_ev):.3f});')
        js.append(f'tl.set("#{cid}-u{UPATHS.index(pth)}",{{opacity:1}},{max(0, t_ev):.3f});')
    # camera punch-ins from the recorded cue rects (non-overlapping: a punch hands straight over to the next)
    punches = []
    for c in cues["cues"]:
        if c["beat"] not in beats or c["cue"] not in PUNCH:
            continue
        r = c.get("panel") or c.get("rect_override") or c.get("rect")
        if not r:
            continue
        if c["cue"].startswith("drag") or c["cue"].startswith("preset"):
            sr = c["rect"]  # frame the sliders together with the three live options beside them
            r = {"x": 0.0, "y": max(0.0, sr["y"] - 0.42), "w": 0.8, "h": 0.6}
        z = PUNCH[c["cue"]]
        cx = (r["x"] + r["w"] / 2) * CW
        cy = (r["y"] + min(r["h"], 0.7) / 2) * CH
        x = max(min(0, CW / 2 - cx * z), CW - CW * z)
        y = max(min(0, CH / 2 - cy * z), CH - CH * z)
        t = offs[c["beat"]] + c["t"] + 0.15
        end = min(offs[c["beat"]] + durs[c["beat"]] - 0.4, t + 3.6)
        punches.append((t, end, z, x, y))
    punches.sort()
    for i, (t, end, z, x, y) in enumerate(punches):
        nxt = punches[i + 1][0] if i + 1 < len(punches) else 1e9
        if punches and i and t < punches[i - 1][0] + 0.95:
            continue  # previous punch still moving: skip this one
        js.append(f'tl.to("#{cid}-cam",{{scale:{z},x:{x:.1f},y:{y:.1f},duration:0.9,ease:"power3.inOut"}},{t:.3f});')
        if end + 0.8 < nxt - 0.02:
            js.append(f'tl.to("#{cid}-cam",{{scale:1,x:0,y:0,duration:0.8,ease:"power3.inOut"}},{max(end, t + 0.95):.3f});')
    js.append(f'tl.set("#{cid}-cam",{{scale:1,x:0,y:0}},0);')
    js.append(fades(cid, d, 0.35, 0.35))
    return css, "\n".join(body), "\n".join("    " + j for j in js)


def s_close(cid: str, d: float) -> tuple[str, str, str]:
    css = f"""
#root .nm{{position:absolute;left:96px;top:120px;font-size:96px;font-weight:900;letter-spacing:-.03em}} #root .nm span{{color:{AMBER}}}
#root .by{{position:absolute;left:100px;top:250px;font-size:30px;color:#C9D3DC}}
#root .kp{{position:absolute;top:340px;width:400px;height:170px;border-radius:18px;border:1px solid {LINE};background:{PANEL};padding:26px 28px;opacity:0}}
#root .kp .n{{font-size:56px;font-weight:900}} #root .kp .l{{font-size:20px;color:{MUTED};margin-top:6px}}
#root .ln{{position:absolute;left:96px;font-size:30px;color:{INK};opacity:0}} #root .ln b{{color:{TEAL};font-weight:400}}
#root .cmd{{position:absolute;left:96px;top:800px;width:1728px;height:84px;border-radius:14px;background:{HUD};border:1px solid {LINE};display:flex;align-items:center;padding:0 30px;font-size:26px;color:{EMERALD};opacity:0}}
#root .ft{{position:absolute;left:96px;bottom:60px;font-size:20px;color:{MUTED}}}
"""
    kp = [("238/238", "document fields read, live"), ("0/65", "wrong matches accepted"), ("9/9", "expected holds caught"), ("226", "tests green · scan_pii = 0")]
    body = [f'    <div id="{cid}-all" style="position:absolute;inset:0">',
            f'    <div id="{cid}-nm" class="nm">Surya <span>Desk</span></div>',
            f'    <div id="{cid}-by" class="by">Swarit Sharma · Team BilotaAI (Solo Developer)</div>']
    for i, (n, l) in enumerate(kp):
        body.append(f'    <div id="{cid}-k{i}" class="kp" style="left:{96 + i * 436}px"><div class="n mono">{n}</div><div class="l">{esc(l)}</div></div>')
    body += [f'    <div id="{cid}-l0" class="ln mono" style="top:580px"><b>▶</b> swaritbkp.github.io/Inferathon</div>',
             f'    <div id="{cid}-l1" class="ln mono" style="top:640px"><b>⌥</b> github.com/swaritbkp/Inferathon</div>',
             f'    <div id="{cid}-l2" class="ln" style="top:710px;font-size:24px;color:{MUTED}">Replay every case offline, no key, ~60 seconds:</div>',
             f'    <div id="{cid}-cmd" class="cmd mono">uv sync &amp;&amp; SIE_FIXTURES=live SIE_MODE=replay uv run surya demo --all</div>',
             '    <div class="ft">Superlinked × GeekRoom Infer-a-Thon · Track 1 · synthetic data · MOCK forms and messages only</div>', "    </div>"]
    js = [f'tl.fromTo("#{cid}-nm",{{opacity:0,y:20}},{{opacity:1,y:0,duration:0.6,ease:"power3.out"}},0.2);',
          f'tl.fromTo("#{cid}-by",{{opacity:0}},{{opacity:1,duration:0.5}},0.6);']
    keys = ["two hundred", "zero wrong", "every hold", "replays"]
    for i, k in enumerate(keys):
        js.append(f'tl.fromTo("#{cid}-k{i}",{{opacity:0,y:24}},{{opacity:1,y:0,duration:0.45,ease:"power3.out"}},{word_time("b21", k, d):.2f});')
    tr = word_time("b21", "every hold", d) + 0.4
    for i in range(3):
        js.append(f'tl.fromTo("#{cid}-l{i}",{{opacity:0,x:-16}},{{opacity:1,x:0,duration:0.4}},{tr + 0.2 + i * 0.3:.2f});')
    js.append(f'tl.fromTo("#{cid}-cmd",{{opacity:0,y:12}},{{opacity:1,y:0,duration:0.5}},{tr + 1.1:.2f});')
    js.append(f'tl.fromTo("#{cid}-nm",{{scale:1}},{{scale:1.02,duration:{d:.2f},ease:"none"}},0);')
    js.append(f'tl.to("#{cid}-all",{{opacity:0,duration:0.8}},{d - 0.85:.2f});')
    js.append(f'tl.fromTo("#{cid}-all",{{opacity:0}},{{opacity:1,duration:0.4}},0);')
    return css, "\n".join(body), "\n".join("    " + j for j in js)


# ---------------------------------------------------------------- assemble
GROUPS = [("hook", ["b01"]), ("scale", ["b02"]), ("intro", ["b03"]), ("hud", ["b04", "b05", "b06"]), ("why", ["b07"]),
          ("ch1", ["b08"]), ("ch2", ["b09"]), ("ch3", ["b10"]), ("ch4", ["b11"]), ("privacy", ["b12", "b13"]),
          ("ui", ["b14", "b15", "b16", "b17", "b18", "b19", "b20"]), ("close", ["b21"])]


def build() -> None:
    durs = durations()
    img = V / "assets" / "images"
    img.mkdir(parents=True, exist_ok=True)
    shutil.copy2(V.parent / "docs" / "submission" / "assets" / "rooftop-mehsana-wide.jpg", img / "rooftop-mehsana-wide.jpg")
    hosts, audios, t = [], [], 0.0
    timeline = []
    for cid, beats in GROUPS:
        offs, o = {}, 0.0
        for b in beats:
            offs[b] = round(o, 3)
            o += durs[b]
        d = round(o + (1.5 if cid == "close" else 0), 3)
        if cid == "hook":
            css, body, js = s_hook(cid, d)
        elif cid == "scale":
            css, body, js = s_scale(cid, d)
        elif cid == "intro":
            css, body, js = s_intro(cid, d)
        elif cid == "hud":
            css, body, js = s_hud(cid, d, offs, durs)
        elif cid == "why":
            css, body, js = s_why(cid, d)
        elif cid.startswith("ch"):
            css, body, js = s_chapter(cid, d, beats[0])
        elif cid == "privacy":
            css, body, js = s_privacy(cid, d, offs, durs)
        elif cid == "ui":
            css, body, js = s_ui(cid, d, beats, offs, durs)
        else:
            css, body, js = s_close(cid, d)
        (COMP / f"{cid}.html").write_text(scene(cid, css, body, js), encoding="utf-8")
        hosts.append(f'      <div id="{cid}" data-composition-id="{cid}" data-composition-src="compositions/{cid}.html" data-start="{t:.3f}" '
                     f'data-duration="{d:.3f}" data-track-index="1" data-track-kind="graphics" data-width="{W}" data-height="{H}"></div>')
        for b in beats:
            vd = round(probe(V / "assets" / "voice3" / f"{b}.wav"), 3)
            audios.append(f'      <audio id="vo-{b}" class="clip" src="assets/voice3/{b}.wav" data-start="{t + offs[b] + LEAD:.3f}" '
                          f'data-duration="{vd:.3f}" data-track-index="2" data-volume="1"></audio>')
            timeline.append({"beat": b, "scene": cid, "start": round(t + offs[b], 3), "voice_start": round(t + offs[b] + LEAD, 3), "dur": durs[b]})
        t += d
    total = round(t, 3)
    music = V / "assets" / "music" / "bed.wav"
    make_music(music, total)
    root = f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width={W}, height={H}" />
    <script src="https://cdn.jsdelivr.net/npm/gsap@3.14.2/dist/gsap.min.js"></script>
    <style>
      * {{ margin: 0; padding: 0; box-sizing: border-box; }}
      html, body {{ margin: 0; width: {W}px; height: {H}px; overflow: hidden; background: {BG}; }}
      #bg {{ position: absolute; inset: 0; background: {BG}; }}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{total:.3f}" data-width="{W}" data-height="{H}">
      <div id="bg"></div>
{chr(10).join(hosts)}
{chr(10).join(audios)}
      <audio id="music-bed" class="clip" src="assets/music/bed.wav" data-start="0" data-duration="{total:.3f}" data-track-index="3" data-volume="0.22" data-timeline-role="music"></audio>
    </div>
    <script>
      window.__timelines = window.__timelines || {{}};
      window.__timelines["main"] = gsap.timeline({{ paused: true }});
    </script>
  </body>
</html>
"""
    (V / "index.html").write_text(root, encoding="utf-8")
    (DATA / "film_timeline.json").write_text(json.dumps({"total": total, "beats": timeline}, indent=1), encoding="utf-8")
    write_script(timeline, total)
    print(f"total {total:.2f}s ({int(total // 60)}:{total % 60:04.1f})")


def mmss(s: float) -> str:
    return f"{int(s // 60):02d}:{int(s % 60):02d}"


CHAPTERS = [("b01", "Panels up, subsidy stuck"), ("b04", "Live proof: SIE Serverless telemetry (C4, C5)"),
            ("b07", "Why 15 specialist models"), ("b08", "Perception: SigLIP, GLM-OCR, LightOnOCR, DINO, OWLv2"),
            ("b09", "Language & privacy: Whisper, MADLAD, Hy-MT2, pii-redact"),
            ("b10", "Matching: GLiClass, GLiNER2, BGE-M3, Qwen3 reranker"), ("b11", "Reasoning & guard: Qwen3.8, Qwen3Guard"),
            ("b12", "Private by structure"), ("b14", "Landing page and workbench"), ("b15", "Design Studio"),
            ("b16", "C4 non-ALMM auto-rescue and bilingual quote"), ("b17", "C2 honest ask (0.899 vs 0.90)"),
            ("b18", "C5 bank-change fraud hold"), ("b19", "Bilingual comms and guardrails"), ("b20", "SIE trace and scale"),
            ("b21", "Close and offline replay")]


def write_script(timeline: list[dict], total: float) -> None:
    at = {x["beat"]: x for x in timeline}
    out = ["# Surya Desk: keynote demo film v3 (script)", "",
           (f"Runtime **{mmss(total)}** ({total:.1f} s) · 1920×1080 · 30 fps · voice: Gemini `{SB['voice']['model']}`, "
           f"prebuilt voice **{SB['voice']['voice']}**, style “{SB['voice']['style']}” (one short call per beat)."),
           ("By Swarit Sharma · Team BilotaAI (Solo Developer). Machine-readable contract: `video/storyboard.json`; "
           "build: `python video/tools/build_v3.py`; every number below is sourced in `storyboard.json → sources`."), ""]
    for act in SB["acts"]:
        a0 = at[act["beats"][0]]["start"]
        out += [f"## Act {act['act']} · {act['name']} ({mmss(a0)})", ""]
        for bid in act["beats"]:
            b = BEATS[bid]
            out.append(f"**{bid} · {mmss(at[bid]['start'])} · {at[bid]['dur']:.1f} s** · on screen: `{b['callout']}`  ")
            out.append(f"> {b['text']}  ")
            if b.get("tts_text"):
                out.append(f"<sub>spoken as: {b['tts_text']}</sub>  ")
            if b.get("visual"):
                out.append(f"Visual: {b['visual']}  ")
            if b.get("ui"):
                out.append("UI: " + " → ".join(a["do"] + (f" {a.get('id') or a.get('sel') or a.get('url') or a.get('text') or ''}".rstrip()) for a in b["ui"]) + "  ")
            out.append("")
    out += ["## YouTube chapters", "", "```"] + [f"{mmss(at[b]['start'])} {t}" for b, t in CHAPTERS] + ["```", ""]
    (V / "SCRIPT_V3.md").write_text("\n".join(out), encoding="utf-8")


def make_music(path: Path, total: float) -> None:
    """A quiet, slow ambient pad (A major add9), synthesised locally: no third-party audio."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and abs(probe(path) - total) < 0.05:
        return
    f = [110.0, 164.81, 220.0, 277.18, 329.63, 493.88]
    amp = [0.30, 0.22, 0.20, 0.12, 0.10, 0.05]
    expr = "+".join(f"{a}*sin(2*PI*{x}*t)*(0.75+0.25*sin(2*PI*{0.05 + 0.013 * i}*t+{i}))" for i, (x, a) in enumerate(zip(f, amp, strict=True)))
    af = (f"lowpass=f=1400,aecho=0.8:0.7:420|780:0.25|0.18,afade=t=in:st=0:d=3,afade=t=out:st={total - 4:.2f}:d=4,"
          f"loudnorm=I=-30:TP=-6:LRA=7")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"aevalsrc={expr}:s=48000:d={total:.3f}",
                    "-af", af, "-ar", "48000", "-ac", "2", str(path)], check=True)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "durations":
        print(json.dumps(durations(), indent=1))
    else:
        build()
