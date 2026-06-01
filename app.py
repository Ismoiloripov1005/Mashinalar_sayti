import os
import sqlite3
from pathlib import Path
from uuid import uuid4

from flask import (
    Flask,
    flash,
    render_template,
    request,
    redirect,
    url_for,
    jsonify,
    session,
)

from werkzeug.utils import secure_filename

app = Flask(__name__)

app.secret_key = os.environ.get(
    "FLASK_SECRET_KEY",
    "ismoil-avto-secret"
)

DB_PATH = Path(__file__).resolve().parent / "cars.db"

UPLOAD_DIR = (
    Path(__file__).resolve().parent
    / "static"
    / "uploads"
)

ALLOWED_EXTENSIONS = {
    "png",
    "jpg",
    "jpeg",
    "webp",
    "gif"
}


# =====================================
# DATABASE
# =====================================

def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_db_connection() as conn:

        # ================= CARS =================
        conn.execute("""
        CREATE TABLE IF NOT EXISTS cars (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            model           TEXT    NOT NULL,
            narxi           TEXT    NOT NULL,
            kelgan_narxi    TEXT    DEFAULT '',
            sotildi         TEXT    DEFAULT 'Yoq',
            qolgan_soni     INTEGER DEFAULT 1,
            image           TEXT    NOT NULL
        )
        """)

        # ================= WORKERS =================
        conn.execute("""
        CREATE TABLE IF NOT EXISTS workers (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            fullname    TEXT,
            specialist  TEXT,
            experience  TEXT,
            position    TEXT,
            salary      TEXT,
            phone       TEXT
        )
        """)

        # ================= EXPENSES =================
        conn.execute("""
        CREATE TABLE IF NOT EXISTS expenses (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            nomi        TEXT    NOT NULL,
            miqdor      REAL    NOT NULL DEFAULT 0,
            sana        TEXT    NOT NULL,
            izoh        TEXT    DEFAULT ''
        )
        """)

        # ================= REPORTS =================
        conn.execute("""
        CREATE TABLE IF NOT EXISTS reports (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            sarlavha    TEXT    NOT NULL,
            tur         TEXT    NOT NULL DEFAULT 'Oylik',
            sana        TEXT    NOT NULL,
            mazmun      TEXT    DEFAULT '',
            yaratildi   TEXT    NOT NULL
        )
        """)

        conn.commit()

    _migrate_schema()


def _has_column(table_name, column_name):
    with get_db_connection() as conn:
        rows = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
        return any(row[1] == column_name for row in rows)


def _migrate_schema():
    with get_db_connection() as conn:
        if not _has_column('cars', 'qolgan_soni'):
            conn.execute("ALTER TABLE cars ADD COLUMN qolgan_soni INTEGER DEFAULT 1")
        if not _has_column('cars', 'sotildi'):
            conn.execute("ALTER TABLE cars ADD COLUMN sotildi TEXT DEFAULT 'Yo''q'")
        if not _has_column('workers', 'experience'):
            conn.execute("ALTER TABLE workers ADD COLUMN experience TEXT DEFAULT ''")
        if not _has_column('workers', 'position'):
            conn.execute("ALTER TABLE workers ADD COLUMN position TEXT DEFAULT ''")
        if not _has_column('reports', 'yaratildi'):
            conn.execute("ALTER TABLE reports ADD COLUMN yaratildi TEXT DEFAULT ''")
        conn.commit()


# =====================================
# HELPERS
# =====================================

def is_admin_logged_in():
    return session.get("is_admin") is True


def allowed_file(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
    )


def _delete_upload_file_if_local(image_url):
    if not image_url:
        return
    if "/static/uploads/" not in image_url:
        return
    name = image_url.rstrip("/").rsplit("/", 1)[-1]
    if not name:
        return
    path = UPLOAD_DIR / name
    if path.is_file():
        try:
            path.unlink()
        except OSError:
            pass


def parse_price(value):
    """Convert price string like '$1,500' or '1500000' to float."""
    try:
        cleaned = (
            str(value)
            .replace("$", "")
            .replace(",", "")
            .replace(" ", "")
        )
        return float(cleaned)
    except Exception:
        return 0.0


# =====================================
# FETCH FUNCTIONS
# =====================================

def fetch_all_cars():
    with get_db_connection() as conn:
        rows = conn.execute("""
        SELECT * FROM cars ORDER BY id DESC
        """).fetchall()
        return [dict(row) for row in rows]


def fetch_car_by_id(car_id):
    with get_db_connection() as conn:
        row = conn.execute("""
        SELECT * FROM cars WHERE id = ?
        """, (car_id,)).fetchone()
        return dict(row) if row else None


