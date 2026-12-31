// chat.js - send a message without reloading, and look for new messages every 5 seconds
(function () {
    var chat = document.querySelector('[data-chat]');
    if (!chat) { return; }

    var log = chat.querySelector('.chat-log');
    var form = chat.querySelector('.chat-form');
    var box = form.querySelector('textarea');
    var button = form.querySelector('button');
    var problem = chat.querySelector('.chat-problem');
    var url = location.pathname + '?part=1';           // the same view, but only the messages

    function toBottom() { log.scrollTop = log.scrollHeight; }

    // put the messages that are not on the page yet at the end of the list
    function show(html) {
        var holder = document.createElement('div');
        holder.innerHTML = html;                       // made by Django, so user text is already escaped
        var fresh = holder.querySelector('[data-messages]');
        if (!fresh) { return; }
        var list = log.querySelector('[data-messages]');
        var nearBottom = log.scrollHeight - log.scrollTop - log.clientHeight < 80;

        fresh.querySelectorAll('.chat-msg').forEach(function (msg) {
            if (!list.querySelector('[data-id="' + msg.dataset.id + '"]')) {
                var empty = list.querySelector('.chat-empty');
                if (empty) { empty.remove(); }
                list.appendChild(msg);
            }
        });
        if (nearBottom) { toBottom(); }                // do not jump when the person is reading old messages

        var open = fresh.dataset.open === 'yes';       // the work may be marked done while the page is open
        form.hidden = !open;
        chat.querySelector('.chat-closed').hidden = open;
        return fresh.dataset.problem;
    }

    function ask(options) {
        return fetch(url, options).then(function (reply) {
            if (reply.redirected) { location.reload(); }   // logged out: go to the login page
            return reply.text();
        });
    }

    form.addEventListener('submit', function (e) {
        e.preventDefault();
        if (!box.value.trim() || button.disabled) { return; }
        button.disabled = true;                        // no double sending
        ask({ method: 'POST', body: new FormData(form) }).then(function (html) {
            var text = show(html);
            if (text === undefined) { text = 'The message was not sent. Reload the page and try again.'; }
            problem.textContent = text;
            problem.hidden = !text;
            if (!text) { box.value = ''; toBottom(); }
        }).catch(function () {
            problem.textContent = 'No connection. The message was not sent.';
            problem.hidden = false;
        }).finally(function () { button.disabled = false; box.focus(); });
    });

    // Enter sends, Shift + Enter makes a new line (isComposing: still typing a Bangla letter)
    box.addEventListener('keydown', function (e) {
        if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); form.requestSubmit(); }
    });

    setInterval(function () {
        if (!document.hidden) { ask({ cache: 'no-store' }).then(show).catch(function () {}); }
    }, 5000);

    toBottom();
})();
