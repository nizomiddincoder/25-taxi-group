"""Web panelning ko'rinishi: HTML yordamchilari, CSS va JS."""
from datetime import datetime, timedelta
from html import escape

NAV = (
    ("/", "📊 Bosh sahifa"),
    ("/chats", "💬 Yozishmalar"),
    ("/ads", "📢 Reklamalar"),
    ("/groups", "👥 Guruhlar"),
    ("/users?role=driver", "🚖 Shofyorlar"),
    ("/users?role=client", "🙋 Mijozlar"),
    ("/users?role=blocked", "🚫 Bloklanganlar"),
)


def h(value) -> str:
    """Foydalanuvchidan kelgan har qanday matn faqat shu orqali sahifaga chiqadi."""
    return escape(str(value if value is not None else ""), quote=True)


def when(value: str | None) -> str:
    """Bazadagi UTC vaqtni O'zbekiston vaqtida ko'rsatadi."""
    if not value:
        return "—"
    return (datetime.fromisoformat(value) + timedelta(hours=5)).strftime("%d.%m %H:%M")


def form(action: str, csrf: str, inner: str, cls: str = "inline", extra: str = "") -> str:
    return (
        f'<form method="post" action="{h(action)}" class="{cls}" {extra}>'
        f'<input type="hidden" name="csrf" value="{h(csrf)}">{inner}</form>'
    )


def button(action: str, csrf: str, label: str, style: str = "", confirm: str = "") -> str:
    attr = f'data-confirm="{h(confirm)}"' if confirm else ""
    return form(action, csrf, f'<button class="{style}">{label}</button>', extra=attr)


def shell(title: str, body: str) -> str:
    return (
        '<!DOCTYPE html><html lang="uz"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>{h(title)} · Taksi panel</title><link rel="stylesheet" href="/static/app.css">'
        f'</head><body>{body}<script src="/static/app.js"></script></body></html>'
    )


def page(title: str, content: str, *, current: str, csrf: str, unread: int, notice: str = "") -> str:
    links = []
    for url, label in NAV:
        badge = f' <span class="badge">{unread}</span>' if url == "/chats" and unread else ""
        active = ' class="active"' if url == current else ""
        links.append(f'<a href="{url}"{active}>{label}{badge}</a>')
    note = f'<div class="notice">{h(notice)}</div>' if notice else ""
    return shell(
        title,
        f'<aside><div class="brand">🚕 Taksi panel</div><nav>{"".join(links)}</nav>'
        f'{button("/logout", csrf, "Chiqish", "ghost")}</aside>'
        f"<main><h1>{h(title)}</h1>{note}{content}</main>",
    )


def login_page(error: str = "") -> str:
    note = f'<div class="notice bad">{h(error)}</div>' if error else ""
    return shell(
        "Kirish",
        f'<div class="login card"><h1>🚕 Taksi panel</h1>{note}'
        '<form method="post" action="/login">'
        '<label for="password">Parol</label>'
        '<input id="password" type="password" name="password" required autofocus autocomplete="current-password">'
        '<button class="primary">Kirish</button></form></div>',
    )


