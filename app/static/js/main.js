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

  // 3. Menús Desplegables (Gestión Académica, Financiero y Consultas)
  const registeredDropdowns = [];
  const closeAllDropdowns = () => registeredDropdowns.forEach(close => close());

  [
    ['academic-dropdown-btn', 'academic-dropdown-menu'],
    ['reports-dropdown-btn', 'reports-dropdown-menu'],
    ['financial-dropdown-btn', 'financial-dropdown-menu'],
  ].forEach(([btnId, menuId]) => {
    const dropdownBtn = document.getElementById(btnId);
    const dropdownMenu = document.getElementById(menuId);

    if (dropdownBtn && dropdownMenu) {
      dropdownBtn.setAttribute('aria-expanded', 'false');

      const closeDropdown = () => {
        dropdownMenu.classList.add('hidden');
        dropdownBtn.setAttribute('aria-expanded', 'false');
      };

      dropdownBtn.addEventListener('click', (e) => {
        e.stopPropagation();
        const willOpen = dropdownMenu.classList.contains('hidden');
        closeAllDropdowns();
        if (willOpen) {
          dropdownMenu.classList.remove('hidden');
          dropdownBtn.setAttribute('aria-expanded', 'true');
        }
      });

      document.addEventListener('click', (e) => {
        if (!dropdownMenu.contains(e.target) && !dropdownBtn.contains(e.target)) {
          closeDropdown();
        }
      });

      document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') {
          closeDropdown();
        }
      });

      registeredDropdowns.push(closeDropdown);
    }
  });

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

  // 5. Control Accesible de Pestañas (WAI-ARIA Tabs)
  document.querySelectorAll('[role="tablist"]').forEach(tabList => {
    const tabs = Array.from(tabList.querySelectorAll('[role="tab"]'));

    function activateTab(tabToActivate) {
      tabs.forEach(tab => {
        const isTarget = tab === tabToActivate;
        tab.setAttribute('aria-selected', isTarget ? 'true' : 'false');
        tab.setAttribute('tabindex', isTarget ? '0' : '-1');

        if (isTarget) {
          tab.classList.add('border-blue-800', 'text-blue-900', 'font-semibold');
          tab.classList.remove('border-transparent', 'text-gray-500');
        } else {
          tab.classList.remove('border-blue-800', 'text-blue-900', 'font-semibold');
          tab.classList.add('border-transparent', 'text-gray-500');
        }

        const panelId = tab.getAttribute('aria-controls');
        const panel = document.getElementById(panelId);
        if (panel) {
          if (isTarget) {
            panel.classList.remove('hidden');
          } else {
            panel.classList.add('hidden');
          }
        }
      });
      tabToActivate.focus();
    }

    tabs.forEach((tab, index) => {
      // Manejador de clic
      tab.addEventListener('click', () => activateTab(tab));

      // Navegación accesible por teclado
      tab.addEventListener('keydown', (e) => {
        let targetTab = null;
        if (e.key === 'ArrowRight' || e.key === 'ArrowDown') {
          e.preventDefault();
          targetTab = tabs[(index + 1) % tabs.length];
        } else if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') {
          e.preventDefault();
          targetTab = tabs[(index - 1 + tabs.length) % tabs.length];
        } else if (e.key === 'Home') {
          e.preventDefault();
          targetTab = tabs[0];
        } else if (e.key === 'End') {
          e.preventDefault();
          targetTab = tabs[tabs.length - 1];
        }

        if (targetTab) {
          activateTab(targetTab);
        }
      });
    });
  });
});
