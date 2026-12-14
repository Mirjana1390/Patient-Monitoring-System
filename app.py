import math
import re
import secrets

import pyodbc
from flask import Flask, abort, g, redirect, render_template_string, request, session, url_for
from markupsafe import Markup
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.secret_key = secrets.token_hex(32)
app.config.update(
    MAX_CONTENT_LENGTH=16384,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
)

CONNECTION_STRING = (
    r"DRIVER={ODBC Driver 18 for SQL Server};"
    r"SERVER=localhost\SQLEXPRESS;"
    "DATABASE=patient_monitor;"
    "Trusted_Connection=yes;"
    "Encrypt=yes;"
    "TrustServerCertificate=yes;"
)
METRICS = (
    "Blood Pressure - Systolic (mmHg)",
    "Blood Pressure - Diastolic (mmHg)",
    "Blood Sugar (mg/dL)",
    "Body Temperature (°C)",
    "Heart Rate (bpm)",
    "Oxygen Saturation (%)",
)

LAYOUT = """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{{ title }} | Patient Monitor</title>
<link rel="stylesheet" href="{{ url_for('static', filename='style.css') }}">
</head>
<body>
  <header>Patient Monitor</header>
  <main>
    <nav>
      <h1>{{ title }}</h1>
      {% if session.get('username') %}
        <form method="post" action="{{ url_for('logout') }}">
          <input type="hidden" name="csrf" value="{{ csrf }}">
          <button>Sign out</button>
        </form>
      {% endif %}
    </nav>
    {% if error %}<p class="error" role="alert">{{ error }}</p>{% endif %}
    {{ content }}
  </main>
</body>
</html>
"""

TOKEN = '<input type="hidden" name="csrf" value="{{ csrf }}">'

ACCOUNT_FIELDS = """
<label>Full name <input name="name" maxlength="100" required></label>
<label>Username
  <input name="username" pattern="[A-Za-z0-9_]{3,40}" autocomplete="username" required>
</label>
<label>Password
  <input name="password" type="password" minlength="8" maxlength="128"
         autocomplete="new-password" required>
</label>
"""

HISTORY = """
<section>
  <h2>Measurement history</h2>
  {% if readings %}
    <table>
      <thead><tr><th>ID</th><th>Measurement</th><th>Value</th><th>Status</th><th>Time (UTC)</th></tr></thead>
      <tbody>
  {% for id, metric, value, status, time in readings %}
    <tr{% if status in ('Pending review', 'Reviewed') %} class="reading-alert"{% endif %}>
      <td>{{ id }}</td>
      <td>{{ metric }}</td>
      <td>{{ value }}</td>
      <td>{{ status }}</td>
      <td>{{ time }}</td>
    </tr>
  {% endfor %}
</tbody>
    </table>
  {% else %}<p>No readings yet.</p>{% endif %}
</section>
<section>
  <h2>Follow-up messages</h2>
  {% for reading_id, body, time in messages %}
    <article>
      <strong>{{ 'Reading #' ~ reading_id if reading_id is not none else 'General message' }}</strong>
      <p>{{ body }}</p>
      <small>{{ time }} UTC</small>
    </article>
  {% else %}<p>No messages yet.</p>{% endfor %}
</section>
"""


def page(title, template, error="", **values):
    csrf = session.setdefault("csrf", secrets.token_hex(24))
    content = render_template_string(template, csrf=csrf, **values)
    return render_template_string(
        LAYOUT, title=title, content=Markup(content), csrf=csrf, error=error
    )


@app.before_request
def check_csrf():
    if request.method == "POST":
        expected = session.get("csrf", "")
        supplied = request.form.get("csrf", "")
        if not expected or not secrets.compare_digest(expected.encode(), supplied.encode()):
            abort(403)


def database():
    if "db" not in g:
        g.db = pyodbc.connect(CONNECTION_STRING, timeout=5)
    return g.db


@app.teardown_appcontext
def close_database(_error):
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()


def query(sql, *params):
    cursor = database().cursor()
    try:
        cursor.execute(sql, *params)
        return cursor.fetchall()
    finally:
        cursor.close()


def write(sql, *params):
    cursor = database().cursor()
    try:
        cursor.execute(sql, *params)
        return cursor.rowcount
    finally:
        cursor.close()


def field(name):
    return request.form.get(name, "")


