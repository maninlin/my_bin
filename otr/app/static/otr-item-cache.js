(function () {
    const STORE_KEY = 'otr-session-cache:v1';
    const TRANSIENT = ['is-optimistic', 'is-busy', 'is-updated', 'is-pressed', 'is-flipping', 'item-card-open'];

    function emptyStore() {
        return {
            user: currentUser(),
            root: window.APP_ROOT || '',
            items: {},
            parts: {},
            lists: {},
        };
    }

    function currentUser() {
        return (document.body && document.body.dataset.loggedInUser) || '';
    }

    function readStore() {
        try {
            const raw = sessionStorage.getItem(STORE_KEY);
            const data = raw ? JSON.parse(raw) : null;
            if (!data || data.user !== currentUser() || data.root !== (window.APP_ROOT || '')) {
                return emptyStore();
            }
            data.items = data.items || {};
            data.parts = data.parts || {};
            data.lists = data.lists || {};
            return data;
        } catch (err) {
            return emptyStore();
        }
    }

    function writeStore(store) {
        try {
            sessionStorage.setItem(STORE_KEY, JSON.stringify(store));
            return true;
        } catch (err) {
            return false;
        }
    }

    function listUrlKey() {
        return window.location.pathname + window.location.search;
    }

    function itemViewKey() {
        const view = new URLSearchParams(window.location.search).get('view') || 'normal';
        const onway = window.ONWAY_PAGE ? 'onway' : 'home';
        return onway + ':' + view;
    }

    function cleanCardHtml(el) {
        if (!el) return '';
        const clone = el.cloneNode(true);
        TRANSIENT.forEach(function (name) { clone.classList.remove(name); });
        clone.querySelectorAll('.otr-panel-loading, .is-pending, .is-pressed').forEach(function (node) {
            node.classList.remove('is-pending', 'is-pressed');
        });
        clone.querySelectorAll('[data-lazy-part]').forEach(function (part) {
            part.classList.add('d-none');
            part.innerHTML = '';
            part.dataset.loaded = '0';
        });
        const gallery = clone.querySelector('.item-gallery-panel');
        if (gallery) gallery.classList.add('d-none');
        return clone.outerHTML;
    }

    function rememberCard(el) {
        const sid = el && el.dataset ? el.dataset.systemId : '';
        if (!sid) return;
        const store = readStore();
        store.items[sid] = store.items[sid] || {};
        store.items[sid][itemViewKey()] = cleanCardHtml(el);
        writeStore(store);
    }

    function rememberVisibleCards() {
        const root = document.querySelector('.item-list, .observe-list');
        if (!root) return;
        Array.from(root.querySelectorAll(':scope > .item-card, :scope > .observe-row-wrap')).forEach(rememberCard);
        rememberCurrentList();
    }

    function rememberCurrentList(extra) {
        const root = document.querySelector('.item-list, .observe-list');
        if (!root) return;
        const store = readStore();
        const ids = Array.from(root.querySelectorAll(':scope > .item-card, :scope > .observe-row-wrap'))
            .map(function (el) { return el.dataset.systemId; })
            .filter(Boolean);
        store.lists[listUrlKey()] = Object.assign({
            ids: ids,
            offset: parseInt(root.dataset.chunkOffset || String(ids.length), 10) || ids.length,
            deferred: parseInt(root.dataset.chunkDeferred || '0', 10) || 0,
            searchCursor: parseInt(root.dataset.searchCursor || '0', 10) || 0,
            searchFound: parseInt(root.dataset.searchFound || String(ids.length), 10) || ids.length,
            searchDone: false,
            searchTotal: 0,
            searchHasNext: false,
        }, extra || {});
        writeStore(store);
    }

    function restoreList() {
        const root = document.querySelector('.item-list, .observe-list');
        if (!root) return null;
        const store = readStore();
        const cached = store.lists[listUrlKey()];
        if (!cached || !cached.ids || !cached.ids.length) {
            rememberVisibleCards();
            return null;
        }
        const viewKey = itemViewKey();
        cached.ids.forEach(function (sid) {
            if (root.querySelector('[data-system-id="' + sid + '"]')) return;
            const html = store.items[sid] && store.items[sid][viewKey];
            if (!html) return;
            const wrap = document.createElement('div');
            wrap.innerHTML = html;
            const el = wrap.firstElementChild;
            if (el) root.appendChild(el);
        });
        const restored = root.querySelectorAll(':scope > .item-card, :scope > .observe-row-wrap').length;
        if (cached.offset) root.dataset.chunkOffset = String(Math.max(cached.offset, restored));
        if (typeof cached.deferred === 'number') {
            root.dataset.chunkDeferred = String(Math.max(0, cached.deferred));
        }
        if (cached.searchCursor) root.dataset.searchCursor = String(cached.searchCursor);
        if (cached.searchFound) root.dataset.searchFound = String(cached.searchFound);
        rememberVisibleCards();
        window.otrSyncLoadedCards?.();
        const restoredCount = root.querySelectorAll(':scope > .item-card, :scope > .observe-row-wrap').length;
        if (cached.searchDone && restoredCount < cached.ids.length) {
            cached.searchDone = false;
        }
        return cached;
    }

    window.otrCacheRememberCard = rememberCard;
    window.otrCacheRememberVisibleCards = rememberVisibleCards;
    window.otrCacheRememberList = rememberCurrentList;
    window.otrCacheRestoreList = restoreList;
    window.otrCacheSavePreload = function (items) {
        if (!items || !items.length) return;
        const store = readStore();
        const viewKey = itemViewKey();
        items.forEach(function (item) {
            const sid = item && item.system_id;
            if (!sid) return;
            if (item.html) {
                store.items[sid] = store.items[sid] || {};
                store.items[sid][viewKey] = item.html;
            }
            store.parts[sid] = store.parts[sid] || {};
            ['edit', 'full', 'full_edit', 'observe'].forEach(function (part) {
                if (item[part] == null) return;
                const cachePart = part === 'full_edit' ? 'full-edit' : part;
                store.parts[sid][cachePart] = item[part];
            });
        });
        writeStore(store);
    };
    window.otrCacheSavePart = function (systemId, part, html) {
        if (!systemId || !part) return;
        const store = readStore();
        store.parts[systemId] = store.parts[systemId] || {};
        store.parts[systemId][part] = html || '';
        writeStore(store);
    };
    window.otrCacheGetPart = function (systemId, part) {
        const store = readStore();
        return store.parts[systemId] && Object.prototype.hasOwnProperty.call(store.parts[systemId], part)
            ? store.parts[systemId][part]
            : null;
    };
    window.otrCacheDropItem = function (systemId) {
        if (!systemId) return;
        const store = readStore();
        delete store.items[systemId];
        delete store.parts[systemId];
        Object.keys(store.lists).forEach(function (key) {
            const list = store.lists[key];
            if (!list || !list.ids) return;
            list.ids = list.ids.filter(function (id) { return id !== systemId; });
        });
        writeStore(store);
    };
    window.otrCacheDropParts = function (systemId) {
        if (!systemId) return;
        const store = readStore();
        delete store.parts[systemId];
        writeStore(store);
    };
    window.otrCacheDropLists = function () {
        const store = readStore();
        store.lists = {};
        writeStore(store);
    };
    window.otrCacheClear = function () {
        try { sessionStorage.removeItem(STORE_KEY); } catch (err) {}
    };
    window.otrCacheGetList = function () {
        return readStore().lists[listUrlKey()] || null;
    };

    window.addEventListener('pagehide', rememberVisibleCards);
    document.addEventListener('submit', function (e) {
        const form = e.target;
        if (!(form instanceof HTMLFormElement) || e.defaultPrevented) return;
        if ((form.method || 'get').toLowerCase() === 'post') {
            window.otrCacheClear();
        }
    });
})();
