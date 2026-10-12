/**
 * EducaGuate — JavaScript ligero para interacciones UI
 * Controla: menú móvil, cierre de alertas flash y modales de confirmación
 */

document.addEventListener('DOMContentLoaded', () => {
  // 1. Control del Menú Móvil
  const mobileMenuBtn = document.getElementById('mobile-menu-btn');
  const mobileMenu = document.getElementById('mobile-menu');

  if (mobileMenuBtn && mobileMenu) {
    mobileMenuBtn.addEventListener('click', () => {
      const isExpanded = mobileMenuBtn.getAttribute('aria-expanded') === 'true';
      mobileMenuBtn.setAttribute('aria-expanded', !isExpanded);
      mobileMenu.classList.toggle('hidden');
    });
  }

  // 2. Control de Alertas Descartables (Flash messages)
  document.querySelectorAll('[data-dismiss="alert"]').forEach(button => {
    button.addEventListener('click', (e) => {
      const alertBox = e.target.closest('.alert');
      if (alertBox) {
        alertBox.style.opacity = '0';
        alertBox.style.transition = 'opacity 0.2s ease-out';
        setTimeout(() => alertBox.remove(), 200);
      }
    });
  });

  // 3. Menú Desplegable de Reportes (Dropdown)
  const dropdownBtn = document.getElementById('reports-dropdown-btn');
  const dropdownMenu = document.getElementById('reports-dropdown-menu');

  if (dropdownBtn && dropdownMenu) {
    dropdownBtn.addEventListener('click', (e) => {
      e.stopPropagation();
      dropdownMenu.classList.toggle('hidden');
    });

    document.addEventListener('click', (e) => {
      if (!dropdownMenu.contains(e.target) && !dropdownBtn.contains(e.target)) {
        dropdownMenu.classList.add('hidden');
      }
    });
  }

  // 4. Modal de Confirmación Genérico
  const modal = document.getElementById('confirmation-modal');
  const modalTitle = document.getElementById('modal-title');
  const modalMessage = document.getElementById('modal-message');
  const modalConfirmBtn = document.getElementById('modal-confirm-btn');
  const modalCancelBtn = document.getElementById('modal-cancel-btn');
  let activeForm = null;

  window.openConfirmationModal = function(options) {
    if (!modal) return;
    modalTitle.textContent = options.title || '¿Confirmar acción?';
    modalMessage.textContent = options.message || 'Esta operación modificará los registros en el sistema.';
    modalConfirmBtn.textContent = options.confirmText || 'Confirmar';
    
    // Configurar estilo del botón de confirmación
    modalConfirmBtn.className = options.isDanger ? 'btn btn-danger' : 'btn btn-primary';
    activeForm = options.form || null;

    modal.classList.remove('hidden');
  };

  window.closeConfirmationModal = function() {
    if (!modal) return;
    modal.classList.add('hidden');
    activeForm = null;
  };

  if (modalCancelBtn) {
    modalCancelBtn.addEventListener('click', window.closeConfirmationModal);
  }

  if (modalConfirmBtn) {
    modalConfirmBtn.addEventListener('click', () => {
      if (activeForm) {
        activeForm.submit();
      }
      window.closeConfirmationModal();
    });
  }
});
