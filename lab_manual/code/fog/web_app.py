"""Flask web app on the fog node: QR check-out pages and the dashboard."""
import io
import time

import qrcode
from flask import Flask, abort, redirect, render_template_string, request, send_file, url_for

import db

LOAN_DAYS = 7

app = Flask(__name__)

STYLE = """<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
  body { font-family: sans-serif; max-width: 52em; margin: 1em auto; padding: 0 1em; }
  table { border-collapse: collapse; width: 100%; margin-bottom: 1.5em; }
  th, td { border-bottom: 1px solid #ccc; padding: .3em .5em; text-align: left; }
  .empty, .alert { color: #b00020; } .occupied { color: #1b7f3a; }
  input, button { font-size: 1.1em; padding: .4em; }
</style>"""

ITEM_PAGE = STYLE + """
<title>{{ item.name }}</title>
<h1>{{ item.name }}</h1>
<p>Home slot: {{ item.slot }}</p>
{% if message %}<p><strong>{{ message }}</strong></p>{% endif %}
<form method="post">
{% if loan %}
  <p>On loan to member {{ loan.user }}, due {{ loan.due_at | t }}.</p>
  <button name="action" value="return">Return</button>
{% else %}
  <p>Available.</p>
  <label>Member ID <input name="user" required></label>
  <button name="action" value="borrow">Borrow</button>
{% endif %}
</form>
"""

DASHBOARD = STYLE + """
<title>Workshop dashboard</title>
<meta http-equiv="refresh" content="5">
<h1>Workshop dashboard</h1>
<h2>Slots</h2>
<table><tr><th>Slot</th><th>Item</th><th>State</th><th>Since</th></tr>
{% for s in slots %}
  <tr><td>{{ s.slot }}</td><td>{{ s.name }}</td><td class="{{ s.state }}">{{ s.state }}</td><td>{{ s.since | t }}</td></tr>
{% endfor %}</table>
<h2>Active loans</h2>
<table><tr><th>Item</th><th>Member</th><th>Out</th><th>Due</th></tr>
{% for l in loans %}
  <tr><td>{{ l.name }}</td><td>{{ l.user }}</td><td>{{ l.out_at | t }}</td>
      <td class="{{ 'alert' if l.due_at < now else '' }}">{{ l.due_at | t }}</td></tr>
{% else %}<tr><td colspan="4">No active loans</td></tr>{% endfor %}</table>
<h2>Open alerts</h2>
<table><tr><th>Time</th><th>Kind</th><th>Message</th><th></th></tr>
{% for a in alerts %}
  <tr><td>{{ a.ts | t }}</td><td class="alert">{{ a.kind }}</td><td>{{ a.message }}</td>
      <td><form method="post" action="{{ url_for('resolve', alert_id=a.id) }}"><button>Resolve</button></form></td></tr>
{% else %}<tr><td colspan="4">No open alerts</td></tr>{% endfor %}</table>
<p><a href="{{ url_for('qr_sheet') }}">QR codes to print</a></p>
"""

QR_SHEET = STYLE + """
<title>QR codes</title>
{% for item in items %}
  <div style="display:inline-block; text-align:center; margin:1em">
    <img src="{{ url_for('qr_code', item_id=item.id) }}" width="200"><br>{{ item.name }} (slot {{ item.slot }})
  </div>
{% endfor %}
"""


@app.template_filter("t")
def format_time(ts):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


@app.route("/")
def index():
    return redirect(url_for("dashboard"))


@app.route("/item/<int:item_id>", methods=["GET", "POST"])
def item_page(item_id):
    conn = db.connect()
    with conn:
        item = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
        if item is None:
            abort(404)
        message = None
        if request.method == "POST":
            loan = db.active_loan(conn, item_id)
            action = request.form.get("action")
            if action == "borrow" and not loan:
                user = request.form.get("user", "").strip()
                now = time.time()
                conn.execute("INSERT INTO loans (item_id, user, out_at, due_at) VALUES (?, ?, ?, ?)",
                             (item_id, user, now, now + LOAN_DAYS * 86400))
                message = f"{item['name']} is now on loan to member {user}."
            elif action == "return" and loan:
                conn.execute("UPDATE loans SET returned_at = ? WHERE id = ?", (time.time(), loan["id"]))
                message = f"Return registered. Put {item['name']} back in slot {item['slot']}."
        loan = db.active_loan(conn, item_id)
    conn.close()
    return render_template_string(ITEM_PAGE, item=item, loan=loan, message=message)


@app.route("/dashboard")
def dashboard():
    conn = db.connect()
    slots = conn.execute("SELECT s.*, i.name FROM slots s LEFT JOIN items i ON i.slot = s.slot "
                         "ORDER BY s.slot").fetchall()
    loans = conn.execute("SELECT l.*, i.name FROM loans l JOIN items i ON i.id = l.item_id "
                         "WHERE l.returned_at IS NULL ORDER BY l.due_at").fetchall()
    alerts = conn.execute("SELECT * FROM alerts WHERE resolved = 0 ORDER BY ts DESC").fetchall()
    conn.close()
    return render_template_string(DASHBOARD, slots=slots, loans=loans, alerts=alerts, now=time.time())


@app.route("/alerts/<int:alert_id>/resolve", methods=["POST"])
def resolve(alert_id):
    conn = db.connect()
    with conn:
        conn.execute("UPDATE alerts SET resolved = 1 WHERE id = ?", (alert_id,))
    conn.close()
    return redirect(url_for("dashboard"))


@app.route("/qr")
def qr_sheet():
    conn = db.connect()
    items = conn.execute("SELECT * FROM items ORDER BY id").fetchall()
    conn.close()
    return render_template_string(QR_SHEET, items=items)


@app.route("/qr/<int:item_id>.png")
def qr_code(item_id):
    # The QR code holds the address this page was opened with,
    # so open /qr through the Pi's IP address, not localhost.
    img = qrcode.make(url_for("item_page", item_id=item_id, _external=True))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    buf.seek(0)
    return send_file(buf, mimetype="image/png")


if __name__ == "__main__":
    db.init()
    app.run(host="0.0.0.0", port=5000)
