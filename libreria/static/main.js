// ─────────────────────────────────────────
//  Modales
// ─────────────────────────────────────────
function openModal(id) {
  var el = document.getElementById(id);
  if (el) {
    el.style.display = 'flex';
    document.body.style.overflow = 'hidden';
  }
}

function closeModal(id) {
  var el = document.getElementById(id);
  if (el) {
    el.style.display = 'none';
    document.body.style.overflow = '';
  }
}

// Cerrar modal al hacer clic fuera del cuadro
document.addEventListener('click', function(e) {
  if (e.target.classList.contains('modal-overlay')) {
    e.target.style.display = 'none';
    document.body.style.overflow = '';
  }
});

// Cerrar con ESC
document.addEventListener('keydown', function(e) {
  if (e.key === 'Escape') {
    document.querySelectorAll('.modal-overlay').forEach(function(m) {
      m.style.display = 'none';
    });
    document.body.style.overflow = '';
    closeConfirm();
  }
});

// ─────────────────────────────────────────
//  Modal de confirmación de eliminación
// ─────────────────────────────────────────
function confirmDelete(url, nombre) {
  var modal = document.getElementById('confirmModal');
  var msg   = document.getElementById('confirmMsg');
  var btn   = document.getElementById('confirmBtn');
  if (modal && msg && btn) {
    msg.textContent = '¿Eliminar "' + nombre + '"? Esta acción no se puede deshacer.';
    btn.href = url;
    modal.style.display = 'flex';
    document.body.style.overflow = 'hidden';
  }
}

function closeConfirm() {
  var modal = document.getElementById('confirmModal');
  if (modal) {
    modal.style.display = 'none';
    document.body.style.overflow = '';
  }
}

// ─────────────────────────────────────────
//  Buscador de tablas
// ─────────────────────────────────────────
function filterTable(inputId, tableId) {
  var input = document.getElementById(inputId);
  var table = document.getElementById(tableId);
  if (!input || !table) return;

  var filter = input.value.toLowerCase();
  var rows   = table.getElementsByTagName('tr');

  for (var i = 1; i < rows.length; i++) {  // i=1 para saltar el thead
    var cells = rows[i].getElementsByTagName('td');
    var found = false;
    for (var j = 0; j < cells.length; j++) {
      if (cells[j].textContent.toLowerCase().indexOf(filter) > -1) {
        found = true;
        break;
      }
    }
    rows[i].style.display = found ? '' : 'none';
  }
}

// ─────────────────────────────────────────
//  Auto-ocultar alertas flash después de 4s
// ─────────────────────────────────────────
document.addEventListener('DOMContentLoaded', function() {
  var alerts = document.querySelectorAll('.alert');
  alerts.forEach(function(alert) {
    setTimeout(function() {
      alert.style.transition = 'opacity 0.5s';
      alert.style.opacity = '0';
      setTimeout(function() {
        alert.style.display = 'none';
      }, 500);
    }, 4000);
  });
});