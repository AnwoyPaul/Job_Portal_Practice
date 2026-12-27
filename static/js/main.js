// main.js - small UI helpers shared by every page (no backend calls)
(function () {
    // mobile menu button
    var header = document.querySelector('.site-header');
    var toggle = document.querySelector('.nav-toggle');
    if (header && toggle) {
        toggle.addEventListener('click', function () {
            var open = header.classList.toggle('is-open');
            toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
        });
    }

    // close every dropdown (profile menu, header categories, details-page category box)
    // when the user clicks elsewhere or presses Escape
    var menus = document.querySelectorAll('.profile-dropdown, .cat-menu, .cat-drop');
    document.addEventListener('click', function (e) {
        menus.forEach(function (menu) {
            if (!menu.contains(e.target)) { menu.removeAttribute('open'); }
        });
    });
    document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape') {
            menus.forEach(function (menu) { menu.removeAttribute('open'); });
        }
    });

    // a <select data-autosubmit> sends its form as soon as the choice changes
    document.querySelectorAll('[data-autosubmit]').forEach(function (select) {
        select.addEventListener('change', function () { select.form.submit(); });
    });

    // dismiss buttons on flash messages
    document.querySelectorAll('.message-close').forEach(function (btn) {
        btn.addEventListener('click', function () {
            btn.closest('.message').remove();
        });
    });
})();
