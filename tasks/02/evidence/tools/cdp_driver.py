"""Minimal CDP driver (websockets) used only to capture Room02 real-UI evidence."""
import base64
import json
import time
import urllib.request
from pathlib import Path

from websockets.sync.client import connect


class CDP:
    def __init__(self, port=9223):
        tabs = None
        for _ in range(80):
            try:
                tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=2))
                page = [t for t in tabs if t.get("type") == "page"][0]
                break
            except Exception:
                time.sleep(0.25)
        else:
            raise RuntimeError("chrome devtools not reachable")
        self.ws = connect(page["webSocketDebuggerUrl"], max_size=None, open_timeout=10)
        self.i = 0

    def send(self, method, params=None):
        self.i += 1
        self.ws.send(json.dumps({"id": self.i, "method": method, "params": params or {}}))
        while True:
            msg = json.loads(self.ws.recv(timeout=60))
            if msg.get("id") == self.i:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error']}")
                return msg.get("result", {})

    def js(self, expr):
        res = self.send("Runtime.evaluate", {"expression": expr, "returnByValue": True,
                                             "awaitPromise": True})
        if "exceptionDetails" in res:
            raise RuntimeError(str(res["exceptionDetails"])[:800])
        return res.get("result", {}).get("value")

    def wait(self, expr, timeout=30, poll=0.25):
        end = time.time() + timeout
        last = None
        while time.time() < end:
            try:
                value = self.js(expr)
                if value:
                    return value
                last = value
            except Exception as exc:  # page transitions may detach context briefly
                last = exc
            time.sleep(poll)
        raise TimeoutError(f"wait failed: {expr[:120]} (last={last})")

    def sleep(self, seconds):
        time.sleep(seconds)

    def set_text(self, label, value, kind="input"):
        proto = "HTMLInputElement" if kind == "input" else "HTMLTextAreaElement"
        script = f"""
        (() => {{
          const el = [...document.querySelectorAll('{kind}')].find(
            e => e.getAttribute('aria-label') === {json.dumps(label, ensure_ascii=False)});
          if (!el) return false;
          const setter = Object.getOwnPropertyDescriptor(window.{proto}.prototype, 'value').set;
          el.focus();
          setter.call(el, {json.dumps(value, ensure_ascii=False)});
          el.dispatchEvent(new Event('input', {{bubbles: true}}));
          el.dispatchEvent(new Event('change', {{bubbles: true}}));
          el.dispatchEvent(new KeyboardEvent('keydown', {{key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true}}));
          el.blur();
          return true;
        }})()
        """
        if not self.js(script):
            raise RuntimeError(f"input not found: {label}")

    def click_button(self, text):
        script = f"""
        (() => {{
          const b = [...document.querySelectorAll('button')].find(
            e => e.innerText.replace(/\\s+/g, '').includes({json.dumps(text.replace(' ', ''), ensure_ascii=False)}));
          if (!b) return false;
          b.click();
          return true;
        }})()
        """
        if not self.js(script):
            raise RuntimeError(f"button not found: {text}")

    def click_text(self, selector, text):
        script = f"""
        (() => {{
          const els = [...document.querySelectorAll({json.dumps(selector)})];
          const el = els.find(e => (e.innerText || '').trim().includes({json.dumps(text, ensure_ascii=False)}));
          if (!el) return false;
          el.click();
          return true;
        }})()
        """
        if not self.js(script):
            raise RuntimeError(f"element not found: {selector} {text}")

    def upload(self, files):
        doc = self.send("DOM.getDocument", {"depth": 1})
        node = self.send("DOM.querySelector", {"nodeId": doc["root"]["nodeId"],
                                               "selector": "input[type=file]"})
        if not node.get("nodeId"):
            raise RuntimeError("file input not found")
        self.send("DOM.setFileInputFiles", {"nodeId": node["nodeId"],
                                            "files": [str(Path(f).resolve()) for f in files]})

    def page_text(self):
        return self.js("document.body.innerText")

    def screenshot(self, path, max_height=None):
        params = {"format": "png", "captureBeyondViewport": True}
        metrics = self.send("Page.getLayoutMetrics")
        width = metrics["cssContentSize"]["width"]
        height = metrics["cssContentSize"]["height"]
        if max_height:
            height = min(height, max_height)
        params["clip"] = {"x": 0, "y": 0, "width": width, "height": height, "scale": 1}
        data = self.send("Page.captureScreenshot", params)["data"]
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_bytes(base64.b64decode(data))
        return width, height

    def navigate(self, url):
        self.send("Page.enable")
        self.send("Page.navigate", {"url": url})
        self.wait("document.readyState === 'complete'", timeout=30)

    # ---------------------------------------------------------------- Streamlit helpers
    def wait_idle(self, timeout=45, quiet=0.3, need=3, first=0.9):
        """Wait until Streamlit's running indicator is gone for several consecutive polls."""
        time.sleep(first)
        end = time.time() + timeout
        calm = 0
        while time.time() < end:
            running = self.js(
                "(() => { const s = document.querySelector('[data-testid=\"stStatusWidget\"]');"
                " return !!(s && s.innerText.trim().length); })()")
            if running:
                calm = 0
            else:
                calm += 1
                if calm >= need:
                    time.sleep(0.25)
                    return
            time.sleep(quiet)
        raise TimeoutError("streamlit did not become idle")

    def metrics(self):
        raw = json.loads(self.js(
            "JSON.stringify([...document.querySelectorAll('[data-testid=\"stMetric\"]')]"
            ".map(e => e.innerText))"))
        return [[p for p in item.split("\n") if p.strip()][-1].strip() for item in raw]

    def wait_text(self, text, timeout=45):
        return self.wait(
            f"(document.body.innerText || '').includes({json.dumps(text, ensure_ascii=False)})",
            timeout=timeout)

    def text(self):
        return self.js("document.body.innerText") or ""

    def buttons(self):
        return json.loads(self.js(
            "JSON.stringify([...document.querySelectorAll('button')].map(b => b.innerText.trim())"
            ".filter(Boolean))"))

    def set_textarea(self, label, value):
        script = f"""
        (() => {{
          const el = [...document.querySelectorAll('textarea')].find(
            e => e.getAttribute('aria-label') === {json.dumps(label, ensure_ascii=False)});
          if (!el) return false;
          const setter = Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, 'value').set;
          el.focus();
          setter.call(el, {json.dumps(value, ensure_ascii=False)});
          el.dispatchEvent(new Event('input', {{bubbles: true}}));
          el.dispatchEvent(new Event('change', {{bubbles: true}}));
          el.blur();
          return true;
        }})()
        """
        if not self.js(script):
            raise RuntimeError(f"textarea not found: {label}")

    def real_click(self, expr):
        """expr must evaluate to an element; scroll into view and click its center with real mouse events."""
        rect = self.js(f"""
        (() => {{
          const el = ({expr});
          if (!el) return null;
          el.scrollIntoView({{block: 'center', inline: 'center'}});
          const r = el.getBoundingClientRect();
          if (!r.width && !r.height) return null;
          return {{x: r.left + r.width / 2, y: r.top + r.height / 2}};
        }})()
        """)
        if not rect:
            raise RuntimeError(f"element not clickable: {expr[:80]}")
        x, y = rect["x"], rect["y"]
        self.send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y})
        self.send("Input.dispatchMouseEvent", {"type": "mousePressed", "x": x, "y": y,
                                               "button": "left", "clickCount": 1})
        self.send("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": x, "y": y,
                                               "button": "left", "clickCount": 1})

    def checkbox(self, label, want=True):
        finder = (
            "[...document.querySelectorAll('input[type=checkbox]')].find("
            f"e => e.getAttribute('aria-label') === {json.dumps(label, ensure_ascii=False)})")
        info = self.js(f"""
        (() => {{
          const el = {finder};
          if (!el) return null;
          return {{checked: el.checked}};
        }})()
        """)
        if info is None:
            raise RuntimeError(f"checkbox not found: {label}")
        if bool(info["checked"]) != bool(want):
            self.real_click(f"({finder}) && (({finder}).closest('label') || ({finder}))")
            end = time.time() + 15
            while time.time() < end:
                now = self.js(f"(() => {{ const el = {finder}; return el ? el.checked : null; }})()")
                if bool(now) == bool(want):
                    return bool(now)
                time.sleep(0.2)
            raise RuntimeError(f"checkbox did not toggle: {label}")
        return bool(info["checked"])

    def press_button(self, text, first=0.8):
        """Real mouse click on the first <button> whose text contains `text`, then wait for idle."""
        finder = ("[...document.querySelectorAll('button')].filter(b => b.offsetParent !== null)"
                  ".find(b => b.innerText.replace(/\\s+/g, '').includes(" +
                  json.dumps(text.replace(" ", ""), ensure_ascii=False) + "))")
        self.real_click(finder)
        self.wait_idle(first=first)

    def wait_metrics(self, expected, timeout=45):
        end = time.time() + timeout
        last = None
        while time.time() < end:
            try:
                last = self.metrics()
                if last == list(expected):
                    self.wait_idle(first=0.3)
                    return last
            except Exception as exc:  # page may be mid-rerun
                last = exc
            time.sleep(0.25)
        raise TimeoutError(f"metrics {last} != {list(expected)}")

    def expander(self, title, open=True):
        """Open/close a st.expander by its title text."""
        finder = (
            "[...document.querySelectorAll('[data-testid=\"stExpander\"]')].find("
            f"e => ((e.querySelector('summary') || {{}}).innerText || e.innerText || '')"
            f".includes({json.dumps(title, ensure_ascii=False)}))")
        state = self.js(f"""
        (() => {{
          const ex = {finder};
          if (!ex) return null;
          const d = ex.tagName === 'DETAILS' ? ex : ex.querySelector('details') || ex;
          const s = ex.querySelector('summary');
          return {{open: !!d.open, hasSummary: !!s}};
        }})()
        """)
        if state is None:
            raise RuntimeError(f"expander not found: {title}")
        if bool(state["open"]) != bool(open):
            self.real_click(f"({finder}).querySelector('summary') || {finder}")
            end = time.time() + 15
            while time.time() < end:
                now = self.js(f"""
                (() => {{
                  const ex = {finder};
                  if (!ex) return null;
                  const d = ex.tagName === 'DETAILS' ? ex : ex.querySelector('details') || ex;
                  return !!d.open;
                }})()""")
                if bool(now) == bool(open):
                    return bool(now)
                time.sleep(0.2)
            raise RuntimeError(f"expander did not toggle: {title}")
        return bool(state["open"])

    def radio(self, contains):
        ok = self.js(f"""
        (() => {{
          const inputs = [...document.querySelectorAll('input[type=radio]')];
          const el = inputs.find(i => ((i.closest('label') || {{}}).innerText || '').includes(
            {json.dumps(contains, ensure_ascii=False)}));
          if (!el) return false;
          (el.closest('label') || el).click();
          return true;
        }})()
        """)
        if not ok:
            raise RuntimeError(f"radio not found: {contains}")

    def escape(self):
        for kind in ("keyDown", "keyUp"):
            self.send("Input.dispatchKeyEvent", {"type": kind, "key": "Escape", "code": "Escape",
                                                 "windowsVirtualKeyCode": 27})

    def select(self, label, contains):
        find_box = ("[...document.querySelectorAll('[data-testid=\"stSelectbox\"]')].find("
                    "b => b.querySelector('input[aria-label=' + JSON.stringify(" +
                    json.dumps(label, ensure_ascii=False) + ") + ']'))")
        current = self.js(f"(() => {{ const b = {find_box}; return b ? b.querySelector('input').value : null; }})()")
        if current and contains in current:
            return current  # 当前已选中该选项，无需重新打开下拉
        option = f"""
        (() => {{
          const opts = [...document.querySelectorAll('[role="option"]')];
          const el = opts.find(o => (o.innerText || '').includes({json.dumps(contains, ensure_ascii=False)}));
          if (!el) return null;
          return {{text: el.innerText}};
        }})()
        """
        chosen = None
        for attempt in range(4):
            opened = self.js(f"""
            (() => {{
              const box = {find_box};
              if (!box) return 'no selectbox';
              const btn = box.querySelector('button[aria-label="Open"]');
              if (!btn) return 'no open button';
              btn.click();
              return 'ok';
            }})()
            """)
            if opened != "ok":
                raise RuntimeError(f"selectbox open failed: {label} ({opened})")
            try:
                chosen = self.wait(option, timeout=3 if attempt < 3 else 20, poll=0.2)
                break
            except TimeoutError:
                self.escape()
                time.sleep(0.6)
        if chosen is None:
            raise RuntimeError(f"option not found in selectbox {label}: {contains}")
        clicked = self.js(f"""
        (() => {{
          const opts = [...document.querySelectorAll('[role="option"]')];
          const el = opts.find(o => (o.innerText || '').includes({json.dumps(contains, ensure_ascii=False)}));
          if (!el) return false;
          el.click();
          return true;
        }})()
        """)
        if not clicked:
            raise RuntimeError(f"option not clickable: {contains}")
        return chosen["text"]
