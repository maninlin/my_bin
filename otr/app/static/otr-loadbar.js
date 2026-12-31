(function () {
    var bar = document.getElementById('otr-loadbar');
    var fill = document.getElementById('otr-loadbar-fill');
    var text = document.getElementById('otr-loadbar-text');
    if (!bar || !fill || !text) return;

    var shown = 0;
    var target = 8;
    var done = false;
    var navigating = false;
    var raf = 0;
    var hideTimer = 0;
    var navTimer = 0;

    function paint() {
        var value = Math.max(0, Math.min(100, Math.round(shown)));
        fill.style.width = value + '%';
        text.textContent = value + '%';
        bar.setAttribute('aria-valuenow', String(value));
    }

    function tick() {
        shown += (target - shown) * 0.22;
        if (Math.abs(target - shown) < 0.35) shown = target;
        paint();
        if (shown < 100 || target < 100) {
            raf = requestAnimationFrame(tick);
        } else {
            raf = 0;
        }
    }

    function setTarget(next) {
        target = Math.max(target, Math.min(100, next));
        if (!raf) raf = requestAnimationFrame(tick);
    }

    function clearHide() {
        if (hideTimer) {
            clearTimeout(hideTimer);
            hideTimer = 0;
        }
    }

    function finish() {
        if (navigating || done) return;
        done = true;
        target = 100;
        setTarget(100);
        clearHide();
        hideTimer = setTimeout(function () {
            hideTimer = 0;
            if (!done || navigating) return;
            shown = 100;
            target = 100;
            paint();
            bar.classList.add('is-done');
            hideTimer = setTimeout(function () {
                hideTimer = 0;
                if (done && !navigating) bar.hidden = true;
            }, 220);
        }, 280);
    }

    function show() {
        done = false;
        navigating = true;
        clearHide();
        bar.classList.remove('is-done');
        bar.hidden = false;
        shown = 6;
        target = 12;
        paint();
        if (!raf) raf = requestAnimationFrame(tick);
        setTarget(28);
        if (navTimer) clearTimeout(navTimer);
        navTimer = setTimeout(function () {
            navTimer = 0;
            if (!navigating) return;
            navigating = false;
            if (document.readyState === 'complete') finish();
        }, 1800);
    }

    window.otrLoadbarBegin = function () {
        show();
        navigating = false;
        if (navTimer) {
            clearTimeout(navTimer);
            navTimer = 0;
        }
        setTarget(42);
    };

    window.otrLoadbarProgress = function (next) {
        if (done) return;
        setTarget(next);
    };

    window.otrLoadbarFinish = function () {
        navigating = false;
        if (navTimer) {
            clearTimeout(navTimer);
            navTimer = 0;
        }
        done = false;
        finish();
    };

    function watchComplete() {
        if (navigating) {
            setTarget(Math.min(90, target + 4));
            return;
        }
        if (document.readyState !== 'complete') {
            setTarget(Math.min(90, target + 6));
            return;
        }
        finish();
    }

    bar.hidden = false;
    paint();
    setTarget(8);
    setInterval(watchComplete, 120);

    document.addEventListener('readystatechange', function () {
        if (document.readyState === 'interactive') setTarget(72);
        if (document.readyState === 'complete') watchComplete();
    });
    window.addEventListener('load', watchComplete);
    window.addEventListener('pageshow', function () {
        navigating = false;
        if (navTimer) {
            clearTimeout(navTimer);
            navTimer = 0;
        }
        if (document.readyState === 'complete') {
            done = false;
            finish();
        }
    });
    window.addEventListener('pagehide', function () {
        navigating = true;
        if (navTimer) {
            clearTimeout(navTimer);
            navTimer = 0;
        }
    });

    if (document.readyState === 'complete') finish();

    document.addEventListener('click', function (event) {
        if (event.defaultPrevented || event.button !== 0) return;
        if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        var link = event.target.closest && event.target.closest('a[href]');
        if (!link || link.target === '_blank' || link.hasAttribute('download')) return;
        if (link.classList.contains('list-view-option')) return;
        var href = link.getAttribute('href') || '';
        if (!href || href.charAt(0) === '#' || href.indexOf('javascript:') === 0) return;
        var url;
        try { url = new URL(link.href, location.href); } catch (err) { return; }
        if (url.origin !== location.origin) return;
        if (url.pathname === location.pathname && url.search === location.search) return;
        show();
    });

    document.addEventListener('submit', function (event) {
        if (event.defaultPrevented) return;
        show();
    });
})();
