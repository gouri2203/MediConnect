// MediConnect Core JavaScript Utilities
document.addEventListener('DOMContentLoaded', () => {
  // Auto-dismiss alert notifications after 5 seconds if not closed manually
  const alerts = document.querySelectorAll('.alert');
  alerts.forEach(alert => {
    setTimeout(() => {
      alert.style.transition = 'opacity 0.5s ease';
      alert.style.opacity = '0';
      setTimeout(() => alert.remove(), 500);
    }, 6000);
  });

  // Print button helper
  const printBtns = document.querySelectorAll('[data-action="print"]');
  printBtns.forEach(btn => {
    btn.addEventListener('click', () => {
      window.print();
    });
  });

  // Language Dropdown Interaction
  const langToggle = document.getElementById('langDropdownToggle');
  const langMenu = document.getElementById('langDropdownMenu');

  if (langToggle && langMenu) {
    langToggle.addEventListener('click', (e) => {
      e.stopPropagation();
      const isOpen = langMenu.classList.contains('show');
      langMenu.classList.toggle('show');
      langToggle.setAttribute('aria-expanded', !isOpen);
    });

    // Close when clicking anywhere outside
    document.addEventListener('click', (e) => {
      if (!langToggle.contains(e.target) && !langMenu.contains(e.target)) {
        langMenu.classList.remove('show');
        langToggle.setAttribute('aria-expanded', 'false');
      }
    });

    // Close on Escape key
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && langMenu.classList.contains('show')) {
        langMenu.classList.remove('show');
        langToggle.setAttribute('aria-expanded', 'false');
        langToggle.focus();
      }
    });
  }
});