def fetch_all_workers():
    with get_db_connection() as conn:
        rows = conn.execute("""
        SELECT * FROM workers ORDER BY id DESC
        """).fetchall()
        return [dict(row) for row in rows]


def fetch_all_expenses():
    with get_db_connection() as conn:
        rows = conn.execute("""
        SELECT * FROM expenses ORDER BY id DESC
        """).fetchall()
        return [dict(row) for row in rows]


def fetch_all_reports():
    with get_db_connection() as conn:
        rows = conn.execute("""
        SELECT * FROM reports ORDER BY id DESC
        """).fetchall()
        return [dict(row) for row in rows]


def fetch_report_by_id(report_id):
    with get_db_connection() as conn:
        row = conn.execute("""
        SELECT * FROM reports WHERE id = ?
        """, (report_id,)).fetchone()
        return dict(row) if row else None


def calc_finance(cars, expenses):
    """
    Returns dict:
      - jami_kelgan    : sum of kelgan_narxi for all cars
      - jami_sotilgan  : sum of narxi for cars where sotildi='Ha'
      - jami_xarajat   : sum of all expenses
      - sof_foyda      : jami_sotilgan - jami_kelgan - jami_xarajat
      - sotilgan_soni  : count of sold cars
    """
    jami_kelgan = sum(parse_price(c["kelgan_narxi"]) for c in cars)
    jami_sotilgan = sum(
        parse_price(c["narxi"])
        for c in cars
        if str(c.get("sotildi", "")).strip().lower() in ("ha", "yes", "1", "true")
    )
    jami_xarajat = sum(float(e["miqdor"]) for e in expenses)
    sof_foyda = jami_sotilgan - jami_kelgan - jami_xarajat
    sotilgan_soni = sum(
        1 for c in cars
        if str(c.get("sotildi", "")).strip().lower() in ("ha", "yes", "1", "true")
    )
    return {
        "jami_kelgan": jami_kelgan,
        "jami_sotilgan": jami_sotilgan,
        "jami_xarajat": jami_xarajat,
        "sof_foyda": sof_foyda,
        "sotilgan_soni": sotilgan_soni,
    }


# =====================================
# HOME
# =====================================

@app.route("/")
def home():
    return render_template(
        "index.html",
        cars=fetch_all_cars()
    )


# =====================================
# LOGIN / LOGOUT
# =====================================

@app.route("/admin")
def admin_redirect():
    if is_admin_logged_in():
        return redirect(url_for("admin_page"))
    return redirect(url_for("admin_login"))


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        username = request.form.get("username")
        password = request.form.get("password")
        if username == "admin" and password == "12345":
            session["is_admin"] = True
            return redirect(url_for("admin_page"))
        return render_template(
            "admin_login.html",
            error="Login yoki parol noto'g'ri"
        )
    return render_template("admin_login.html")


@app.route("/admin/logout")
def admin_logout():
    session.pop("is_admin", None)
    return redirect(url_for("home"))


# =====================================
# ADMIN PANEL
# =====================================

@app.route("/admin/panel")
def admin_page():
    if not is_admin_logged_in():
        return redirect(url_for("admin_login"))

    cars     = fetch_all_cars()
    workers  = fetch_all_workers()
    expenses = fetch_all_expenses()
    reports  = fetch_all_reports()
    finance  = calc_finance(cars, expenses)

    return render_template(
        "admin.html",
        cars=cars,
        workers=workers,
        expenses=expenses,
        reports=reports,
        finance=finance,
        total_cars=len(cars),
        total_workers=len(workers),
    )


# =====================================
# ADD CAR
# =====================================

@app.route("/admin/add", methods=["POST"])
def add_car():
    if not is_admin_logged_in():
        return redirect(url_for("admin_login"))

    model        = request.form.get("model", "").strip()
    narxi        = request.form.get("narxi", "").strip()
    kelgan_narxi = request.form.get("kelgan_narxi", "").strip()
    qolgan_soni  = request.form.get("qolgan_soni", "1").strip()
    sotildi      = request.form.get("sotildi", "Yo'q").strip()

    uploaded_image = request.files.get("image_file")

    if not uploaded_image or uploaded_image.filename == "":
        flash("Rasm tanlang", "error")
        return redirect(url_for("admin_page"))

    if not allowed_file(uploaded_image.filename):
        flash("Rasm formati noto'g'ri", "error")
        return redirect(url_for("admin_page"))

    original_name = secure_filename(uploaded_image.filename)
    extension     = original_name.rsplit(".", 1)[1].lower()
    saved_name    = f"{uuid4().hex}.{extension}"
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    uploaded_image.save(UPLOAD_DIR / saved_name)
    image_url = f"/static/uploads/{saved_name}"

    with get_db_connection() as conn:
        conn.execute("""
        INSERT INTO cars (model, narxi, kelgan_narxi, sotildi, qolgan_soni, image)
        VALUES (?, ?, ?, ?, ?, ?)
        """, (model, narxi, kelgan_narxi, sotildi, qolgan_soni, image_url))
        conn.commit()

    flash("Mashina qo'shildi", "success")
    return redirect(url_for("admin_page"))