def create_account(role, assigned_doctor=None):
    name = field("name").strip()
    username = field("username").strip().lower()
    password = field("password")

    if not 1 <= len(name) <= 100:
        raise ValueError("Enter a full name.")
    if not re.fullmatch(r"[a-z0-9_]{3,40}", username):
        raise ValueError("Use 3–40 letters, numbers, or underscores for the username.")
    if not 8 <= len(password) <= 128:
        raise ValueError("Use a password with 8–128 characters.")

    try:
        write(
            "INSERT INTO dbo.users "
            "(username, display_name, role, password_hash, assigned_doctor) "
            "VALUES (?, ?, ?, ?, ?)",
            username, name, role, generate_password_hash(password), assigned_doctor,
        )
        database().commit()
    except pyodbc.IntegrityError as error:
        database().rollback()
        raise ValueError("That username is already in use.") from error
    return username


def history(patient):
    return {
        "readings": query(
            "SELECT TOP (50) id, metric, value, status, recorded_at "
            "FROM dbo.readings WHERE patient=? ORDER BY id DESC", patient,
        ),
        "messages": query(
            "SELECT TOP (50) reading_id, body, sent_at "
            "FROM dbo.messages WHERE patient=? ORDER BY id DESC", patient,
        ),
    }


@app.get("/")
def home():
    if session.get("role") == "doctor":
        return redirect(url_for("doctor_dashboard"))
    if session.get("role") == "patient":
        return redirect(url_for("patient_dashboard"))

    return page("Choose your role", """
      <div class="grid">
        <a class="card" href="{{ url_for('login', role='doctor') }}">
          <h2>Doctor</h2>Manage patients, review readings, and send follow-ups.
        </a>
        <a class="card" href="{{ url_for('login', role='patient') }}">
          <h2>Patient</h2>Submit readings and view messages from your doctor.
        </a>
      </div>
    """)


@app.route("/register/doctor", methods=["GET", "POST"])
def register_doctor():
    error = ""
    if request.method == "POST":
        try:
            create_account("doctor")
            return redirect(url_for("login", role="doctor"))
        except ValueError as exc:
            error = str(exc)

    return page("Register as a doctor", """
      <a href="{{ url_for('login', role='doctor') }}">Back to doctor sign-in</a>
      <section>
        <form method="post">
    """ + TOKEN + ACCOUNT_FIELDS + """
          <button>Create doctor account</button>
        </form>
      </section>
    """, error)


@app.route("/register/patient", methods=["GET", "POST"])
def register_patient():
    doctors = dict(query(
        "SELECT username, display_name FROM dbo.users WHERE role=? "
        "ORDER BY display_name, username",
        "doctor",
    ))
    selected_doctor = field("doctor")
    error = ""

    if request.method == "POST":
        if selected_doctor not in doctors:
            error = "Choose a registered doctor."
        else:
            try:
                create_account("patient", assigned_doctor=selected_doctor)
                return redirect(url_for("login", role="patient"))
            except ValueError as exc:
                error = str(exc)

    return page("Register as a patient", """
      <a href="{{ url_for('login', role='patient') }}">Back to patient sign-in</a>
      <section>
        {% if doctors %}
          <form method="post">
    """ + TOKEN + ACCOUNT_FIELDS + """
            <label>Choose your doctor
              <select name="doctor" required>
                <option value="">Select a doctor</option>
                {% for username, name in doctors.items() %}
                  <option value="{{ username }}"
                          {% if username == selected_doctor %}selected{% endif %}>
                    {{ name }} ({{ username }})
                  </option>
                {% endfor %}
              </select>
            </label>
            <button>Create patient account</button>
          </form>
        {% else %}
          <p>No doctors have registered yet.</p>
          <p><a href="{{ url_for('register_doctor') }}">Register a doctor first</a></p>
        {% endif %}
      </section>
    """, error, doctors=doctors, selected_doctor=selected_doctor)


