"""Writes video/index.html and video/compositions/*.html for the Surya Desk demo film.

Every screen in the film is a real capture (assets/shots/*.png from capture/capture.mjs,
assets/inputs/*.jpg = the synthetic C2 WhatsApp attachments) or the real CLI output
(capture/demo-live.txt). Run: python tools/build.py  (from video/)
"""
from __future__ import annotations

import html
import json
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMP = ROOT / "compositions"
LEAD = 0.2   # voice starts this long after its scene
TAIL = 0.25  # air after each line (scene = voice + ~0.45 s)

AMBER, INK, BG, TEAL = "#f2b33d", "#e9eef2", "#0d1117", "#0b2a2c"
SHOT = {  # plate sizes (px)
    "t1-c1": (1920, 1779), "t1-c5": (1920, 1864), "t1-whatif": (1920, 1805),
    "t2": (1920, 2272), "t3": (1920, 2104), "t4": (1920, 2400),
}


def vdur(vid: str) -> float:
    with wave.open(str(ROOT / "assets" / "voice" / f"{vid}.wav")) as w:
        return w.getnframes() / w.getframerate()


BASE_CSS = f"""
#root{{position:absolute;inset:0;background:{BG};overflow:hidden;font-family:Inter,sans-serif;color:{INK}}}
#root .cam{{position:absolute;left:0;top:0;transform-origin:0 0}}
#root .cam img{{position:absolute;left:0;top:0}}
#root .hl{{position:absolute;border:6px solid {AMBER};border-radius:16px;opacity:0}}
#root .tag{{position:absolute;background:{AMBER};color:#111;font-weight:700;font-size:26px;padding:6px 14px;border-radius:10px;opacity:0;white-space:nowrap}}
#root .chip{{position:absolute;left:96px;top:44px;background:rgba(13,17,23,.88);border:2px solid {AMBER};color:{AMBER};font-weight:900;letter-spacing:.14em;font-size:26px;padding:10px 22px;border-radius:999px}}
#root .cap{{position:absolute;left:96px;bottom:84px;max-width:1500px;background:rgba(13,17,23,.92);border-left:8px solid {AMBER};padding:20px 30px;font-size:40px;font-weight:700;line-height:1.25;opacity:0}}
#root .cap small{{display:block;font-size:26px;font-weight:400;color:#aab4be;margin-top:6px}}
"""

CAM_JS = """
const W=1920,H=1080;
const T=130,B=890; // frame band: below the chip, above the caption
function cam(r){const h=B-T;const s=Math.min(W/r[2],h/r[3]);return {scale:s,x:-r[0]*s+(W-r[2]*s)/2,y:T-r[1]*s+(h-r[3]*s)/2};}
"""


def scene_file(cid: str, css: str, body: str, js: str) -> str:
    return f"""<template>
  <style>{BASE_CSS}{css}</style>
  <div id="root" data-composition-id="{cid}" data-width="1920" data-height="1080">
{body}
  </div>
  <script>
    window.__timelines = window.__timelines || {{}};
    const tl = gsap.timeline({{ paused: true }});
{CAM_JS}
{js}
    window.__timelines["{cid}"] = tl;
  </script>
</template>
"""


def fade_io(cid: str, dur: float) -> str:
    return (f'tl.fromTo("#{cid}-all",{{opacity:0}},{{opacity:1,duration:0.35,ease:"power1.out"}},0);\n'
            f'tl.to("#{cid}-all",{{opacity:0,duration:0.3,ease:"power1.in"}},{dur - 0.32:.2f});\n')


