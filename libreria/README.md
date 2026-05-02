# 📚 LibreriaDB — Sistema de Gestión

Archivo único `app.py` — Flask + SQL Server + CRUD completo.

---

## ⚙️ Instalación rápida

```bash
pip install flask flask-login flask-sqlalchemy pyodbc werkzeug
```

---

## 🔧 Configuración de base de datos

Edita las variables al inicio de `app.py` **o** usa variables de entorno:

```bash
# Variables de entorno (recomendado)
set DB_SERVER=TU_SERVIDOR        # ej: localhost\SQLEXPRESS
set DB_DATABASE=LibreriaDB
set DB_USER=sa
set DB_PASSWORD=TuPassword123
set DB_DRIVER=ODBC Driver 17 for SQL Server
```

**Si usas autenticación de Windows**, cambia en `get_conn()`:
```python
# Reemplaza UID/PWD por:
"Trusted_Connection=yes;"
```

---

## ▶️ Ejecutar

```bash
python app.py
```

Abre: **http://localhost:5000**

**Credenciales iniciales** (se crean automáticamente si la tabla Usuarios está vacía):
- Email: `admin@libreria.com`
- Contraseña: `admin123`

---

## ✅ Funcionalidades

| Módulo | CRUD | Extra |
|--------|------|-------|
| Login | — | Sesión, Recordarme |
| Libros | ✅ | Export CSV, filtro |
| Categorías | ✅ | Contador de libros |
| Ventas | ✅ | Ver detalle, Export CSV |
| Detalle Ventas | ✅ | Subtotales |
| Usuarios | ✅ | Hash de contraseñas |
| Respaldo | — | ZIP, JSON, CSV por tabla |

---

## 🗄️ Respaldo

- `/backup/zip` → Todas las tablas en CSV dentro de un ZIP
- `/backup/json` → JSON completo con timestamp
- Exportar tabla individual desde Libros y Ventas

---

## 🛡️ Seguridad

- Contraseñas almacenadas con **Werkzeug PBKDF2** (hash seguro)
- `login_required` en todas las rutas protegidas
- No se puede eliminar la cuenta propia desde Usuarios
- Confirmación modal antes de cualquier eliminación