CSS = """
:root{--bg:#f4f5f7;--card:#fff;--text:#1c2024;--muted:#6b7280;--line:#e5e7eb;--accent:#f5b800;
--blue:#2563eb;--green:#15803d;--red:#b91c1c;--in:#eef0f3;--out:#fdf0c2}
@media (prefers-color-scheme:dark){:root{--bg:#111316;--card:#1a1d21;--text:#e8eaed;--muted:#9aa0a6;
--line:#2c3036;--blue:#7aa7ff;--green:#4ade80;--red:#f87171;--in:#262a30;--out:#4a3d0c}}
*{box-sizing:border-box}
body{margin:0;font:15px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;background:var(--bg);color:var(--text)}
a{color:var(--blue);text-decoration:none}
aside{position:fixed;inset:0 auto 0 0;width:220px;background:var(--card);border-right:1px solid var(--line);
padding:16px 12px;display:flex;flex-direction:column;gap:14px;overflow:auto}
.brand{font-weight:700;font-size:18px;padding:0 8px}
nav{display:flex;flex-direction:column;gap:2px;flex:1}
nav a{color:var(--text);padding:9px 10px;border-radius:8px}
nav a.active{background:var(--accent);color:#1c1c1c;font-weight:600}
main{margin-left:220px;padding:24px;max-width:1000px}
h1{font-size:22px;margin:0 0 16px}h2{font-size:16px;margin:0 0 10px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px;margin-bottom:14px}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px}
.stats .card{margin:0}.stats b{display:block;font-size:28px}
.muted{color:var(--muted);font-size:13px}
.row{display:flex;gap:10px;flex-wrap:wrap;align-items:center}
.between{justify-content:space-between}
input,textarea,select{font:inherit;color:inherit;background:var(--bg);border:1px solid var(--line);
border-radius:8px;padding:9px 10px;max-width:100%}
textarea{width:100%;min-height:110px;resize:vertical}
label{display:block;margin:10px 0 4px;font-size:13px;color:var(--muted)}
button{font:inherit;cursor:pointer;border:1px solid var(--line);background:var(--card);color:var(--text);
border-radius:8px;padding:8px 14px}
button.primary{background:var(--accent);border-color:var(--accent);color:#1c1c1c;font-weight:600}
button.green{color:var(--green);border-color:var(--green)}
button.red{color:var(--red);border-color:var(--red)}
button.ghost{width:100%}
form.inline{display:inline}
table{width:100%;border-collapse:collapse}
td,th{text-align:left;padding:10px 8px;border-bottom:1px solid var(--line);vertical-align:top}
th{font-size:12px;color:var(--muted);font-weight:600}
.scroll{overflow-x:auto}
.badge{background:var(--red);color:#fff;border-radius:10px;padding:0 7px;font-size:12px}
.notice{background:var(--card);border-left:4px solid var(--green);padding:10px 14px;border-radius:8px;margin-bottom:14px}
.notice.bad{border-color:var(--red)}
.ad img{max-width:220px;max-height:220px;border-radius:8px;display:block}
.pre{white-space:pre-wrap;overflow-wrap:anywhere}
.chat{display:flex;flex-direction:column;gap:8px;max-height:55vh;overflow:auto;padding:4px}
.msg{max-width:75%;padding:8px 12px;border-radius:12px;background:var(--in);align-self:flex-start}
.msg.out{background:var(--out);align-self:flex-end}
.msg img{max-width:240px;border-radius:8px;display:block}
.login{max-width:340px;margin:12vh auto}.login input,.login button{width:100%}.login button{margin-top:14px}
@media (max-width:720px){aside{position:static;width:auto;border-right:0;border-bottom:1px solid var(--line)}
nav{flex-direction:row;overflow-x:auto;flex:none}nav a{white-space:nowrap}main{margin:0;padding:14px}.msg{max-width:90%}}
"""

JS = """
document.addEventListener('submit', function (e) {
  var q = e.target.getAttribute('data-confirm');
  if (q && !window.confirm(q)) e.preventDefault();
});
var chat = document.querySelector('.chat');
if (chat) {
  chat.scrollTop = chat.scrollHeight;
  setInterval(function () {
    fetch(chat.dataset.src, {credentials: 'same-origin', redirect: 'error'})
      .then(function (r) { return r.ok ? r.text() : null; })
      .then(function (html) {
        if (html === null || html === chat.dataset.last) return;
        var atBottom = chat.scrollHeight - chat.scrollTop - chat.clientHeight < 60;
        chat.dataset.last = html;
        chat.innerHTML = html;
        if (atBottom) chat.scrollTop = chat.scrollHeight;
      })
      .catch(function () {});
  }, 5000);
}
"""