def shot_scene(cid: str, dur: float, plate: str, chip: str, moves: list, boxes: list, caps: list) -> str:
    """moves: [(t, [x,y,w,h], seconds)]; boxes: [(id, [x,y,w,h], t_on, t_off, tag)];
    caps: [(t_on, t_off, text, small)]"""
    w, h = SHOT[plate]
    inner = [f'      <img id="{cid}-img" src="assets/shots/{plate}.png" width="{w}" height="{h}" alt="">']
    for bid, r, *_rest in boxes:
        inner.append(f'      <div id="{cid}-{bid}" class="hl" style="left:{r[0]}px;top:{r[1]}px;width:{r[2]}px;height:{r[3]}px"></div>')
    body = [f'    <div id="{cid}-all" style="position:absolute;inset:0">',
            f'    <div id="{cid}-cam" class="cam" style="width:{w}px;height:{h}px">', *inner, "    </div>"]
    for bid, r, _on, _off, tag in boxes:
        if tag:
            body.append(f'    <div id="{cid}-{bid}t" class="tag">{html.escape(tag)}</div>')
    body.append(f'    <div id="{cid}-mask" style="position:absolute;left:0;top:0;width:1920px;height:118px;background:linear-gradient({BG} 70%,rgba(13,17,23,0))"></div>')
    body.append(f'    <div id="{cid}-chip" class="chip">{chip}</div>')
    for i, (_on, _off, text, small) in enumerate(caps):
        sm = f"<small>{html.escape(small)}</small>" if small else ""
        body.append(f'    <div id="{cid}-cap{i}" class="cap">{html.escape(text)}{sm}</div>')
    body.append("    </div>")
    js = [f'const M={json.dumps([[t, r, d] for t, r, d in moves])};',
          f'tl.set("#{cid}-cam",cam(M[0][1]),0);',
          f'for(let i=1;i<M.length;i++) tl.to("#{cid}-cam",{{...cam(M[i][1]),duration:M[i][2],ease:"power2.inOut"}},M[i][0]);',
          # slow drift on the last framing so nothing freezes
          f'tl.to("#{cid}-cam",{{...(()=>{{const r=M[M.length-1][1];const c=[r[0]+r[2]*0.02,r[1]+r[3]*0.02,r[2]*0.96,r[3]*0.96];return cam(c);}})(),duration:{dur:.2f}-M[M.length-1][0]-M[M.length-1][2],ease:"none"}},M[M.length-1][0]+M[M.length-1][2]);']
    for bid, r, on, off, tag in boxes:
        js.append(f'tl.fromTo("#{cid}-{bid}",{{opacity:0,scale:1.06}},{{opacity:1,scale:1,duration:0.3,ease:"back.out(2)"}},{on});')
        js.append(f'tl.to("#{cid}-{bid}",{{opacity:0,duration:0.25}},{off});')
        if tag:
            js.append(f'tl.fromTo("#{cid}-{bid}t",{{opacity:0,y:10}},{{opacity:1,y:0,duration:0.3}},{on + 0.15});')
            js.append(f'tl.to("#{cid}-{bid}t",{{opacity:0,duration:0.25}},{off});')
    for i, (on, off, _t, _s) in enumerate(caps):
        js.append(f'tl.fromTo("#{cid}-cap{i}",{{opacity:0,x:-24}},{{opacity:1,x:0,duration:0.35,ease:"power3.out"}},{on});')
        js.append(f'tl.to("#{cid}-cap{i}",{{opacity:0,duration:0.25}},{off});')
    # tags follow their box on screen: place them under the camera each frame via onUpdate
    tagged = [(bid, r) for bid, r, _a, _b, tag in boxes if tag]
    if tagged:
        js.append(f'const TAGS={json.dumps(tagged)};')
        js.append(f'''tl.eventCallback("onUpdate",()=>{{const c=gsap.getProperty("#{cid}-cam");
  for(const [b,r] of TAGS){{const s=gsap.getProperty("#{cid}-cam","scale");const x=gsap.getProperty("#{cid}-cam","x"),y=gsap.getProperty("#{cid}-cam","y");
    gsap.set("#{cid}-"+b+"t",{{left:Math.min(1500,Math.max(40,x+r[0]*s)),top:Math.min(1000,y+(r[1]+r[3])*s+14)}});}}}});''')
    js.append(fade_io(cid, dur))
    return scene_file(cid, "", "\n".join(body), "\n".join("    " + j for j in js))


PLATE = {  # crop plates from capture/capture.mjs (px)
    "crop-options": (1211, 535), "crop-blueprint": (661, 636), "crop-finance": (528, 636),
    "crop-cases": (1685, 480), "crop-rescue": (397, 247), "crop-quote": (1211, 451),
    "crop-c5-before": (832, 617), "crop-c5-after": (832, 617), "crop-stack": (1685, 753),
    "deck-s5": (1280, 720), "crop-trace": (1685, 876), "crop-econ": (832, 769),
}