# =====================================
# UPDATE CAR
# =====================================

@app.route("/admin/update", methods=["POST"])
def update_car():
    if not is_admin_logged_in():
        return redirect(url_for("admin_login"))

    car_id       = request.form.get("id")
    model        = request.form.get("model", "").strip()
    narxi        = request.form.get("narxi", "").strip()
    kelgan_narxi = request.form.get("kelgan_narxi", "").strip()
    qolgan_soni  = request.form.get("qolgan_soni", "1").strip()
    sotildi      = request.form.get("sotildi", "Yo'q").strip()

    existing = fetch_car_by_id(car_id)
    if not existing:
        flash("Mashina topilmadi", "error")
        return redirect(url_for("admin_page"))

    image_url      = existing["image"]
    uploaded_image = request.files.get("image_file")

    if uploaded_image and uploaded_image.filename != "":
        if allowed_file(uploaded_image.filename):
            original_name = secure_filename(uploaded_image.filename)
            extension     = original_name.rsplit(".", 1)[1].lower()
            saved_name    = f"{uuid4().hex}.{extension}"
            uploaded_image.save(UPLOAD_DIR / saved_name)
            _delete_upload_file_if_local(image_url)
            image_url = f"/static/uploads/{saved_name}"

    with get_db_connection() as conn:
        conn.execute("""
        UPDATE cars
        SET model=?, narxi=?, kelgan_narxi=?, sotildi=?, qolgan_soni=?, image=?
        WHERE id=?
        """, (model, narxi, kelgan_narxi, sotildi, qolgan_soni, image_url, car_id))
        conn.commit()

    flash("Mashina yangilandi", "success")
    return redirect(url_for("admin_page"))


# =====================================
# DELETE CAR
# =====================================

@app.route("/admin/delete/<int:car_id>", methods=["POST"])
def delete_car(car_id):
    if not is_admin_logged_in():
        return redirect(url_for("admin_login"))

    car = fetch_car_by_id(car_id)
    if car:
        _delete_upload_file_if_local(car["image"])
        with get_db_connection() as conn:
            conn.execute("DELETE FROM cars WHERE id=?", (car_id,))
            conn.commit()
        flash("Mashina o'chirildi", "success")

    return redirect(url_for("admin_page"))


# =====================================
# WORKERS CRUD
# =====================================

@app.route("/admin/add_worker", methods=["POST"])
def add_worker():
    if not is_admin_logged_in():
        return redirect(url_for("admin_login"))

    with get_db_connection() as conn:
        conn.execute("""
        INSERT INTO workers (fullname, specialist, experience, position, salary, phone)
        VALUES (?, ?, ?, ?, ?, ?)
        """, (
            request.form.get("fullname"),
            request.form.get("specialist"),
            request.form.get("experience"),
            request.form.get("position"),
            request.form.get("salary"),
            request.form.get("phone"),
        ))
        conn.commit()

    flash("Hodim qo'shildi", "success")
    return redirect(url_for("admin_page"))


@app.route("/admin/update_worker", methods=["POST"])
def update_worker():
    if not is_admin_logged_in():
        return redirect(url_for("admin_login"))

    worker_id = request.form.get("id")
    with get_db_connection() as conn:
        conn.execute("""
        UPDATE workers
        SET fullname=?, specialist=?, experience=?, position=?, salary=?, phone=?
        WHERE id=?
        """, (
            request.form.get("fullname"),
            request.form.get("specialist"),
            request.form.get("experience"),
            request.form.get("position"),
            request.form.get("salary"),
            request.form.get("phone"),
            worker_id,
        ))
        conn.commit()

    flash("Hodim yangilandi", "success")
    return redirect(url_for("admin_page"))