@app.route("/login/<role>", methods=["GET", "POST"])
def login(role):
    if role not in ("doctor", "patient"):
        abort(404)

    error = ""
    if request.method == "POST":
        username = field("username").strip().lower()
        password = field("password")
        accounts = query(
            "SELECT password_hash FROM dbo.users WHERE username=? AND role=?",
            username, role,
        )
        if accounts and len(password) <= 128 and check_password_hash(accounts[0][0], password):
            session.clear()
            session.update(username=username, role=role)
            return redirect(url_for("home"))
        error = "Check your username and password and try again."

    return page(f"{role.title()} sign-in", """
      <a href="{{ url_for('home') }}">Choose a different role</a>
      <section>
        <form method="post">
    """ + TOKEN + """
          <label>Username <input name="username" autocomplete="username" required></label>
          <label>Password
            <input name="password" type="password" autocomplete="current-password" required>
          </label>
          <button>Sign in</button>
        </form>

        {% if role == 'doctor' %}
          <aside class="demo-login" aria-label="Doctor demo credentials">
            <h2>For demo use</h2>
            <p>
              <strong>Username:</strong> <code>Mirjana</code><br>
              <strong>Password:</strong> <code>mirjana1303</code>
            </p>
          </aside>
          <p><a href="{{ url_for('register_doctor') }}">New doctor? Register here</a></p>
        {% else %}
          <aside class="demo-login" aria-label="Patient demo credentials">
            <h2>For demo use</h2>
            <p>
              <strong>Username:</strong> <code>alex</code><br>
              <strong>Password:</strong> <code>alexmorgan</code>
            </p>
          </aside>
          <p><a href="{{ url_for('register_patient') }}">New patient? Register here</a></p>
        {% endif %}
      </section>
    """, error, role=role)


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))


@app.route("/patient", methods=["GET", "POST"])
def patient_dashboard():
    if session.get("role") != "patient":
        return redirect(url_for("login", role="patient"))

    patient = session["username"]
    limits = {
        metric: (low, high)
        for metric, low, high in query(
            "SELECT metric, low, high FROM dbo.settings WHERE patient=? ORDER BY metric",
            patient,
        )
    }
    error = ""

    if request.method == "POST":
        metric = field("metric")
        try:
            value = float(field("value"))
            if metric not in METRICS or not math.isfinite(value):
                raise ValueError
        except ValueError:
            error = "Choose a measurement and enter a valid number."
        else:
            bounds = limits.get(metric)
            status = "No limits set"
            if bounds is not None:
                low, high = bounds
                status = "Within limits" if low <= value <= high else "Pending review"
            write(
                "INSERT INTO dbo.readings (patient, metric, value, status) VALUES (?, ?, ?, ?)",
                patient, metric, value, status,
            )
            database().commit()
            return redirect(url_for("patient_dashboard"))

    return page("Patient dashboard", """
      <section>
        <h2>Submit a reading</h2>
        <p>Readings are flagged for review when they fall outside limits set by your doctor.</p>
        {% if metrics %}
          <form method="post">
    """ + TOKEN + """
            <label>Measurement
              <select name="metric">{% for metric in metrics %}<option>{{ metric }}</option>{% endfor %}</select>
            </label>
            <label>Value <input type="number" step="any" name="value" required></label>
            <button>Submit reading</button>
          </form>
        {% else %}<p>Ask your doctor to configure a measurement first.</p>{% endif %}
      </section>
    """ + HISTORY, error, metrics=METRICS, **history(patient))


def update_patient(patient, action):
    if action == "settings":
        metric = field("metric")
        try:
            low, high = float(field("low")), float(field("high"))
        except ValueError:
            raise ValueError("Enter valid lower and upper limits.") from None
        if metric not in METRICS or not (math.isfinite(low) and math.isfinite(high) and low < high):
            raise ValueError("Choose a measurement and set the lower limit below the upper limit.")

        updated = write(
            "UPDATE dbo.settings WITH (UPDLOCK, HOLDLOCK) "
            "SET low=?, high=? WHERE patient=? AND metric=?",
            low, high, patient, metric,
        )
        if updated == 0:
            write(
                "INSERT INTO dbo.settings (patient, metric, low, high) VALUES (?, ?, ?, ?)",
                patient, metric, low, high,
            )
        return

    if action not in ("review", "message"):
        abort(400)

    body = field("body").strip()
    if not 1 <= len(body) <= 1000:
        raise ValueError("Enter a message of up to 1,000 characters.")

    reading_id = None
    if action == "review":
        raw_id = field("reading_id")
        if not re.fullmatch(r"[0-9]{1,10}", raw_id) or not 1 <= int(raw_id) <= 2147483647:
            raise ValueError("Choose a valid reading.")
        reading_id = int(raw_id)
        updated = write(
            "UPDATE dbo.readings SET status='Reviewed' "
            "WHERE id=? AND patient=? AND status='Pending review'",
            reading_id, patient,
        )
        if updated != 1:
            raise ValueError("This reading is no longer pending review.")

    write(
        "INSERT INTO dbo.messages (patient, reading_id, body) VALUES (?, ?, ?)",
        patient, reading_id, body,
    )


