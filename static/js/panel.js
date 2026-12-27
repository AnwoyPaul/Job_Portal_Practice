/* ODDJobBD panel: small helpers. AdminLTE's own js is in adminlte.js. */
document.addEventListener('DOMContentLoaded', function () {

    // 1. custom scrollbar for the left menu (not on phones)
    var wrapper = document.querySelector('.sidebar-wrapper');
    if (wrapper && window.innerWidth > 992 &&
        window.OverlayScrollbarsGlobal && window.OverlayScrollbarsGlobal.OverlayScrollbars) {
        window.OverlayScrollbarsGlobal.OverlayScrollbars(wrapper, {
            scrollbars: { theme: 'os-theme-light', autoHide: 'leave', clickScroll: true }
        });
    }

    // 2. any button with data-confirm="text" asks first; Cancel stops the form
    document.querySelectorAll('[data-confirm]').forEach(function (button) {
        button.addEventListener('click', function (event) {
            if (!window.confirm(button.getAttribute('data-confirm'))) {
                event.preventDefault();
            }
        });
    });

    // 3. green/yellow/red messages disappear after 6 seconds
    document.querySelectorAll('.app-content .alert').forEach(function (box) {
        setTimeout(function () {
            if (window.bootstrap) { window.bootstrap.Alert.getOrCreateInstance(box).close(); }
        }, 6000);
    });
});
