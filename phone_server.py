# Страница для телефона: ПК поднимает маленький сервер в домашней сети,
# телефон открывает адрес в браузере, видит переводы чата и может
# управлять окном программы.
#
# Безопасность:
#   - сервер работает только пока включён кнопкой (по умолчанию выключен);
#   - вход по шестизначному коду или по ссылке из QR-кода с длинным ключом;
#     при каждом включении код и ключ новые;
#   - после 5 неверных кодов или ключей с одного адреса вход блокируется на минуту;
#   - со страницы доступны ровно четыре действия: язык ника, очистка списка,
#     оверлей вкл/выкл, компактный режим вкл/выкл. Каждое проверяет вход.
#     В игру ничего не отправляется;
#   - действия принимаются только от самой страницы: нужен особый заголовок
#     X-Phone-Page, который чужой сайт в браузере телефона подставить не может.
#
# Используется только встроенный в Python модуль http.server.

import html
import json
import re
import secrets
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import languages
import ui
from ui import t

# Cookie страницы телефона (после входа по коду или QR).
COOKIE = "phone_session"

MAX_TRIES = 5
BLOCK_SECONDS = 60


def local_ip():
    """IP этого компьютера в домашней сети (например 192.168.1.5).
    Пакеты никуда не отправляются: система только выбирает сетевую карту."""
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.connect(("192.168.0.1", 80))
        address = sock.getsockname()[0]
        sock.close()
        return address
    except OSError:
        return "127.0.0.1"