def plate_scene(cid: str, dur: float, chip: str, plates: list, caps: list) -> str:
    """plates: [(name, [x,y,w,h] box to fit in, t_on, t_off)]; caps: [(t_on, t_off, text, small)]"""
    body = [f'    <div id="{cid}-all" style="position:absolute;inset:0">']
    js = []
    for i, (name, (bx, by, bw, bh), on, off) in enumerate(plates):
        iw, ih = PLATE[name]
        sc = min(bw / iw, bh / ih)
        w, h = round(iw * sc), round(ih * sc)
        x, y = round(bx + (bw - w) / 2), round(by + (bh - h) / 2)
        body.append(f'    <div id="{cid}-p{i}" style="position:absolute;left:{x}px;top:{y}px;width:{w}px;height:{h}px;opacity:0">'
                    f'<img id="{cid}-i{i}" src="assets/shots/{name}.png" width="{w}" height="{h}" alt="" '
                    f'style="display:block;border-radius:14px;box-shadow:0 24px 60px rgba(0,0,0,.55)"></div>')
        js.append(f'tl.fromTo("#{cid}-p{i}",{{opacity:0,y:18}},{{opacity:1,y:0,duration:0.45,ease:"power3.out"}},{on});')
        js.append(f'tl.fromTo("#{cid}-i{i}",{{scale:1}},{{scale:1.03,duration:{max(0.5, off - on):.2f},ease:"none"}},{on});')
        if off < dur - 0.4:
            js.append(f'tl.to("#{cid}-p{i}",{{opacity:0,duration:0.3}},{off});')
    body.append(f'    <div id="{cid}-chip" class="chip">{chip}</div>')
    for i, (_on, _off, text, small) in enumerate(caps):
        sm = f"<small>{html.escape(small)}</small>" if small else ""
        body.append(f'    <div id="{cid}-cap{i}" class="cap">{html.escape(text)}{sm}</div>')
        js.append(f'tl.fromTo("#{cid}-cap{i}",{{opacity:0,x:-24}},{{opacity:1,x:0,duration:0.35,ease:"power3.out"}},{_on});')
        if _off < dur - 0.4:
            js.append(f'tl.to("#{cid}-cap{i}",{{opacity:0,duration:0.25}},{_off});')
    body.append("    </div>")
    js.append(fade_io(cid, dur))
    return scene_file(cid, "", "\n".join(body), "\n".join("    " + j for j in js))