@app.route("/admin/delete_worker/<int:worker_id>", methods=["POST"])
def delete_worker(worker_id):
    if not is_admin_logged_in():
        return redirect(url_for("admin_login"))

    with get_db_connection() as conn:
        conn.execute("DELETE FROM workers WHERE id=?", (worker_id,))
        conn.commit()

    flash("Hodim o'chirildi", "success")
    return redirect(url_for("admin_page"))


# =====================================
# EXPENSES CRUD
# =====================================

@app.route("/admin/add_expense", methods=["POST"])
def add_expense():
    if not is_admin_logged_in():
        return redirect(url_for("admin_login"))

    nomi   = request.form.get("nomi", "").strip()
    miqdor = request.form.get("miqdor", "0").strip()
    sana   = request.form.get("sana", "").strip()
    izoh   = request.form.get("izoh", "").strip()

    try:
        miqdor = float(miqdor.replace(",", "").replace("$", ""))
    except Exception:
        miqdor = 0.0

    with get_db_connection() as conn:
        conn.execute("""
        INSERT INTO expenses (nomi, miqdor, sana, izoh)
        VALUES (?, ?, ?, ?)
        """, (nomi, miqdor, sana, izoh))
        conn.commit()

    flash("Xarajat qo'shildi", "success")
    return redirect(url_for("admin_page"))


@app.route("/admin/delete_expense/<int:expense_id>", methods=["POST"])
def delete_expense(expense_id):
    if not is_admin_logged_in():
        return redirect(url_for("admin_login"))

    with get_db_connection() as conn:
        conn.execute("DELETE FROM expenses WHERE id=?", (expense_id,))
        conn.commit()

    flash("Xarajat o'chirildi", "success")
    return redirect(url_for("admin_page"))


# =====================================
# REPORTS CRUD
# =====================================

@app.route("/admin/add_report", methods=["POST"])
def add_report():
    if not is_admin_logged_in():
        return redirect(url_for("admin_login"))

    from datetime import date
    sarlavha = request.form.get("sarlavha", "").strip()
    tur      = request.form.get("tur", "Oylik").strip()
    sana     = request.form.get("sana", "").strip()
    mazmun   = request.form.get("mazmun", "").strip()

    with get_db_connection() as conn:
        conn.execute("""
        INSERT INTO reports (sarlavha, tur, sana, mazmun, yaratildi)
        VALUES (?, ?, ?, ?, ?)
        """, (sarlavha, tur, sana, mazmun, str(date.today())))
        conn.commit()

    flash("Hisobot qo'shildi", "success")
    return redirect(url_for("admin_page"))


@app.route("/admin/update_report", methods=["POST"])
def update_report():
    if not is_admin_logged_in():
        return redirect(url_for("admin_login"))

    report_id = request.form.get("id")
    sarlavha  = request.form.get("sarlavha", "").strip()
    tur       = request.form.get("tur", "Oylik").strip()
    sana      = request.form.get("sana", "").strip()
    mazmun    = request.form.get("mazmun", "").strip()

    with get_db_connection() as conn:
        conn.execute("""
        UPDATE reports
        SET sarlavha=?, tur=?, sana=?, mazmun=?
        WHERE id=?
        """, (sarlavha, tur, sana, mazmun, report_id))
        conn.commit()

    flash("Hisobot yangilandi", "success")
    return redirect(url_for("admin_page"))


@app.route("/admin/delete_report/<int:report_id>", methods=["POST"])
def delete_report(report_id):
    if not is_admin_logged_in():
        return redirect(url_for("admin_login"))

    with get_db_connection() as conn:
        conn.execute("DELETE FROM reports WHERE id=?", (report_id,))
        conn.commit()

    flash("Hisobot o'chirildi", "success")
    return redirect(url_for("admin_page"))


@app.route("/admin/download_report/<int:report_id>")
def download_report(report_id):
    if not is_admin_logged_in():
        return redirect(url_for("admin_login"))

    report = fetch_report_by_id(report_id)
    if not report:
        flash("Hisobot topilmadi", "error")
        return redirect(url_for("admin_page"))

    from flask import Response
    content = (
        f"HISOBOT: {report['sarlavha']}\n"
        f"Tur: {report['tur']}\n"
        f"Sana: {report['sana']}\n"
        f"Yaratildi: {report['yaratildi']}\n"
        f"{'='*40}\n\n"
        f"{report['mazmun']}\n"
    )
    filename = f"hisobot_{report_id}.txt"
    return Response(
        content,
        mimetype="text/plain",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


# =====================================
# API
# =====================================

@app.route("/api/cars")
def get_cars():
    return jsonify(fetch_all_cars())


# =====================================
# START
# =====================================

init_db()
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

if __name__ == "__main__":
    app.run(debug=True)