DOCTOR_ROSTER = """
<div class="grid">
  <section>
    <h2>Assigned patients</h2>
    {% for username, name in patients.items() %}
      <p><a href="{{ url_for('doctor_dashboard', patient=username) }}">{{ name }} ({{ username }})</a></p>
    {% else %}<p>No patients assigned yet.</p>{% endfor %}
  </section>
  <section>
    <h2>Add a patient</h2>
    <form method="post" action="{{ url_for('doctor_dashboard') }}">
      <input type="hidden" name="action" value="add">
""" + TOKEN + ACCOUNT_FIELDS + """
      <button>Add patient</button>
    </form>
  </section>
</div>
"""

DOCTOR_RECORD = """
<h2>Viewing {{ patients[patient] }}</h2>
<div class="grid">
  <section>
    <h2>Pending alerts</h2>
    {% for id, metric, value in alerts %}
      <article class="reading-alert">
        <p><strong>Reading #{{ id }} · {{ metric }} · {{ value }}</strong></p>
        <form method="post">
""" + TOKEN + """
          <input type="hidden" name="action" value="review">
          <input type="hidden" name="reading_id" value="{{ id }}">
          <label>Follow-up <textarea name="body" maxlength="1000" required></textarea></label>
          <button>Mark reviewed and send</button>
        </form>
      </article>
    {% else %}<p>No pending alerts.</p>{% endfor %}
  </section>

  <section>
    <h2>Monitoring settings</h2>
    {% for metric, low, high in settings %}<p>{{ metric }} · {{ low }} to {{ high }}</p>{% endfor %}
    <form method="post">
""" + TOKEN + """
      <input type="hidden" name="action" value="settings">
      <label>Measurement
        <select name="metric">{% for metric in metrics %}<option>{{ metric }}</option>{% endfor %}</select>
      </label>
      <label>Lower limit <input name="low" type="number" step="any" required></label>
      <label>Upper limit <input name="high" type="number" step="any" required></label>
      <button>Save limits</button>
    </form>
  </section>
</div>
<section>
  <h2>Send a general message</h2>
  <form method="post">
""" + TOKEN + """
    <input type="hidden" name="action" value="message">
    <label>Message <textarea name="body" maxlength="1000" required></textarea></label>
    <button>Send message</button>
  </form>
</section>
"""


@app.route("/doctor", methods=["GET", "POST"])
def doctor_dashboard():
    if session.get("role") != "doctor":
        return redirect(url_for("login", role="doctor"))

    doctor = session["username"]
    patients = dict(query(
        "SELECT username, display_name FROM dbo.users "
        "WHERE assigned_doctor=? AND role='patient' ORDER BY display_name",
        doctor,
    ))
    patient = request.args.get("patient", next(iter(patients), ""))
    if patient and patient not in patients:
        abort(403)

    error = ""
    if request.method == "POST":
        action = field("action")
        try:
            if action == "add":
                new_patient = create_account("patient", doctor)
                return redirect(url_for("doctor_dashboard", patient=new_patient))
            if not patient:
                abort(400)
            update_patient(patient, action)
            database().commit()
            return redirect(url_for("doctor_dashboard", patient=patient))
        except ValueError as exc:
            database().rollback()
            error = str(exc)

    if not patient:
        return page("Doctor dashboard", DOCTOR_ROSTER, error, patients=patients)

    return page(
        "Doctor dashboard", DOCTOR_ROSTER + DOCTOR_RECORD + HISTORY, error,
        patients=patients, patient=patient, metrics=METRICS,
        alerts=query(
            "SELECT id, metric, value FROM dbo.readings "
            "WHERE patient=? AND status='Pending review' ORDER BY id", patient,
        ),
        settings=query(
            "SELECT metric, low, high FROM dbo.settings WHERE patient=? ORDER BY metric", patient,
        ),
        **history(patient),
    )


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8765)