def build() -> None:
    COMP.mkdir(exist_ok=True)
    ids = ["v01", "n02", "v03", "n04", "n05", "n06", "v07", "n08", "n09", "n10", "n11", "v13", "n14"]
    d = {v: vdur(v) for v in ids}
    dur = {v: round(LEAD + d[v] + TAIL, 2) for v in ids}
    dur["n14"] = round(dur["n14"] + 2.6, 2)

    def at(v, frac):  # time in scene where the voice is `frac` through its line
        return round(LEAD + d[v] * frac, 2)

    scenes: dict[str, str] = {}

    # s01 hook: the WhatsApp trail (real synthetic C2 chat + attachments)
    chat = [("Harpreet", "<attached: IMG-0001.jpg>  bill"), ("Harpreet", "<attached: IMG-0003.jpg>  passbook"),
            ("Harpreet", "bill aur passbook bhej diya hai ji"),
            ("Raju Crew", "Installed 6 modules pentaray 540 mono half cut, inverter INV3K-24-0092"),
            ("Raju Crew", "<attached: IMG-0004.jpg>  roof"), ("Raju Crew", "<attached: IMG-0005.jpg>  inverter"),
            ("Office", "<attached: IMG-0006.jpg>  DCR undertaking")]
    bub = "\n".join(
        f'      <div id="s01-m{i}" class="msg {"me" if who == "Office" else ""}"><b>{html.escape(who)}</b>{html.escape(t)}</div>'
        for i, (who, t) in enumerate(chat))
    pics = [("c2-1", 840, 110, -4), ("c2-3", 1340, 130, 3), ("c2-4", 850, 470, 2), ("c2-5", 1330, 480, -3), ("c2-6", 1090, 300, 1)]
    pimg = "\n".join(f'      <img id="s01-p{i}" class="pic" src="assets/inputs/{n}.jpg" style="left:{x}px;top:{y}px" alt="">'
                     for i, (n, x, y, _r) in enumerate(pics))
    css = f"""
#root .phone{{position:absolute;left:80px;top:110px;width:680px;height:860px;background:#0f1d1e;border:2px solid #2a3b3d;border-radius:28px;padding:26px;box-sizing:border-box}}
#root .phone h3{{margin:0 0 18px;font-size:28px;color:{AMBER}}}
#root .msg{{background:#1d2b2c;border-radius:14px;padding:12px 16px;margin:0 60px 12px 0;font-size:23px;line-height:1.3;opacity:0}}
#root .msg.me{{background:#24452f;margin:0 0 12px 60px}}
#root .msg b{{display:block;font-size:19px;color:#8fd3a7;margin-bottom:2px}}
#root .pic{{position:absolute;width:470px;border-radius:12px;box-shadow:0 20px 50px rgba(0,0,0,.6);opacity:0}}
#root .big{{position:absolute;left:820px;right:60px;top:880px;text-align:center;font-size:56px;font-weight:900;opacity:0;background:rgba(13,17,23,.92);padding:14px 0;border-radius:16px}}
#root .big span{{color:{AMBER}}}
"""
    body = f"""    <div id="v01-all" style="position:absolute;inset:0">
    <div class="phone"><h3>WhatsApp · C2 · Ludhiana (synthetic)</h3>
{bub}
    </div>
{pimg}
    <div id="s01-big" class="big"><span>₹78,000</span> subsidy, waiting on paperwork</div>
    </div>"""
    js = []
    for i in range(len(chat)):
        js.append(f'tl.fromTo("#s01-m{i}",{{opacity:0,y:16}},{{opacity:1,y:0,duration:0.3,ease:"power2.out"}},{0.6 + i * 0.9:.2f});')
    for i, (_n, _x, _y, rot) in enumerate(pics):
        js.append(f'tl.fromTo("#s01-p{i}",{{opacity:0,scale:0.85,rotation:0}},{{opacity:1,scale:1,rotation:{rot},duration:0.45,ease:"back.out(1.6)"}},{1.0 + i * 1.3:.2f});')
    js.append(f'tl.fromTo("#s01-big",{{opacity:0,y:20}},{{opacity:1,y:0,duration:0.4}},{at("v01", 0.42)});')
    js.append(fade_io("v01", dur["v01"]))
    scenes["v01"] = scene_file("v01", css, body, "\n".join("    " + j for j in js))

    # n02 title + attribution + ROI
    words = [("Design", 0.24), ("Quote", 0.3), ("Verify", 0.35), ("Protect", 0.52)]
    css = f"""
#root .t{{position:absolute;left:0;right:0;top:170px;text-align:center;font-size:150px;font-weight:900;letter-spacing:-.02em}}
#root .t span{{color:{AMBER}}}
#root .sub{{position:absolute;left:0;right:0;top:370px;text-align:center;font-size:40px;color:#c9d4de}}
#root .sub b{{color:{INK}}}
#root .row{{position:absolute;left:0;right:0;top:480px;display:flex;justify-content:center;gap:26px}}
#root .w{{font-size:64px;font-weight:900;padding:14px 34px;border:3px solid #2a3b3d;border-radius:18px;background:#121b22;opacity:0}}
#root .ar{{font-size:56px;color:{AMBER};align-self:center;opacity:0}}
#root .roi{{position:absolute;left:0;right:0;top:690px;display:flex;justify-content:center;align-items:baseline;gap:34px;opacity:0}}
#root .roi .a{{font-size:110px;font-weight:900;color:{AMBER}}}
#root .roi .m{{font-size:40px;color:#aab4be}}
#root .roi .b{{font-size:110px;font-weight:900}}
#root .roiL{{position:absolute;left:0;right:0;top:850px;text-align:center;font-size:30px;color:#aab4be;opacity:0}}
"""
    row = []
    for i, (w_, _f) in enumerate(words):
        if i:
            row.append(f'      <div id="s02-a{i}" class="ar">→</div>')
        row.append(f'      <div id="s02-w{i}" class="w">{w_}</div>')
    body = f"""    <div id="n02-all" style="position:absolute;inset:0;background:radial-gradient(circle at 50% 35%,{TEAL},{BG} 70%)">
    <div id="s02-t" class="t">Surya <span>Desk</span></div>
    <div id="s02-sub" class="sub">by <b>Swarit Sharma</b> · Team BilotaAI (Solo Developer)</div>
    <div class="row">
{chr(10).join(row)}
    </div>
    <div id="s02-roi" class="roi"><span class="a">₹0.42</span><span class="m">of SIE per case, protecting</span><span class="b">₹78,000</span></div>
    <div id="s02-roiL" class="roiL">$0.005 metered per case over ~175 calls on 15 Superlinked SIE models · ₹85/$</div>
    </div>"""
    js = ['tl.fromTo("#s02-t",{opacity:0,y:30},{opacity:1,y:0,duration:0.6,ease:"power3.out"},0.2);',
          'tl.fromTo("#s02-sub",{opacity:0},{opacity:1,duration:0.5},0.7);']
    for i, (_w, f) in enumerate(words):
        t = at("n02", f)
        if i:
            js.append(f'tl.fromTo("#s02-a{i}",{{opacity:0}},{{opacity:1,duration:0.2}},{t - 0.1:.2f});')
        js.append(f'tl.fromTo("#s02-w{i}",{{opacity:0,y:24,borderColor:"{AMBER}"}},{{opacity:1,y:0,borderColor:"#2a3b3d",duration:0.5,ease:"back.out(1.8)"}},{t});')
    js.append(f'tl.fromTo("#s02-roi",{{opacity:0,y:20}},{{opacity:1,y:0,duration:0.5,ease:"power3.out"}},{at("n02", 0.6)});')
    js.append(f'tl.fromTo("#s02-roiL",{{opacity:0}},{{opacity:1,duration:0.4}},{at("n02", 0.7)});')
    js.append(fade_io("n02", dur["n02"]))
    scenes["n02"] = scene_file("n02", css, body, "\n".join("    " + j for j in js))

    # s03 CLI: real output of `surya demo --all` on the recorded live fixtures
    out = (ROOT / "capture" / "demo-live.txt").read_text(encoding="utf-8").splitlines()
    cmd = "$env:SIE_MODE=\"replay\"; $env:SIE_FIXTURES=\"live\"; uv run surya demo --all"
    lines = "\n".join(
        f'      <div id="s03-l{i}" class="ln{" bad" if ln.startswith("XX") else (" ok" if ln.startswith("OK") else "")}">{html.escape(ln) or "&nbsp;"}</div>'
        for i, ln in enumerate(out))
    css = f"""
#root .term{{position:absolute;left:70px;top:150px;width:1780px;height:820px;background:#0a0e13;border:2px solid #2a3b3d;border-radius:18px;overflow:hidden}}
#root .bar{{height:44px;background:#161d25;display:flex;align-items:center;padding-left:18px;gap:10px}}
#root .dot{{width:14px;height:14px;border-radius:50%;background:#3a4652}}
#root .body{{padding:22px 28px;font-family:'JetBrains Mono',monospace;font-size:17.5px;line-height:1.75;color:#c9d4de}}
#root .cmd{{color:{AMBER};font-size:21px;margin-bottom:10px}}
#root .ln{{opacity:0;white-space:pre}}
#root .ok{{color:#7ee2a0}}
#root .bad{{color:#ffb86b}}
"""
    body = f"""    <div id="v03-all" style="position:absolute;inset:0">
    <div id="s03-chip" class="chip">ONE COMMAND · NO KEY</div>
    <div class="term"><div class="bar"><div class="dot"></div><div class="dot"></div><div class="dot"></div></div>
      <div class="body"><div class="cmd">PS&gt; <span id="s03-cmd" data-full="{html.escape(cmd)}"></span></div>
{lines}
      </div>
    </div>
    <div id="v03-cap0" class="cap" style="bottom:120px;left:auto;right:110px;max-width:760px">C2 differs from the answer key <small>live, its name match asks instead of guessing — shown, not hidden</small></div>
    </div>"""
    js = ['const full=document.getElementById("s03-cmd").dataset.full;const o={n:0};',
          'tl.to(o,{n:full.length,duration:2.0,ease:"none",onUpdate:()=>{document.getElementById("s03-cmd").textContent=full.slice(0,Math.round(o.n));}},0.4);']
    for i in range(len(out)):
        js.append(f'tl.fromTo("#s03-l{i}",{{opacity:0}},{{opacity:1,duration:0.12}},{2.7 + i * 0.42:.2f});')
    js.append(f'tl.fromTo("#v03-cap0",{{opacity:0,x:24}},{{opacity:1,x:0,duration:0.35}},{at("v03", 0.7)});')
    js.append(fade_io("v03", dur["v03"]))
    scenes["v03"] = scene_file("v03", css, body, "\n".join("    " + j for j in js))

    BAND = [80, 130, 1760, 700]
    scenes["n04"] = plate_scene("n04", dur["n04"], "DESIGN", [
        ("crop-options", BAND, 0.2, at("n04", 0.45)),
        ("crop-blueprint", [80, 130, 900, 700], at("n04", 0.48), dur["n04"]),
        ("crop-finance", [1010, 130, 830, 700], at("n04", 0.62), dur["n04"])],
        [(at("n04", 0.1), at("n04", 0.45), "Three costed options from cited rules", "sweet-spot · full bill offset · compact roof-safe"),
         (at("n04", 0.5), dur["n04"], "3-tier CFA, payback and a to-scale roof blueprint", "")])

    scenes["n05"] = plate_scene("n05", dur["n05"], "C4 · NON-ALMM AUTO-RESCUE", [
        ("crop-cases", BAND, 0.2, at("n05", 0.42)),
        ("crop-rescue", [360, 150, 1200, 660], at("n05", 0.45), dur["n05"])],
        [(at("n05", 0.12), at("n05", 0.42), "Verify holds C4: SOLARX SX-M550-MONO is not on the ALMM list", "no_match, never a guess"),
         (at("n05", 0.5), dur["n05"], "Design Studio rescues the quote with MOCK-0417", "BGE-M3 top-20 → Qwen3-Reranker")])

    scenes["n06"] = plate_scene("n06", dur["n06"], "BILINGUAL QUOTE", [
        ("crop-quote", BAND, 0.2, dur["n06"])],
        [(at("n06", 0.1), at("n06", 0.55), "Qwen3.8 drafts EN + HI · every number checked against the design", ""),
         (at("n06", 0.58), dur["n06"], "Qwen3Guard rates it · a quote commits money, so it waits", "one click prints a one-page EN + HI quote, stamped MOCK")])

    # s07 verify: the inputs, then the live score
    css = f"""
#root .doc{{position:absolute;top:190px;width:820px;border-radius:14px;box-shadow:0 20px 50px rgba(0,0,0,.6);opacity:0}}
#root .nm{{position:absolute;border:6px solid {AMBER};border-radius:12px;opacity:0}}
#root .nt{{position:absolute;font-size:44px;font-weight:900;color:{AMBER};opacity:0}}
#root .score{{position:absolute;left:0;right:0;top:250px;text-align:center;opacity:0}}
#root .score .n{{font-size:200px;font-weight:900;letter-spacing:-.03em}}
#root .score .vs{{font-size:56px;color:#aab4be}}
#root .score .ask{{display:inline-block;margin-top:30px;font-size:56px;font-weight:900;background:{AMBER};color:#111;padding:12px 36px;border-radius:16px}}
"""
    # name rows on the 1100x800 bill and 1100x740 passbook, scaled to 820 px wide
    sb, sp = 820 / 1100, 820 / 1100
    body = f"""    <div id="v07-all" style="position:absolute;inset:0">
    <div id="s07-chip" class="chip">VERIFY</div>
    <div id="s07-A" style="position:absolute;inset:0">
      <img id="s07-bill" class="doc" src="assets/inputs/c2-1.jpg" style="left:110px" alt="">
      <img id="s07-pass" class="doc" src="assets/inputs/c2-3.jpg" style="left:990px" alt="">
      <div id="s07-n1" class="nm" style="left:{110 + 45 * sb:.0f}px;top:{190 + 160 * sb:.0f}px;width:{460 * sb:.0f}px;height:{46 * sb:.0f}px"></div>
      <div id="s07-n2" class="nm" style="left:{990 + 45 * sp:.0f}px;top:{190 + 164 * sp:.0f}px;width:{430 * sp:.0f}px;height:{46 * sp:.0f}px"></div>
      <div id="s07-t1" class="nt" style="left:110px;top:820px">bill: HARPRIT KAUR</div>
      <div id="s07-t2" class="nt" style="left:990px;top:820px">passbook: H. K. Sandhu</div>
    </div>
    <div id="s07-B" class="score">
      <div><span id="s07-num" class="n">0.899</span> <span class="vs">vs a 0.90 bar</span></div>
      <div class="vs" style="margin-top:6px">live BGE-M3 · Aadhaar: Harpreet Kaur Sandhu</div>
      <div id="s07-ask" class="ask">ASK, DON'T GUESS</div>
    </div>
    <div id="v07-cap0" class="cap">The threshold was not tuned to pass our own demo <small>D-018 · the synthetic replay matches; live honestly asks</small></div>
    </div>"""
    js = ['tl.fromTo("#s07-bill",{opacity:0,x:-40},{opacity:1,x:0,duration:0.5,ease:"power3.out"},0.4);',
          f'tl.fromTo("#s07-n1",{{opacity:0}},{{opacity:1,duration:0.25}},{at("v07", 0.12)});',
          f'tl.fromTo("#s07-t1",{{opacity:0,y:12}},{{opacity:1,y:0,duration:0.3}},{at("v07", 0.12)});',
          f'tl.fromTo("#s07-pass",{{opacity:0,x:40}},{{opacity:1,x:0,duration:0.5,ease:"power3.out"}},{at("v07", 0.2)});',
          f'tl.fromTo("#s07-n2",{{opacity:0}},{{opacity:1,duration:0.25}},{at("v07", 0.27)});',
          f'tl.fromTo("#s07-t2",{{opacity:0,y:12}},{{opacity:1,y:0,duration:0.3}},{at("v07", 0.27)});',
          f'tl.to("#s07-A",{{opacity:0,y:-30,duration:0.4}},{at("v07", 0.42)});',
          f'tl.fromTo("#s07-B",{{opacity:0,scale:0.94}},{{opacity:1,scale:1,duration:0.5,ease:"power3.out"}},{at("v07", 0.46)});',
          f'tl.fromTo("#s07-ask",{{opacity:0,scale:0.8}},{{opacity:1,scale:1,duration:0.4,ease:"back.out(2)"}},{at("v07", 0.8)});',
          f'tl.fromTo("#v07-cap0",{{opacity:0,x:-24}},{{opacity:1,x:0,duration:0.35}},{at("v07", 0.88)});',
          fade_io("v07", dur["v07"])]
    scenes["v07"] = scene_file("v07", css, body, "\n".join("    " + j for j in js))

    scenes["n08"] = plate_scene("n08", dur["n08"], "PROTECT · C5", [
        ("crop-c5-before", [80, 140, 860, 680], 0.2, dur["n08"]),
        ("crop-c5-after", [980, 140, 860, 680], at("n08", 0.5), dur["n08"])],
        [(at("n08", 0.12), at("n08", 0.48), "A new bank account mid-claim: held, fraud flag", ""),
         (at("n08", 0.52), dur["n08"], "After the installer rejects it, the first account stays", "uv run surya approve C5 C5-A-bank-change --reject")])

    scenes["n09"] = plate_scene("n09", dur["n09"], "4-LAYER GUARDRAILS", [
        ("crop-stack", BAND, 0.2, dur["n09"])],
        [(at("n09", 0.35), dur["n09"], "Privacy first · cited rules · drafter + separate guard · human lock", "Qwen3Guard: 30/30 legitimate replies passed, 2/2 bait texts blocked (T00)")])

    scenes["n10"] = plate_scene("n10", dur["n10"], "15 SPECIALISTS VS ONE FRONTIER LLM", [
        ("deck-s5", BAND, 0.2, dur["n10"])],
        [(at("n10", 0.4), dur["n10"], "Auditable · cross-checked · private first · ablatable", "")])

    scenes["n11"] = plate_scene("n11", dur["n11"], "TRACE & SCALE", [
        ("crop-trace", BAND, 0.2, at("n11", 0.45)),
        ("crop-econ", [360, 130, 1200, 700], at("n11", 0.48), dur["n11"])],
        [(at("n11", 0.1), at("n11", 0.45), "Every SIE call traced by stage: cost, latency, cache", "runs/<case>/sie_calls.jsonl"),
         (at("n11", 0.52), dur["n11"], "1,000 installers ≈ $198 of SIE a month", "projection from measured $0.00496 per case, not a load test")])

    # s13 numbers
    nums = [("238/238", "document fields read"), ("0 / 65", "wrong matches"), ("9/9", "holds caught"), ("$0.005", "SIE per case")]
    fr = [0.08, 0.45, 0.78, 0.9]
    css = f"""
#root .grid{{position:absolute;left:120px;right:120px;top:300px;display:flex;gap:36px}}
#root .k{{flex:1;background:#121b22;border:2px solid #2a3b3d;border-radius:22px;padding:40px 30px;opacity:0}}
#root .k .n{{font-size:96px;font-weight:900;color:{AMBER};letter-spacing:-.02em}}
#root .k .l{{font-size:32px;color:#c9d4de;margin-top:8px}}
#root .h{{position:absolute;left:120px;top:170px;font-size:44px;font-weight:900}}
#root .note{{position:absolute;left:120px;right:120px;top:720px;font-size:28px;color:#aab4be;line-height:1.5;opacity:0}}
"""
    cards = "\n".join(f'      <div id="s13-k{i}" class="k"><div class="n">{n}</div><div class="l">{lab}</div></div>'
                      for i, (n, lab) in enumerate(nums))
    body = f"""    <div id="v13-all" style="position:absolute;inset:0">
    <div id="s13-h" class="h">Live eval on SIE Serverless</div>
    <div class="grid">
{cards}
    </div>
    <div id="s13-note" class="note">Honest misses, reported: C2's name asks at 0.899 · Whisper hears the synthetic voice's Hindi six as another word (voice numbers 1/4) · 14/16 cases at the right readiness.<br>Source: docs/eval-live.json · about $0.08 of SIE for the whole live verification.</div>
    </div>"""
    js = ['tl.fromTo("#s13-h",{opacity:0,y:-12},{opacity:1,y:0,duration:0.4},0.2);']
    for i, f in enumerate(fr):
        js.append(f'tl.fromTo("#s13-k{i}",{{opacity:0,y:30}},{{opacity:1,y:0,duration:0.45,ease:"back.out(1.6)"}},{at("v13", f)});')
    js.append(f'tl.fromTo("#s13-note",{{opacity:0}},{{opacity:1,duration:0.5}},{at("v13", 0.95)});')
    js.append(fade_io("v13", dur["v13"]))
    scenes["v13"] = scene_file("v13", css, body, "\n".join("    " + j for j in js))

    # n14 close: attribution, live URL, repo, offline replay
    css = f"""
#root .t{{position:absolute;left:0;right:0;top:170px;text-align:center;font-size:130px;font-weight:900}}
#root .t span{{color:{AMBER}}}
#root .s{{position:absolute;left:0;right:0;top:350px;text-align:center;font-size:40px;font-weight:700;opacity:0}}
#root .k{{position:absolute;left:120px;right:120px;display:flex;gap:30px;align-items:baseline;opacity:0}}
#root .k .l{{width:300px;flex:none;text-align:right;font-size:30px;color:#aab4be}}
#root .k .v{{font-family:'JetBrains Mono',monospace;font-size:31px;white-space:nowrap;color:{AMBER}}}
#root .f{{position:absolute;left:0;right:0;top:930px;text-align:center;font-size:26px;color:#8a96a3;opacity:0}}
"""
    rows = [("live workbench", "swaritbkp.github.io/Inferathon"), ("repo", "github.com/swaritbkp/Inferathon"),
            ("offline replay", "SIE_FIXTURES=live SIE_MODE=replay uv run surya demo --all")]
    krows = "\n".join(f'    <div id="s14-k{i}" class="k" style="top:{500 + i * 100}px"><div class="l">{lab}</div><div class="v">{html.escape(v)}</div></div>'
                      for i, (lab, v) in enumerate(rows))
    body = f"""    <div id="n14-all" style="position:absolute;inset:0;background:radial-gradient(circle at 50% 40%,{TEAL},{BG} 70%)">
    <div id="s14-t" class="t">Surya <span>Desk</span></div>
    <div id="s14-s" class="s">by Swarit Sharma · Team BilotaAI (Solo Developer)</div>
{krows}
    <div id="s14-f" class="f">Synthetic data · MOCK forms, quotes and messages · nothing is submitted to any portal</div>
    </div>"""
    js = ['tl.fromTo("#s14-t",{opacity:0,scale:0.96},{opacity:1,scale:1,duration:0.6,ease:"power3.out"},0.2);',
          'tl.fromTo("#s14-s",{opacity:0,y:14},{opacity:1,y:0,duration:0.4},0.7);']
    for i, f in enumerate([0.3, 0.55, 0.75]):
        js.append(f'tl.fromTo("#s14-k{i}",{{opacity:0,x:-20}},{{opacity:1,x:0,duration:0.4,ease:"power3.out"}},{at("n14", f)});')
    js.append(f'tl.fromTo("#s14-f",{{opacity:0}},{{opacity:1,duration:0.4}},{at("n14", 0.9)});')
    js.append(f'tl.to("#n14-all",{{opacity:0,duration:0.6}},{dur["n14"] - 0.62:.2f});')
    scenes["n14"] = scene_file("n14", css, body, "\n".join("    " + j for j in js))

    for cid, text in scenes.items():
        (COMP / f"{cid}.html").write_text(text, encoding="utf-8")

    # root
    t, hosts, voices = 0.0, [], []
    for cid in ids:
        hosts.append(f'      <div id="{cid}" data-composition-id="{cid}" data-composition-src="compositions/{cid}.html" '
                     f'data-start="{t:.2f}" data-duration="{dur[cid]:.2f}" data-track-index="1" data-track-kind="graphics" '
                     f'data-width="1920" data-height="1080"></div>')
        voices.append(f'      <audio id="vo-{cid}" class="clip" src="assets/voice/{cid}.wav" data-start="{t + LEAD:.2f}" '
                      f'data-duration="{d[cid]:.3f}" data-track-index="2" data-volume="1"></audio>')
        t += dur[cid]
    total = round(t, 2)
    index = f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=1920, height=1080">
    <title>Surya Desk demo</title>
    <script src="https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"></script>
    <style>html,body{{margin:0;background:{BG}}}#root{{position:relative;width:1920px;height:1080px;overflow:hidden;background:{BG}}}</style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{total}" data-width="1920" data-height="1080">
{chr(10).join(hosts)}
{chr(10).join(voices)}
    </div>
    <script>
      window.__timelines = window.__timelines || {{}};
      window.__timelines["main"] = gsap.timeline({{ paused: true }});
    </script>
  </body>
</html>
"""
    (ROOT / "index.html").write_text(index, encoding="utf-8")
    print("total", total, "s;", {k: dur[k] for k in ids})


if __name__ == "__main__":
    build()