class PhoneServer:
    def __init__(self, port, on_action, get_state, overlay_text=None):
        """on_action(действие) вызывается из потока сервера для проверенного
        действия со страницы. get_state() -> {"overlay": bool, "compact": bool}.
        overlay_text — предупреждение про оверлей для этой игры (из профиля)."""
        self.port = port
        self.page = chat_page(overlay_text or overlay_warning())
        self.on_action = on_action
        self.get_state = get_state
        self.code = None
        self.link_key = None
        self.tokens = set()          # кто уже ввёл правильный код (по cookie)
        self.failures = {}           # ip -> (число ошибок, время блокировки)
        self.messages = []           # что показывать на странице
        self.lock = threading.Lock()
        # Коды, cookie и счётчики ошибок меняются из разных потоков сервера: под своим замком.
        self.auth_lock = threading.Lock()
        self.server = None

    @property
    def running(self):
        return self.server is not None

    def address(self):
        return f"http://{local_ip()}:{self.port}"

    def link(self):
        """Ссылка для QR-кода: сразу входит, без ввода кода."""
        return f"{self.address()}/?k={self.link_key}"

    def start(self):
        """Включает сервер. Ошибка (порт занят) -> OSError."""
        self.code = f"{secrets.randbelow(1000000):06d}"
        self.link_key = secrets.token_urlsafe(24)
        with self.auth_lock:
            self.tokens = set()
            self.failures = {}
        owner = self

        class Handler(RequestHandler):
            app = owner

        self.server = ThreadingHTTPServer(("0.0.0.0", self.port), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def stop(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.server = None
            with self.auth_lock:
                self.tokens = set()

    def known_nicks(self):
        with self.lock:
            return {m["nick"] for m in self.messages}

    def update(self, messages):
        """Окно передаёт сюда свежий список сообщений."""
        rows = []
        for m in messages:
            rows.append({
                "lang": languages.label(m["lang"]),
                "nick": m["nick"],
                "text": m["translation"] or m["text"],
                "original": m["text"] if m["translation"] else "",
                "note": m["note"],
                "mode": m.get("mode", ""),
                "slang": m.get("slang", []) + ([m["by"]] if m.get("by") else []),
                "kind": "own" if m.get("own") else ("enemy" if m.get("enemy") else "ally"),
                "manual": bool(m.get("manual")),
                "uid": m.get("uid", 0),
            })
        with self.lock:
            self.messages = rows

    # ---------- проверка кода ----------

    def blocked(self, ip):
        with self.auth_lock:
            count, until = self.failures.get(ip, (0, 0))
        return until > time.time()

    def has_token(self, token):
        with self.auth_lock:
            return token in self.tokens

    def new_token(self):
        token = secrets.token_hex(16)
        with self.auth_lock:
            self.tokens.add(token)
        return token

    def check_code(self, ip, code):
        return self.check(ip, code.strip(), self.code)

    def check_key(self, ip, key):
        return self.check(ip, key.strip(), self.link_key)

    def check(self, ip, given, expected):
        """Сравнивает присланное с ожидаемым и считает ошибки."""
        if self.blocked(ip) or not expected:
            return False
        with self.auth_lock:
            if secrets.compare_digest(given.encode("utf-8"), expected.encode("utf-8")):
                self.failures.pop(ip, None)
                return True
            count, until = self.failures.get(ip, (0, 0))
            count += 1
            if count >= MAX_TRIES:
                self.failures[ip] = (0, time.time() + BLOCK_SECONDS)
            else:
                self.failures[ip] = (count, 0)
        return False


class RequestHandler(BaseHTTPRequestHandler):
    app = None  # подставляется в PhoneServer.start

    def log_message(self, *args):
        pass

    def token(self):
        for part in self.headers.get("Cookie", "").split(";"):
            name, _, value = part.strip().partition("=")
            if name == COOKIE and self.app.has_token(value):
                return value
        return None

    def send(self, code, body, kind="text/html; charset=utf-8", extra=None):
        data = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        for name, value in (extra or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        address = urlparse(self.path)
        if address.path == "/messages":
            if not self.token():
                self.send(401, "{}", "application/json")
                return
            with self.app.lock:
                body = json.dumps({"messages": self.app.messages,
                                   "state": self.app.get_state()}, ensure_ascii=False)
            self.send(200, body, "application/json; charset=utf-8")
        elif address.path == "/":
            key = parse_qs(address.query).get("k", [""])[0]
            if key:
                self.login_by_key(key)
            else:
                self.send(200, self.app.page if self.token() else login_page(""))
        else:
            self.send(404, t("phone.no_page"))

    def login_by_key(self, key):
        """Вход по ссылке из QR-кода. После входа перенаправляем на чистый
        адрес "/", чтобы ключ исчез из адресной строки."""
        ip = self.client_address[0]
        if self.app.blocked(ip):
            self.send(200, login_page(t("phone.too_many")))
        elif self.app.check_key(ip, key):
            self.give_cookie()
        else:
            self.send(200, login_page(t("phone.link_expired")))

    def give_cookie(self):
        token = self.app.new_token()
        self.send(303, "", extra={"Location": "/",
                                  "Set-Cookie": f"{COOKIE}={token}; HttpOnly; SameSite=Strict; Path=/"})

    def same_page(self):
        """Запрос пришёл от нашей же страницы, а не от чужого сайта."""
        if self.headers.get("X-Phone-Page") != "1":
            return False
        origin = self.headers.get("Origin")
        return origin is None or origin == "http://" + self.headers.get("Host", "")

    def do_action(self):
        if not self.token() or not self.same_page():
            self.send(403, '{"ok": false}', "application/json")
            return
        try:
            length = int(self.headers.get("Content-Length", 0))
            if length > 2000:
                raise ValueError("слишком длинный запрос")
            action = check_action(json.loads(self.rfile.read(length).decode("utf-8")),
                                  self.app.known_nicks())
        except (ValueError, TypeError, AttributeError):
            self.send(400, '{"ok": false}', "application/json")
            return
        self.app.on_action(action)
        self.send(200, '{"ok": true}', "application/json")

    def do_POST(self):
        if self.path == "/action":
            self.do_action()
            return
        if self.path != "/login":
            self.send(404, t("phone.no_page"))
            return
        try:
            length = min(max(int(self.headers.get("Content-Length", 0)), 0), 1000)
        except ValueError:                 # испорченный заголовок: не падаем
            self.send(400, t("phone.bad_request"))
            return
        form = parse_qs(self.rfile.read(length).decode("utf-8", errors="replace"))
        code = form.get("code", [""])[0]
        ip = self.client_address[0]
        if self.app.blocked(ip):
            self.send(200, login_page(t("phone.too_many")))
        elif self.app.check_code(ip, code):
            self.give_cookie()
        else:
            self.send(200, login_page(t("phone.wrong_code")))


def check_action(data, nicks):
    """Пропускает только четыре разрешённых действия. Иначе ValueError.

    {"action": "language", "nick": "Ivan", "lang": "pl" или "auto"}
    {"action": "clear"}
    {"action": "overlay", "on": true/false}
    {"action": "compact", "on": true/false}
    """
    kind = data.get("action")
    if kind == "language":
        nick, lang = data.get("nick"), data.get("lang")
        if nick not in nicks:
            raise ValueError(t("phone.no_nick"))
        if lang != "auto" and lang not in languages.LANGUAGES:
            raise ValueError(t("phone.no_language"))
        return {"action": "language", "nick": nick, "lang": None if lang == "auto" else lang}
    if kind == "clear":
        return {"action": "clear"}
    if kind in ("overlay", "compact"):
        if not isinstance(data.get("on"), bool):
            raise ValueError(t("phone.need_bool"))
        return {"action": kind, "on": data["on"]}
    raise ValueError(t("phone.unknown_action"))


STYLE = """
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
 /* «Тёмный минимализм»: те же цвета, что в окне программы (theme.py). */
 body { background:#14161a; color:#e8eaee; margin:0; padding:0 14px 14px;
        font-family: Inter, "Segoe UI", system-ui, -apple-system, Roboto, sans-serif; }
 h2, h3 { font-weight:600; }
 .m { padding:10px 0; border-bottom:1px solid #2b2f37; font-size:19px; line-height:1.35; cursor:pointer; }
 .lang { color:#8b919c; font-size:13px; font-weight:600; }
 .ally { color:#5b9cf5; font-weight:600; } .enemy { color:#f08a7e; font-weight:600; }
 .own { color:#6fcf97; font-weight:600; }
 .small { color:#8b919c; font-size:14px; margin-left:20px; margin-top:2px; }
 .note { color:#e0b050; font-size:14px; }
 .err { color:#f07a6e; }
 .hint { color:#8b919c; font-size:13px; padding:6px 0; }
 input { font-size:24px; padding:10px 12px; background:#1d2026; color:#e8eaee;
         border:1px solid #2b2f37; border-radius:8px; min-height:44px; box-sizing:border-box; }
 input:focus { outline:none; border-color:#5b9cf5; }
 button { font-size:18px; min-height:44px; padding:8px 16px; background:#1d2026; color:#e8eaee;
          border:1px solid #2b2f37; border-radius:8px; font-family:inherit; }
 button:active { background:#272b33; }
 .bar { position:sticky; top:0; background:#14161a; padding:10px 0; display:flex; gap:8px;
        flex-wrap:wrap; border-bottom:1px solid #2b2f37; z-index:1; }
 .bar button { font-size:16px; }
 .bar button.on { background:#5b9cf5; border-color:#5b9cf5; color:#14161a; }
 #menu { display:none; position:fixed; inset:0; background:rgba(20,22,26,.96); overflow:auto; padding:16px; z-index:2; }
 #menu button { display:block; width:100%; margin:6px 0; font-size:20px; text-align:left; }
 #newer { display:none; position:fixed; bottom:16px; left:50%; transform:translateX(-50%);
          font-size:17px; background:#5b9cf5; color:#14161a; border:none; border-radius:22px;
          padding:10px 20px; box-shadow:0 2px 10px rgba(0,0,0,.6); z-index:1; }
</style>"""


def login_page(error):
    title = html.escape(t("phone.title"))
    return f"""<!DOCTYPE html><html lang="{ui.language()}"><head><meta charset="utf-8">
<title>{title}</title>{STYLE}</head><body>
<h2 style="margin-top:18px">{title}</h2>
<p>{html.escape(t("phone.enter_code"))}</p>
<form method="post" action="/login">
<input name="code" inputmode="numeric" maxlength="6" autofocus autocomplete="off">
<button>{html.escape(t("phone.login"))}</button></form>
<p class="err">{html.escape(error)}</p></body></html>"""


def overlay_warning(game_text=""):
    """Предупреждение перед включением оверлея. game_text — что сказано про правила
    именно этой игры (поле "overlay_warning" профиля); без него — общий текст."""
    rules = (game_text or "").strip() or t("overlay_warn.rules")
    return t("overlay_warn.text", rules=rules)


def language_list():
    """Языки для меню на телефоне — на языке интерфейса."""
    return json.dumps([[code, label, languages.name(code)] for code, (label, _) in languages.LANGUAGES.items()],
                      ensure_ascii=False)


def chat_page(warning):
    """Страница чата с предупреждением про оверлей для этой игры.
    @@ключ@@ — надпись в HTML, JS@@ключ@@ — строка для скрипта (обе из lang/ui_*.json)."""
    page = CHAT_PAGE.replace("__WARNING__", json.dumps(warning, ensure_ascii=False))
    page = page.replace("__LANGUAGES__", language_list()).replace("__LANG__", ui.language())
    page = re.sub(r"JS@@([\w.]+)@@", lambda found: json.dumps(t(found.group(1)), ensure_ascii=False), page)
    return re.sub(r"@@([\w.]+)@@", lambda found: html.escape(t(found.group(1))), page)


CHAT_PAGE = """<!DOCTYPE html><html lang="__LANG__"><head><meta charset="utf-8">
<title>@@phone.title@@</title>""" + STYLE + """</head><body>
<div class="bar">
  <button onclick="act({action:'clear'})">@@phone.clear@@</button>
  <button id="overlay" onclick="toggleOverlay()">@@phone.overlay@@</button>
  <button id="compact" onclick="act({action:'compact', on:!state.compact})">@@phone.compact_mode@@</button>
</div>
<div class="hint">@@phone.hint@@</div>
<div id="list">@@phone.empty@@</div>
<button id="newer" onclick="toBottom()">@@phone.newer@@</button>
<div id="menu"></div>
<script>
var LANGUAGES = __LANGUAGES__;
var WARNING = __WARNING__;
var state = {overlay:false, compact:false};
var rows = [];
var lastHtml = '';      // что нарисовано сейчас: перерисовываем только при изменениях
var lastUid = null;     // номер последнего сообщения, чтобы заметить новые
var NEAR_BOTTOM = 40;   // «у самого низа»: не дальше 40 пикселей от конца ленты

function atBottom() {
  var page = document.documentElement;
  return window.innerHeight + window.scrollY >= page.scrollHeight - NEAR_BOTTOM;
}

function toBottom() {
  window.scrollTo(0, document.documentElement.scrollHeight);
  document.getElementById('newer').style.display = 'none';
}

// Когда игрок сам долистал до низа, кнопка больше не нужна.
window.addEventListener('scroll', function () {
  if (atBottom()) document.getElementById('newer').style.display = 'none';
});
history.replaceState(null, '', '/');   // на всякий случай убираем ?k= из адреса

function esc(t) { var d = document.createElement('div'); d.textContent = t; return d.innerHTML; }

// Все действия идут через POST /action с заголовком X-Phone-Page.
async function act(data) {
  try {
    var answer = await fetch('/action', {method:'POST', headers:{'Content-Type':'application/json', 'X-Phone-Page':'1'},
                                         body: JSON.stringify(data)});
    if (answer.status == 403) { location.reload(); return; }
  } catch (e) {}
  load();
}

function toggleOverlay() {
  if (state.overlay) { act({action:'overlay', on:false}); return; }
  if (confirm(WARNING)) act({action:'overlay', on:true});
}

function chooseLanguage(index) {
  var nick = rows[index].nick;
  var menu = document.getElementById('menu');
  var out = '<h3>' + esc(JS@@phone.player_language@@.replace('{nick}', nick)) + '</h3>';
  out += '<button data-lang="auto">' + esc(JS@@phone.auto@@) + '</button>';
  for (var l of LANGUAGES) out += '<button data-lang="' + l[0] + '">' + esc(l[1] + '  ' + l[2]) + '</button>';
  out += '<button data-lang="">' + esc(JS@@common.cancel@@) + '</button>';
  menu.innerHTML = out;
  menu.style.display = 'block';
  menu.onclick = function (event) {
    var lang = event.target.getAttribute('data-lang');
    if (lang === null) return;
    menu.style.display = 'none';
    if (lang) act({action:'language', nick:nick, lang:lang});
  };
}

async function load() {
  try {
    var answer = await fetch('/messages');
    if (answer.status == 401) { location.reload(); return; }
    var data = await answer.json();
    state = data.state;
    document.getElementById('overlay').className = state.overlay ? 'on' : '';
    document.getElementById('overlay').textContent = (state.overlay ? JS@@phone.overlay_on@@ : JS@@phone.overlay_off@@);
    document.getElementById('compact').className = state.compact ? 'on' : '';
    document.getElementById('compact').textContent = (state.compact ? JS@@phone.compact_on@@ : JS@@phone.compact_off@@);
    rows = data.messages;
    var out = rows.length ? '' : JS@@phone.empty@@;
    for (var i = 0; i < rows.length; i++) {   // старые сверху, новые внизу
      var m = rows[i];
      out += '<div class="m" onclick="chooseLanguage(' + i + ')"><span class="lang">[' + esc(m.lang) + ']</span> '
           + '<span class="' + m.kind + '">' + esc(m.nick) + '</span>: ' + esc(m.text);
      if (m.note) out += ' <span class="note">(' + esc(m.note) + ')</span>';
      var details = [];
      if (m.original) details.push(m.original);
      if (m.mode) details.push(m.mode);
      if (m.manual) details.push(JS@@phone.manual@@);
      details = details.concat(m.slang);
      if (details.length) out += '<div class="small">' + esc(details.join(' · ')) + '</div>';
      out += '</div>';
    }
    if (out == lastHtml) return;           // ничего не изменилось: прокрутку не трогаем

    var wasAtBottom = atBottom();          // где был игрок ДО перерисовки
    var newUid = rows.length ? rows[rows.length - 1].uid : null;
    var hasNew = newUid !== null && newUid !== lastUid;
    var first = lastHtml === '';
    document.getElementById('list').innerHTML = out;
    lastHtml = out;
    lastUid = newUid;

    if (first || wasAtBottom) {
      toBottom();                          // был у низа: едем к новому сообщению
    } else if (hasNew) {
      document.getElementById('newer').style.display = 'block';  // пролистал вверх: не тянем
    }
  } catch (e) {}
}
load(); setInterval(load, 1000);
</script></body></html>"""
