import os
import io
import csv
import json
import zipfile
from datetime import datetime
from functools import wraps

from flask import (
    Flask, render_template, redirect, url_for,
    request, session, flash, send_file, g
)
import pyodbc
from werkzeug.security import generate_password_hash, check_password_hash
import markupsafe

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "cambiar-esta-clave-secreta")

DB_SERVER   = os.environ.get("DB_SERVER",   r"072008")
DB_DATABASE = os.environ.get("DB_DATABASE", "LibreriaDB")
DB_DRIVER   = os.environ.get("DB_DRIVER",  "ODBC Driver 17 for SQL Server")
DB_TRUSTED  = os.environ.get("DB_TRUSTED", "no")
DB_USER     = os.environ.get("DB_USER",    "RENE")
DB_PASSWORD = os.environ.get("DB_PASSWORD","151276")


def get_conn():
    if "db" not in g:
        if DB_TRUSTED.lower() == "yes":
            conn_str = (
                f"DRIVER={{{DB_DRIVER}}};"
                f"SERVER={DB_SERVER};"
                f"DATABASE={DB_DATABASE};"
                "Trusted_Connection=yes;"
            )
        else:
            conn_str = (
                f"DRIVER={{{DB_DRIVER}}};"
                f"SERVER={DB_SERVER};"
                f"DATABASE={DB_DATABASE};"
                f"UID={DB_USER};PWD={DB_PASSWORD};"
            )
        g.db = pyodbc.connect(conn_str, autocommit=False)
    return g.db


