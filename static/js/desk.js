// desk.js - the worker's dashboard: shows the part named after # in the address (/dashboard/#due)
(function () {
    var nav = document.querySelector('[data-desk]');
    var parts = document.querySelectorAll('.desk-part');
    if (!nav || !parts.length) { return; }

    function open(jump) {
        var key = location.hash.slice(1);
        var part = Array.prototype.find.call(parts, function (p) { return p.id === key; }) || parts[0];
        parts.forEach(function (p) { p.classList.toggle('is-on', p === part); });
        nav.querySelectorAll('a').forEach(function (a) {
            if (a.hash === '#' + part.id) {
                a.setAttribute('aria-current', 'page');
                nav.scrollLeft = a.offsetLeft - nav.offsetLeft - 40;       // phones: keep it in view
            } else { a.removeAttribute('aria-current'); }
        });
        if (jump) { window.scrollTo(0, 0); }
    }

    // a button (Confirm, Cash received...) loads the page again: come back to the same list
    try {
        var back = (sessionStorage.getItem('desk') || '').split('|');      // "#due|time of the click"
        sessionStorage.removeItem('desk');
        if (back[0] && !location.hash && Date.now() - back[1] < 15000) { history.replaceState(null, '', back[0]); }
    } catch (e) {}
    document.querySelectorAll('.desk-part form').forEach(function (form) {
        form.addEventListener('submit', function (e) {
            if (!e.defaultPrevented) { try { sessionStorage.setItem('desk', location.hash + '|' + Date.now()); } catch (err) {} }
        });
    });

    document.body.classList.add('desk-live');
    window.addEventListener('hashchange', function () { open(true); });
    open(false);
    window.addEventListener('load', function () { if (location.hash) { window.scrollTo(0, 0); } });   // the browser jumps down to #due

    // the search box of a long list
    document.querySelectorAll('.desk-find').forEach(function (box) {
        box.addEventListener('input', function () {
            var word = box.value.trim().toLowerCase();
            box.closest('.desk-part').querySelectorAll('.wd-row').forEach(function (row) {
                row.hidden = row.querySelector('.wd-info').textContent.toLowerCase().indexOf(word) < 0;
            });
        });
    });

    // money is serious: ask before saving cash
    document.querySelectorAll('[data-ask]').forEach(function (b) {
        b.addEventListener('click', function (e) { if (!window.confirm(b.dataset.ask)) { e.preventDefault(); } });
    });
})();
