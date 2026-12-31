(function () {
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)');
    const FLIP_MS = 460;
    const CATEGORY_ORDER = { jin: 0, me: 1, repair: 2, suspended: 3, complete: 4, onway: 5 };

    function prefersReduced() {
        return reduced.matches;
    }

    function listRoot() {
        return document.querySelector('.item-list, .observe-list');
    }

    function listItems() {
        const root = listRoot();
        if (!root) return [];
        return Array.from(root.querySelectorAll(':scope > .item-card, :scope > .observe-row-wrap'))
            .filter(function (el) { return !el.classList.contains('d-none') && !el.classList.contains('is-filtered-out'); });
    }

    function allListItems() {
        const root = listRoot();
        if (!root) return [];
        return Array.from(root.querySelectorAll(':scope > .item-card, :scope > .observe-row-wrap'));
    }

    function itemCategory(el) {
        if (el.dataset.listCategory) return el.dataset.listCategory;
        const match = Array.from(el.classList).find(function (name) {
            return /^item-card-cat-(jin|me|repair|suspended|complete|onway)$/.test(name);
        });
        return match ? match.replace('item-card-cat-', '') : '';
    }

    function itemKey(el) {
        return el.id || ('sid-' + (el.dataset.systemId || ''));
    }

    function docTop(el) {
        return el.getBoundingClientRect().top + window.scrollY;
    }

    window.otrReveal = function (el) {
        if (!el) return;
        el.classList.remove('d-none', 'otr-panel-loading');
        el.classList.remove('otr-reveal');
        void el.offsetWidth;
        el.classList.add('otr-reveal');
    };

    window.otrSetBusy = function (el, busy) {
        if (!el) return;
        el.classList.toggle('is-busy', !!busy);
    };

    window.otrMarkUpdated = function (el) {
        if (!el) return;
        el.classList.remove('is-updated');
        void el.offsetWidth;
        el.classList.add('is-updated');
        window.setTimeout(function () {
            el.classList.remove('is-updated');
        }, 560);
    };

    window.otrCaptureList = function () {
        return listItems().map(function (el) {
            return { id: itemKey(el), top: docTop(el) };
        });
    };

    window.otrPlayListFlip = function (snapshot) {
        if (!snapshot || prefersReduced()) return;
        const first = new Map(snapshot.map(function (row) { return [row.id, row.top]; }));
        const moving = [];
        listItems().forEach(function (el) {
            el.classList.remove('otr-slide-in');
            const prev = first.get(itemKey(el));
            if (prev == null) {
                el.classList.add('otr-slide-in');
                return;
            }
            const dy = prev - docTop(el);
            if (Math.abs(dy) < 2) return;
            el.classList.add('is-flipping');
            el.style.animation = 'none';
            el.style.transition = 'none';
            el.style.transform = 'translateY(' + dy + 'px)';
            moving.push(el);
        });
        if (!moving.length) return;
        void document.body.offsetHeight;
        window.requestAnimationFrame(function () {
            moving.forEach(function (el) {
                el.style.transition = 'transform ' + FLIP_MS + 'ms cubic-bezier(0.22, 1, 0.36, 1)';
                el.style.transform = 'translateY(0)';
            });
        });
        window.setTimeout(function () {
            moving.forEach(function (el) {
                el.classList.remove('is-flipping');
                el.style.transition = '';
                el.style.transform = '';
                el.style.animation = '';
            });
        }, FLIP_MS + 40);
    };

    window.otrWithListFlip = function (fn) {
        const snap = window.otrCaptureList();
        const result = fn();
        if (result && typeof result.then === 'function') {
            return result.then(function (value) {
                window.otrPlayListFlip(snap);
                return value;
            });
        }
        window.otrPlayListFlip(snap);
        return result;
    };

    window.otrLeave = function (el) {
        if (!el) return Promise.resolve();
        const snap = window.otrCaptureList();
        if (prefersReduced()) {
            el.remove();
            return Promise.resolve();
        }
        el.classList.add('is-leaving');
        return new Promise(function (resolve) {
            window.setTimeout(function () {
                el.remove();
                window.otrPlayListFlip(snap);
                resolve();
            }, 220);
        });
    };

    window.otrShowPanelLoading = function (el) {
        if (!el) return;
        el.classList.remove('d-none');
        el.classList.add('otr-panel-loading');
        if (el.dataset.loaded !== '1') {
            el.innerHTML = '<div class="otr-panel-loading-bar" aria-hidden="true"></div>';
        }
        window.otrReveal(el);
    };

    function currentSort() {
        if ((new URLSearchParams(window.location.search).get('q') || '').trim()) return 'default';
        const select = document.getElementById('otr-list-sort');
        if (select && select.value) return select.value;
        return new URLSearchParams(window.location.search).get('sort') || 'default';
    }

    function activeFilters() {
        return Array.from(document.querySelectorAll('#list-filter-form input[name^="f_"]:checked')).map(function (inp) {
            return inp.name.slice(2);
        });
    }

    function cardSortTuple(el) {
        const sort = currentSort();
        const sid = parseInt(el.dataset.systemId || '0', 10) || 0;
        if (sort === 'updated_at') {
            return [el.dataset.updatedAt || '', sid];
        }
        if (sort === 'purchased_at') {
            return [el.dataset.joinDate || '', sid];
        }
        return [
            CATEGORY_ORDER[itemCategory(el)] ?? 99,
            parseInt(el.dataset.sortJin || '0', 10) || 0,
            parseInt(el.dataset.sortLinColor || '0', 10) || 0,
            parseInt(el.dataset.sortLinStatus || '0', 10) || 0,
            -sid,
        ];
    }

    function compareCards(a, b) {
        const sort = currentSort();
        if (sort === 'updated_at' || sort === 'purchased_at') {
            const left = sort === 'updated_at' ? (a.dataset.updatedAt || '') : (a.dataset.joinDate || '');
            const right = sort === 'updated_at' ? (b.dataset.updatedAt || '') : (b.dataset.joinDate || '');
            if (left !== right) return left < right ? 1 : -1;
            return (parseInt(b.dataset.systemId || '0', 10) || 0) - (parseInt(a.dataset.systemId || '0', 10) || 0);
        }
        const left = cardSortTuple(a);
        const right = cardSortTuple(b);
        for (let i = 0; i < left.length; i += 1) {
            if (left[i] < right[i]) return -1;
            if (left[i] > right[i]) return 1;
        }
        return 0;
    }

    function cardMatchesFilters(el) {
        if (window.ONWAY_PAGE) return true;
        const filters = activeFilters();
        if (!filters.length) return true;
        return filters.indexOf(itemCategory(el)) !== -1;
    }

    function sameOrder(current, next) {
        if (current.length !== next.length) return false;
        for (let i = 0; i < current.length; i += 1) {
            if (current[i] !== next[i]) return false;
        }
        return true;
    }

    window.otrReorderList = function () {
        const root = listRoot();
        if (!root) return false;
        const cards = allListItems();
        const sorted = cards.slice().sort(compareCards);
        if (sameOrder(cards, sorted)) return false;
        sorted.forEach(function (card) {
            root.appendChild(card);
        });
        return true;
    };

    window.otrAfterCardChange = function (systemId, snapshot) {
        const card = document.getElementById('item-' + systemId)
            || document.querySelector('.observe-row-wrap[data-system-id="' + systemId + '"]');
        if (card && !cardMatchesFilters(card)) {
            return window.otrLeave(card);
        }
        const moved = window.otrReorderList();
        if (moved) window.otrPlayListFlip(snapshot || window.otrCaptureList());
        return Promise.resolve();
    };

    function writeListQuery() {
        const params = new URLSearchParams(window.location.search);
        const form = document.getElementById('list-filter-form');
        ['jin', 'me', 'repair', 'suspended', 'complete'].forEach(function (key) {
            params.delete('f_' + key);
        });
        if (form && !window.ONWAY_PAGE) {
            const checked = activeFilters();
            const all = ['jin', 'me', 'repair', 'suspended', 'complete'];
            if (checked.length && checked.length !== all.length) {
                checked.forEach(function (key) { params.set('f_' + key, '1'); });
            }
        }
        const sort = currentSort();
        if (sort && sort !== 'default') params.set('sort', sort);
        else params.delete('sort');
        params.delete('page');
        const qs = params.toString();
        const next = window.location.pathname + (qs ? '?' + qs : '');
        window.history.replaceState(null, '', next);
        if (window.ITEM_ACTION_NEXT) {
            window.ITEM_ACTION_NEXT = window.location.pathname + window.location.search;
        }
        syncQueryDependents(params);
    }

    function syncQueryDependents(params) {
        const search = document.getElementById('pwcn-search');
        if (search) {
            search.querySelectorAll('input[type="hidden"]').forEach(function (inp) {
                if (inp.name !== 'q') inp.remove();
            });
            params.forEach(function (value, key) {
                if (key === 'q' || key === 'page') return;
                const inp = document.createElement('input');
                inp.type = 'hidden';
                inp.name = key;
                inp.value = value;
                search.appendChild(inp);
            });
        }
        document.querySelectorAll('.list-pagination a[href]').forEach(function (link) {
            const url = new URL(link.href, window.location.origin);
            ['jin', 'me', 'repair', 'suspended', 'complete', 'sort'].forEach(function (key) {
                url.searchParams.delete(key === 'sort' ? 'sort' : 'f_' + key);
            });
            params.forEach(function (value, key) {
                if (key === 'page') return;
                url.searchParams.set(key, value);
            });
            if (url.searchParams.get('page')) {
                link.href = url.pathname + '?' + url.searchParams.toString();
            }
        });
        document.querySelectorAll('.list-view-option').forEach(function (option) {
            const url = new URL(option.href, window.location.origin);
            ['jin', 'me', 'repair', 'suspended', 'complete', 'sort', 'view'].forEach(function (key) {
                if (key === 'view') return;
                url.searchParams.delete(key === 'sort' ? 'sort' : 'f_' + key);
            });
            params.forEach(function (value, key) {
                if (key === 'page' || key === 'view') return;
                url.searchParams.set(key, value);
            });
            option.href = url.pathname + (url.searchParams.toString() ? '?' + url.searchParams.toString() : '');
        });
    }

    const FILTER_LABELS = {
        jin: '待靳填写',
        me: '待我操作',
        repair: '维修中',
        suspended: '搁置',
        complete: '已完成',
    };

    function updateFilterSummary() {
        const el = document.getElementById('otr-list-filter-summary');
        if (!el) return;
        const checked = activeFilters();
        const all = ['jin', 'me', 'repair', 'suspended', 'complete'];
        if (!checked.length || checked.length === all.length) {
            el.textContent = '全部';
            return;
        }
        if (checked.length === 1) {
            el.textContent = FILTER_LABELS[checked[0]] || checked[0];
            return;
        }
        el.textContent = '已选 ' + checked.length + ' 项';
    }

    function updateFilterMeta() {
        updateFilterSummary();
        const visible = listItems().length;
        let empty = document.getElementById('otr-filter-empty');
        const root = listRoot();
        if (!root) return;
        if (!visible) {
            if (!empty) {
                empty = document.createElement('div');
                empty.id = 'otr-filter-empty';
                empty.className = 'text-center text-muted py-4';
                empty.innerHTML = '<p>比较没有了</p>';
                root.insertAdjacentElement('afterend', empty);
            }
            empty.classList.remove('d-none');
        } else if (empty) {
            empty.classList.add('d-none');
        }
    }

    function markActionRowStarts(root) {
        const scope = root && root.querySelectorAll ? root : document;
        scope.querySelectorAll('.item-row-actions, .detail-actions, .todo-card-actions, .observe-row-actions, .item-gallery-toolbar').forEach(function (row) {
            const buttons = Array.from(row.querySelectorAll('.btn')).filter(function (btn) {
                if (btn.classList.contains('d-none') || btn.offsetParent === null) return false;
                const style = window.getComputedStyle(btn);
                return style.display !== 'none' && style.visibility !== 'hidden';
            });
            let lastTop = null;
            buttons.forEach(function (btn) {
                const top = btn.getBoundingClientRect().top;
                const start = lastTop === null || Math.abs(top - lastTop) > 6;
                btn.classList.toggle('is-row-start', start);
                if (start) lastTop = top;
            });
        });
    }

    window.otrMarkActionRows = function (root) {
        markActionRowStarts(root);
    };

    function scheduleActionRowMarks() {
        window.requestAnimationFrame(function () {
            markActionRowStarts();
        });
    }

    window.otrSyncLoadedCards = function () {
        allListItems().forEach(function (el) {
            const show = cardMatchesFilters(el);
            el.classList.toggle('d-none', !show);
            el.classList.toggle('is-filtered-out', !show);
        });
        window.otrReorderList();
        updateFilterMeta();
        scheduleActionRowMarks();
    };

    window.otrApplyClientFilterSort = function () {
        const run = function () {
            const snap = window.otrCaptureList();
            allListItems().forEach(function (el) {
                const show = cardMatchesFilters(el);
                el.classList.toggle('d-none', !show);
                el.classList.toggle('is-filtered-out', !show);
            });
            window.otrReorderList();
            writeListQuery();
            updateFilterMeta();
            window.otrPlayListFlip(snap);
        };
        if (typeof window.otrEnsureListFilled === 'function') {
            return window.otrEnsureListFilled().then(run);
        }
        run();
        return Promise.resolve();
    };

    function saveListSnapshot() {
        try {
            sessionStorage.setItem('otr-list-flip', JSON.stringify({
                path: window.location.pathname,
                items: window.otrCaptureList(),
            }));
        } catch (err) {
            /* ignore quota / private mode */
        }
    }

    function restoreListSnapshot() {
        let payload = null;
        try {
            payload = JSON.parse(sessionStorage.getItem('otr-list-flip') || 'null');
            sessionStorage.removeItem('otr-list-flip');
        } catch (err) {
            payload = null;
        }
        if (!payload || payload.path !== window.location.pathname || !payload.items) return;
        document.documentElement.classList.add('otr-flip-restore');
        window.otrPlayListFlip(payload.items);
        window.setTimeout(function () {
            document.documentElement.classList.remove('otr-flip-restore');
        }, FLIP_MS + 40);
    }

    function clearPressed() {
        document.querySelectorAll('.is-pressed').forEach(function (el) {
            el.classList.remove('is-pressed');
        });
    }

    document.addEventListener('pointerdown', function (e) {
        const btn = e.target.closest('button, .btn, .pwcn-search-submit, .list-view-pill, .login-numpad-key');
        if (!btn || btn.disabled) return;
        btn.classList.add('is-pressed');
    });
    document.addEventListener('pointerup', clearPressed);
    document.addEventListener('pointercancel', clearPressed);
    document.addEventListener('pointerleave', clearPressed, true);

    document.addEventListener('submit', function (e) {
        const form = e.target;
        if (!(form instanceof HTMLFormElement)) return;
        form.classList.add('is-submitting');
        const btn = form.querySelector('[type="submit"]');
        if (btn && !btn.disabled) btn.classList.add('is-pending');
        if (form.id === 'pwcn-search') {
            form.classList.add('is-submitting');
            saveListSnapshot();
        }
    });

    document.getElementById('list-filter-form')?.addEventListener('change', function (e) {
        if (e.target && (e.target.matches('input[name^="f_"]') || e.target.matches('#otr-list-sort'))) {
            window.otrApplyClientFilterSort();
        }
    });
    document.getElementById('list-filter-form')?.addEventListener('click', function (e) {
        const option = e.target.closest('.list-sort-option');
        if (!option) return;
        const input = document.getElementById('otr-list-sort');
        const summary = document.getElementById('otr-list-sort-summary');
        const toggle = document.getElementById('otr-list-sort-toggle');
        if (!input) return;
        input.value = option.dataset.sort || 'default';
        if (summary) summary.textContent = option.textContent.trim();
        document.querySelectorAll('.list-sort-option').forEach(function (btn) {
            btn.setAttribute('aria-selected', btn === option ? 'true' : 'false');
        });
        if (toggle && window.bootstrap && window.bootstrap.Dropdown) {
            window.bootstrap.Dropdown.getOrCreateInstance(toggle).hide();
        }
        input.dispatchEvent(new Event('change', { bubbles: true }));
    });
    function bootListUi() {
        updateFilterSummary();
        restoreListSnapshot();
        scheduleActionRowMarks();
    }
    window.addEventListener('resize', scheduleActionRowMarks);
    window.addEventListener('load', scheduleActionRowMarks);
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', bootListUi);
    } else {
        bootListUi();
    }
})();