@app.teardown_appcontext
def close_conn(exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def query(sql, params=(), one=False, commit=False):
    conn   = get_conn()
    cursor = conn.cursor()
    cursor.execute(sql, params)
    if commit:
        conn.commit()
        return None
    cols = [c[0] for c in cursor.description] if cursor.description else []
    rows = [dict(zip(cols, row)) for row in cursor.fetchall()]
    return rows[0] if one and rows else (None if one else rows)


class CurrentUser:
    def __init__(self, row):
        self.IdUsuario = row["IdUsuario"]
        self.Nombre    = row["Nombre"]
        self.Email     = row["Email"]
        self.Activo    = row["Activo"]
    def __bool__(self):
        return True


def get_current_user():
    uid = session.get("user_id")
    if not uid:
        return None
    row = query("SELECT * FROM Usuarios WHERE IdUsuario=?", (uid,), one=True)
    return CurrentUser(row) if row else None


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated


@app.context_processor
def inject_globals():
    return {
        "current_user": get_current_user(),
        "now": datetime.now().strftime("%d/%m/%Y %H:%M"),
        "session_user_id": session.get("user_id"),
    }


@app.route("/", methods=["GET", "POST"])
@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id"):
        return redirect(url_for("dashboard"))

    error     = None
    email_val = ""
    remember  = False

    if request.method == "POST":
        email    = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        remember = bool(request.form.get("remember"))
        email_val = email

        try:
            user = query("SELECT * FROM Usuarios WHERE Email=?", (email,), one=True)
        except Exception as e:
            error = f"Error de conexion: {e}"
            return render_template("login.html", error=error,
                                   email_val=email_val, remember=remember)

        if user and user.get("Activo") == 1:
            stored = user.get("PasswordHash") or ""
            # Acepta werkzeug hash O texto plano
            if stored.startswith("pbkdf2:") or stored.startswith("scrypt:"):
                pw_ok = check_password_hash(stored, password)
            else:
                pw_ok = (stored == password)

            if pw_ok:
                session.permanent = remember
                session["user_id"] = user["IdUsuario"]
                flash(f"Bienvenido, {user['Nombre']}!", "success")
                return redirect(url_for("dashboard"))

        error = "Correo o contrasena incorrectos."

    return render_template("login.html", error=error,
                           email_val=email_val, remember=remember)


@app.route("/logout")
def logout():
    session.clear()
    flash("Sesion cerrada.", "success")
    return redirect(url_for("login"))


# DIAGNOSTICO — visita /test-db para verificar conexion y ver hash guardado
@app.route("/test-db")
def test_db():
    try:
        rows = query("SELECT Email, Activo, LEFT(PasswordHash,40) AS hash_inicio FROM Usuarios")
        html = "<h3>Conexion OK</h3><pre>"
        for r in rows:
            html += f"Email: {r['Email']}  Activo: {r['Activo']}  Hash: {r['hash_inicio']}\n"
        html += "</pre>"
        return html
    except Exception as e:
        return f"<pre>ERROR:\n{e}</pre>", 500


@app.route("/dashboard")
@login_required
def dashboard():
    stats = {
        "total_libros":   (query("SELECT COUNT(*) AS n FROM Libros",      one=True) or {}).get("n", 0),
        "total_ventas":   (query("SELECT COUNT(*) AS n FROM Ventas",      one=True) or {}).get("n", 0),
        "ingresos":       (query("SELECT ISNULL(SUM(total),0) AS n FROM Ventas", one=True) or {}).get("n", 0),
        "total_cats":     (query("SELECT COUNT(*) AS n FROM Categorias",  one=True) or {}).get("n", 0),
        "total_usuarios": (query("SELECT COUNT(*) AS n FROM Usuarios WHERE Activo=1", one=True) or {}).get("n", 0),
        "stock_bajo":     (query("SELECT COUNT(*) AS n FROM Libros WHERE stock < 5", one=True) or {}).get("n", 0),
    }
    recientes  = query("SELECT TOP 10 id, cliente, total, fecha FROM Ventas ORDER BY fecha DESC")
    top_libros = query(
        """SELECT TOP 10 l.titulo, SUM(d.cantidad) AS vendidos
           FROM DetalleVenta d JOIN Libros l ON l.id = d.libro_id
           GROUP BY l.titulo ORDER BY vendidos DESC"""
    )
    return render_template("dashboard.html", active="dashboard",
                           stats=stats, recientes=recientes or [],
                           top_libros=top_libros or [])


@app.route("/libros")
@login_required
def libros():
    libros_lst = query(
        """SELECT l.*, c.nombre AS categoria_nombre FROM Libros l
           LEFT JOIN Categorias c ON c.id = l.categoria_id ORDER BY l.titulo"""
    )
    categorias = query("SELECT id, nombre FROM Categorias ORDER BY nombre")
    return render_template("libros.html", active="libros",
                           libros=libros_lst or [], categorias=categorias or [])

@app.route("/libros/add", methods=["POST"])
@login_required
def add_libro():
    f = request.form
    query(
        """INSERT INTO Libros (titulo,autor,isbn,precio,stock,categoria_id,editorial,anio_publicacion,descripcion,fecha_registro)
           VALUES (?,?,?,?,?,?,?,?,?,GETDATE())""",
        (f.get("titulo"), f.get("autor"), f.get("isbn") or None,
         f.get("precio") or 0, f.get("stock") or 0, f.get("categoria_id") or None,
         f.get("editorial") or None, f.get("anio_publicacion") or None, f.get("descripcion") or None),
        commit=True)
    flash("Libro agregado.", "success")
    return redirect(url_for("libros"))

@app.route("/libros/edit/<int:id>", methods=["POST"])
@login_required
def edit_libro(id):
    f = request.form
    query(
        """UPDATE Libros SET titulo=?,autor=?,isbn=?,precio=?,stock=?,
           categoria_id=?,editorial=?,anio_publicacion=?,descripcion=? WHERE id=?""",
        (f.get("titulo"), f.get("autor"), f.get("isbn") or None,
         f.get("precio") or 0, f.get("stock") or 0, f.get("categoria_id") or None,
         f.get("editorial") or None, f.get("anio_publicacion") or None,
         f.get("descripcion") or None, id), commit=True)
    flash("Libro actualizado.", "success")
    return redirect(url_for("libros"))

@app.route("/libros/delete/<int:id>")
@login_required
def delete_libro(id):
    query("DELETE FROM Libros WHERE id=?", (id,), commit=True)
    flash("Libro eliminado.", "success")
    return redirect(url_for("libros"))


@app.route("/categorias")
@login_required
def categorias():
    cats = query(
        """SELECT c.id, c.nombre, c.descripcion, COUNT(l.id) AS total
           FROM Categorias c LEFT JOIN Libros l ON l.categoria_id = c.id
           GROUP BY c.id, c.nombre, c.descripcion ORDER BY c.nombre"""
    )
    return render_template("categorias.html", active="categorias", categorias=cats or [])

@app.route("/categorias/add", methods=["POST"])
@login_required
def add_categoria():
    f = request.form
    query("INSERT INTO Categorias (nombre, descripcion) VALUES (?,?)",
          (f.get("nombre"), f.get("descripcion") or None), commit=True)
    flash("Categoria agregada.", "success")
    return redirect(url_for("categorias"))

@app.route("/categorias/edit/<int:id>", methods=["POST"])
@login_required
def edit_categoria(id):
    f = request.form
    query("UPDATE Categorias SET nombre=?, descripcion=? WHERE id=?",
          (f.get("nombre"), f.get("descripcion") or None, id), commit=True)
    flash("Categoria actualizada.", "success")
    return redirect(url_for("categorias"))

@app.route("/categorias/delete/<int:id>")
@login_required
def delete_categoria(id):
    query("DELETE FROM Categorias WHERE id=?", (id,), commit=True)
    flash("Categoria eliminada.", "success")
    return redirect(url_for("categorias"))


@app.route("/ventas")
@login_required
def ventas():
    ventas_lst = query("SELECT * FROM Ventas ORDER BY fecha DESC")
    return render_template("ventas.html", active="ventas", ventas=ventas_lst or [])

@app.route("/ventas/add", methods=["POST"])
@login_required
def add_venta():
    f = request.form
    fecha_raw = f.get("fecha", "").strip()
    fecha = datetime.fromisoformat(fecha_raw) if fecha_raw else datetime.now()
    query("INSERT INTO Ventas (cliente, total, fecha) VALUES (?,?,?)",
          (f.get("cliente"), f.get("total") or 0, fecha), commit=True)
    flash("Venta registrada.", "success")
    return redirect(url_for("ventas"))

@app.route("/ventas/edit/<int:id>", methods=["POST"])
@login_required
def edit_venta(id):
    f = request.form
    fecha_raw = f.get("fecha", "").strip()
    fecha = datetime.fromisoformat(fecha_raw) if fecha_raw else None
    if fecha:
        query("UPDATE Ventas SET cliente=?, total=?, fecha=? WHERE id=?",
              (f.get("cliente"), f.get("total") or 0, fecha, id), commit=True)
    else:
        query("UPDATE Ventas SET cliente=?, total=? WHERE id=?",
              (f.get("cliente"), f.get("total") or 0, id), commit=True)
    flash("Venta actualizada.", "success")
    return redirect(url_for("ventas"))

@app.route("/ventas/delete/<int:id>")
@login_required
def delete_venta(id):
    # Restore stock for all items in this sale
    items = query("SELECT libro_id, cantidad FROM DetalleVenta WHERE venta_id=?", (id,))
    for item in (items or []):
        if item.get("libro_id"):
            query("UPDATE Libros SET stock = stock + ? WHERE id=?",
                  (item["cantidad"], item["libro_id"]), commit=True)
    query("DELETE FROM DetalleVenta WHERE venta_id=?", (id,), commit=True)
    query("DELETE FROM Ventas WHERE id=?", (id,), commit=True)
    flash("Venta eliminada.", "success")
    return redirect(url_for("ventas"))

@app.route("/ventas/<int:id>")
@login_required
def ver_venta(id):
    venta = query("SELECT * FROM Ventas WHERE id=?", (id,), one=True)
    if not venta:
        flash("Venta no encontrada.", "danger")
        return redirect(url_for("ventas"))
    detalle = query(
        """SELECT d.*, l.titulo FROM DetalleVenta d
           LEFT JOIN Libros l ON l.id = d.libro_id WHERE d.venta_id=?""", (id,))
    return render_template("ver_venta.html", active="ventas", venta=venta, detalle=detalle or [])


@app.route("/detalle-ventas")
@login_required
def detalle_ventas():
    detalle    = query(
        """SELECT d.*, l.titulo, v.cliente FROM DetalleVenta d
           LEFT JOIN Libros l ON l.id = d.libro_id
           LEFT JOIN Ventas  v ON v.id = d.venta_id ORDER BY d.id DESC""")
    ventas_lst = query("SELECT id, cliente FROM Ventas ORDER BY fecha DESC")
    libros_lst = query("SELECT id, titulo FROM Libros ORDER BY titulo")
    return render_template("detalleventas.html", active="detalle",
                           detalle=detalle or [], ventas_lst=ventas_lst or [],
                           libros_lst=libros_lst or [])

@app.route("/detalle-ventas/add", methods=["POST"])
@login_required
def add_detalle():
    f = request.form
    libro_id  = f.get("libro_id")
    cantidad  = int(f.get("cantidad") or 1)
    precio    = f.get("precio_unitario") or 0
    query("INSERT INTO DetalleVenta (venta_id, libro_id, cantidad, precio_unitario) VALUES (?,?,?,?)",
          (f.get("venta_id"), libro_id, cantidad, precio), commit=True)
    # Descontar stock
    if libro_id:
        query("UPDATE Libros SET stock = stock - ? WHERE id=? AND stock >= ?",
              (cantidad, libro_id, cantidad), commit=True)
    flash("Detalle agregado.", "success")
    return redirect(url_for("detalle_ventas"))

@app.route("/detalle-ventas/edit/<int:id>", methods=["POST"])
@login_required
def edit_detalle(id):
    f = request.form
    # Restore old stock before applying new values
    old = query("SELECT libro_id, cantidad FROM DetalleVenta WHERE id=?", (id,), one=True)
    if old and old.get("libro_id"):
        query("UPDATE Libros SET stock = stock + ? WHERE id=?",
              (old["cantidad"], old["libro_id"]), commit=True)
    nuevo_libro_id = f.get("libro_id")
    nueva_cantidad = int(f.get("cantidad") or 1)
    query("UPDATE DetalleVenta SET venta_id=?, libro_id=?, cantidad=?, precio_unitario=? WHERE id=?",
          (f.get("venta_id"), nuevo_libro_id,
           nueva_cantidad, f.get("precio_unitario") or 0, id), commit=True)
    # Apply new stock deduction
    if nuevo_libro_id:
        query("UPDATE Libros SET stock = stock - ? WHERE id=?",
              (nueva_cantidad, nuevo_libro_id), commit=True)
    flash("Detalle actualizado.", "success")
    return redirect(url_for("detalle_ventas"))

@app.route("/detalle-ventas/delete/<int:id>")
@login_required
def delete_detalle(id):
    # Restore stock before deleting
    row = query("SELECT libro_id, cantidad FROM DetalleVenta WHERE id=?", (id,), one=True)
    if row and row.get("libro_id"):
        query("UPDATE Libros SET stock = stock + ? WHERE id=?",
              (row["cantidad"], row["libro_id"]), commit=True)
    query("DELETE FROM DetalleVenta WHERE id=?", (id,), commit=True)
    flash("Detalle eliminado.", "success")
    return redirect(url_for("detalle_ventas"))


@app.route("/usuarios")
@login_required
def usuarios():
    users = query("SELECT * FROM Usuarios ORDER BY FechaCreacion DESC")
    return render_template("suarios.html", active="usuarios", usuarios=users or [])

@app.route("/usuarios/add", methods=["POST"])
@login_required
def add_usuario():
    f      = request.form
    hashed = generate_password_hash(f.get("password", ""))
    activo = int(f.get("activo", 1))
    query("INSERT INTO Usuarios (Nombre, Email, PasswordHash, Activo, FechaCreacion) VALUES (?,?,?,?,GETDATE())",
          (f.get("nombre"), f.get("email"), hashed, activo), commit=True)
    flash("Usuario creado.", "success")
    return redirect(url_for("usuarios"))

@app.route("/usuarios/edit/<int:id>", methods=["POST"])
@login_required
def edit_usuario(id):
    f      = request.form
    activo = int(f.get("activo", 1))
    pw     = f.get("password", "").strip()
    if pw:
        query("UPDATE Usuarios SET Nombre=?, Email=?, PasswordHash=?, Activo=? WHERE IdUsuario=?",
              (f.get("nombre"), f.get("email"), generate_password_hash(pw), activo, id), commit=True)
    else:
        query("UPDATE Usuarios SET Nombre=?, Email=?, Activo=? WHERE IdUsuario=?",
              (f.get("nombre"), f.get("email"), activo, id), commit=True)
    flash("Usuario actualizado.", "success")
    return redirect(url_for("usuarios"))

@app.route("/usuarios/delete/<int:id>")
@login_required
def delete_usuario(id):
    if id == session.get("user_id"):
        flash("No puedes eliminar tu propia cuenta.", "danger")
        return redirect(url_for("usuarios"))
    query("DELETE FROM Usuarios WHERE IdUsuario=?", (id,), commit=True)
    flash("Usuario eliminado.", "success")
    return redirect(url_for("usuarios"))


def _csv_bytes(rows, fieldnames):
    buf = io.StringIO()
    w   = csv.DictWriter(buf, fieldnames=fieldnames, extrasaction="ignore")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue().encode("utf-8-sig")

@app.route("/respaldo")
@login_required
def respaldo():
    tabla_stats = [
        {"tabla": "Libros",       "total": (query("SELECT COUNT(*) AS n FROM Libros",       one=True) or {}).get("n", 0), "desc": "Catalogo de libros"},
        {"tabla": "Categorias",   "total": (query("SELECT COUNT(*) AS n FROM Categorias",   one=True) or {}).get("n", 0), "desc": "Categorias de libros"},
        {"tabla": "Ventas",       "total": (query("SELECT COUNT(*) AS n FROM Ventas",       one=True) or {}).get("n", 0), "desc": "Registro de ventas"},
        {"tabla": "DetalleVenta", "total": (query("SELECT COUNT(*) AS n FROM DetalleVenta", one=True) or {}).get("n", 0), "desc": "Detalle de ventas"},
        {"tabla": "Usuarios",     "total": (query("SELECT COUNT(*) AS n FROM Usuarios",     one=True) or {}).get("n", 0), "desc": "Usuarios del sistema"},
    ]
    return render_template("respaldo.html", active="respaldo", tabla_stats=tabla_stats)

@app.route("/respaldo/zip")
@login_required
def backup_zip():
    ts  = datetime.now().strftime("%Y%m%d_%H%M%S")
    buf = io.BytesIO()
    tables = {
        "libros.csv":        (query("SELECT * FROM Libros"), ["id","titulo","autor","isbn","precio","stock","categoria_id","editorial","anio_publicacion","descripcion","fecha_registro"]),
        "categorias.csv":    (query("SELECT * FROM Categorias"), ["id","nombre","descripcion"]),
        "ventas.csv":        (query("SELECT * FROM Ventas"), ["id","cliente","total","fecha"]),
        "detalle_venta.csv": (query("SELECT * FROM DetalleVenta"), ["id","venta_id","libro_id","cantidad","precio_unitario"]),
        "usuarios.csv":      (query("SELECT IdUsuario,Nombre,Email,Activo,FechaCreacion FROM Usuarios"), ["IdUsuario","Nombre","Email","Activo","FechaCreacion"]),
    }
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for fname, (rows, fields) in tables.items():
            zf.writestr(fname, _csv_bytes(rows or [], fields))
    buf.seek(0)
    return send_file(buf, mimetype="application/zip", as_attachment=True,
                     download_name=f"LibreriaDB_backup_{ts}.zip")

@app.route("/respaldo/json")
@login_required
def backup_json():
    ts   = datetime.now().strftime("%Y%m%d_%H%M%S")
    data = {
        "libros": query("SELECT * FROM Libros") or [],
        "categorias": query("SELECT * FROM Categorias") or [],
        "ventas": query("SELECT * FROM Ventas") or [],
        "detalle_venta": query("SELECT * FROM DetalleVenta") or [],
        "usuarios": query("SELECT IdUsuario,Nombre,Email,Activo,FechaCreacion FROM Usuarios") or [],
    }
    def serial(obj):
        if isinstance(obj, datetime): return obj.isoformat()
        raise TypeError(f"Type {type(obj)} not serializable")
    buf = io.BytesIO(json.dumps(data, default=serial, ensure_ascii=False, indent=2).encode("utf-8"))
    return send_file(buf, mimetype="application/json", as_attachment=True,
                     download_name=f"LibreriaDB_backup_{ts}.json")

@app.route("/respaldo/db")
@login_required
def backup_db():
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")

    if DB_TRUSTED.lower() == "yes":
        conn_str = (
            f"DRIVER={{{DB_DRIVER}}};"
            f"SERVER={DB_SERVER};"
            f"DATABASE={DB_DATABASE};"
            "Trusted_Connection=yes;"
        )
    else:
        conn_str = (
            f"DRIVER={{{DB_DRIVER}}};"
            f"SERVER={DB_SERVER};"
            f"DATABASE={DB_DATABASE};"
            f"UID={DB_USER};PWD={DB_PASSWORD};"
        )

    try:
        backup_conn = pyodbc.connect(conn_str, autocommit=True)
        cursor = backup_conn.cursor()

        # Obtener ruta de backups de SQL Server automáticamente
        cursor.execute("SELECT SERVERPROPERTY('InstanceDefaultBackupPath') AS p")
        row = cursor.fetchone()
        backup_dir = row[0] if row and row[0] else "C:\\Program Files\\Microsoft SQL Server\\MSSQL16.MSSQLSERVER\\MSSQL\\Backup"
        backup_path = f"{backup_dir}\\LibreriaDB_{ts}.bak"

        cursor.execute(
            f"BACKUP DATABASE [{DB_DATABASE}] TO DISK = ? WITH FORMAT, INIT, NAME = ?",
            (backup_path, f"LibreriaDB backup {ts}")
        )
        while cursor.nextset():
            pass
        cursor.close()
        backup_conn.close()

        flash(f"Respaldo creado en: {backup_path}", "success")

    except Exception as e:
        flash(f"Error al crear respaldo de BD: {e}", "danger")

    return redirect(url_for("respaldo"))
    return redirect(url_for("respaldo"))   # ← siempre se ejecuta
@app.route("/respaldo/export/libros")
@login_required
def export_libros():
    rows   = query("SELECT l.*, c.nombre AS categoria FROM Libros l LEFT JOIN Categorias c ON c.id=l.categoria_id") or []
    fields = ["id","titulo","autor","isbn","precio","stock","categoria","editorial","anio_publicacion","descripcion","fecha_registro"]
    return send_file(io.BytesIO(_csv_bytes(rows, fields)), mimetype="text/csv",
                     as_attachment=True, download_name="libros.csv")

@app.route("/respaldo/export/ventas")
@login_required
def export_ventas():
    rows   = query("SELECT * FROM Ventas ORDER BY fecha DESC") or []
    fields = ["id","cliente","total","fecha"]
    return send_file(io.BytesIO(_csv_bytes(rows, fields)), mimetype="text/csv",
                     as_attachment=True, download_name="ventas.csv")


@app.template_filter("tojson")
def tojson_filter(value):
    return markupsafe.Markup(json.dumps(value, ensure_ascii=False))


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)