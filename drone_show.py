from pathlib import Path
import re

import streamlit as st

ROOT = Path(__file__).resolve().parent
SHOW_DIR = ROOT / "assets" / "drone_show"


def _build_document():
    html = (SHOW_DIR / "index.html").read_text(encoding="utf-8")
    css = (SHOW_DIR / "style.css").read_text(encoding="utf-8")
    photo_js = (SHOW_DIR / "photo.js").read_text(encoding="utf-8")
    show_js = (SHOW_DIR / "drone-show.js").read_text(encoding="utf-8")
    html = re.sub(r'<link rel="stylesheet" href="style\.css">', f"<style>{css}</style>", html)
    html = html.replace('<script src="photo.js"></script>', f"<script>{photo_js}</script>")
    html = html.replace('<script src="drone-show.js"></script>', f"<script>{show_js}</script>")
    html = html.replace(
        '<nav class="controls" aria-label="Show controls">',
        '<div class="brand-lockup"><span class="brand-kicker">WELCOME TO</span>'
        '<strong>EduSolve AI</strong></div>'
        '<button id="startApp" class="start-app" type="button">Continue to EduSolve</button>'
        '<nav class="controls" aria-label="Show controls">',
    )
    html = html.replace(
        '</body>',
        '<script>setTimeout(() => document.getElementById("startApp")?.click(), 27000);</script></body>',
    )
    return html


_drone_frame = st.components.v2.component(
    "edusolve_drone_show",
    html='<iframe id="drone-show-frame" title="EduSolve AI opening drone show" style="width:100vw;height:100vh;border:0;display:block"></iframe>',
    js="""
export default function ({ data, parentElement, setTriggerValue }) {
  const frame = parentElement.querySelector("#drone-show-frame")
  if (!frame) return
  const wireContinue = () => {
    const button = frame.contentDocument?.querySelector("#startApp")
    if (button) button.onclick = () => setTriggerValue("finished", true)
  }
  frame.onload = wireContinue
  if (frame.srcdoc !== data.document) frame.srcdoc = data.document
  else wireContinue()
}
""",
)


def render_drone_show():
    return _drone_frame(
        data={"document": _build_document()},
        height=900,
        width="stretch",
        key="edusolve_drone_show",
        on_finished_change=lambda: None,
    )
