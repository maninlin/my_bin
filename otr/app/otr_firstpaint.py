"""Cold HTML visits get PenWiki-style loader first; the real page is fetched after."""

from __future__ import annotations

import html
import re

from flask import Response, current_app, request

_BOT_RE = re.compile(
    r"bot|crawl|spider|slurp|bingpreview|facebookexternalhit|mediapartners",
    re.I,
)


def wants_loader() -> bool:
    if (current_app.config.get("INSTANCE_KEY") or "") != "otr":
        return False
    if request.method != "GET":
        return False
    if request.endpoint == "static":
        return False
    if request.headers.get("X-OTR-Content") == "1":
        return False
    if request.args.get("otr_content") is not None:
        return False
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return False
    accept = request.headers.get("Accept") or ""
    if "text/html" not in accept:
        return False
    ua = request.headers.get("User-Agent") or ""
    if _BOT_RE.search(ua):
        return False
    if keeps_current_page():
        return False
    return True


def keeps_current_page() -> bool:
    cache = request.headers.get("Cache-Control") or ""
    if "max-age=0" in cache.lower():
        return False
    fetch_site = (request.headers.get("Sec-Fetch-Site") or "").lower()
    if fetch_site == "same-origin":
        return True
    if fetch_site:
        return False
    referer = request.headers.get("Referer") or ""
    host = request.host or ""
    if not referer or not host:
        return False
    from urllib.parse import urlparse

    referer_host = urlparse(referer).hostname or ""
    return referer_host.lower() == host.split(":")[0].lower()


def loader_response() -> Response:
    root = request.script_root or current_app.config.get("URL_MOUNT") or "/otr"
    brand = current_app.config.get("APP_BRAND") or "出入库"
    fallback = request.full_path if request.query_string else request.path
    if fallback.endswith("?") and not request.query_string:
        fallback = request.path
    if fallback.startswith("/") and not fallback.startswith(root):
        fallback = root + fallback
    fallback_esc = html.escape(fallback, quote=True)
    join = "&amp;" if "?" in fallback else "?"
    css_root = html.escape(root + "/static", quote=True)
    title = html.escape(str(brand), quote=True)

    body = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<link rel="preload" href="{css_root}/vendor/bootstrap/bootstrap.min.css" as="style">
<link rel="preload" href="{css_root}/style.css" as="style">
<link rel="preload" href="{css_root}/pwcn-otr.css" as="style">
<link rel="preload" href="{css_root}/otr-motion.css" as="style">
<style>
	html,body{{margin:0;height:100%;background:#f5f5f7;color:#0d0d0d;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Hiragino Sans GB","Noto Sans SC","Microsoft YaHei",sans-serif}}
	.otr-first-meter{{min-height:100%;display:flex;align-items:center;justify-content:center;gap:.6rem}}
	.otr-first-meter svg{{display:block;width:40px;height:40px;transform:rotate(-90deg)}}
	.otr-first-meter circle{{fill:none;stroke-width:3}}
	.otr-first-track{{stroke:#e2e2e5}}
	.otr-first-bar{{stroke:#0285ff;stroke-linecap:round;stroke-dasharray:100.53;stroke-dashoffset:94.5;transition:stroke-dashoffset 120ms linear}}
	.otr-first-pct{{min-width:2.7rem;color:#0285ff;font-size:13px;font-weight:600;font-variant-numeric:tabular-nums;letter-spacing:.02em;line-height:1}}
	.otr-first-meter{{animation:otr-first-slide 320ms cubic-bezier(.22,1,.36,1) both}}
	.otr-first-pct{{animation:otr-first-in 320ms cubic-bezier(.22,1,.36,1) 40ms both}}
	@keyframes otr-first-slide{{from{{opacity:0;transform:translateY(-12px)}}to{{opacity:1;transform:none}}}}
	@keyframes otr-first-in{{from{{opacity:0;transform:translateY(8px)}}to{{opacity:1;transform:none}}}}
	@media (prefers-reduced-motion:reduce){{.otr-first-bar{{transition:none}}.otr-first-meter,.otr-first-pct{{animation:none}}}}
</style>
</head>
<body>
<div class="otr-first-meter" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="6" aria-label="页面加载进度">
	<svg viewBox="0 0 40 40" width="40" height="40" aria-hidden="true">
		<circle class="otr-first-track" cx="20" cy="20" r="16"></circle>
		<circle class="otr-first-bar" cx="20" cy="20" r="16"></circle>
	</svg>
	<span class="otr-first-pct">6%</span>
</div>
<noscript><meta http-equiv="refresh" content="0;url={fallback_esc}{join}otr_content=1"></noscript>
<script>
(function () {{
	var circle = 2 * Math.PI * 16;
	var bar = document.querySelector(".otr-first-bar");
	var label = document.querySelector(".otr-first-pct");
	var box = document.querySelector(".otr-first-meter");
	var currentPct = 0;
	var realPct = 0;
	var lastRealAt = Date.now();
	var nextStallAt = Date.now() + 1000 + Math.random() * 4000;
	var staticRoot = {root + "/static"!r};
	try {{
		var savedPct = parseInt(window.sessionStorage.getItem("otrMeterPct") || "0", 10);
		var savedAt = parseInt(window.sessionStorage.getItem("otrMeterAt") || "0", 10);
		if (savedPct && savedAt && Date.now() - savedAt < 15000) {{
			currentPct = Math.max(0, Math.min(95, savedPct));
		}}
	}} catch (e) {{}}

	function randRange(min, max) {{
		return min + Math.random() * (max - min);
	}}

	function paint(pct) {{
		pct = Math.max(currentPct, Math.min(100, Math.round(pct)));
		currentPct = pct;
		if (bar) {{
			bar.style.strokeDashoffset = String(circle * (1 - pct / 100));
		}}
		if (label) {{
			label.textContent = pct + "%";
		}}
		if (box) {{
			box.setAttribute("aria-valuenow", String(pct));
		}}
		try {{
			window.sessionStorage.setItem("otrMeterPct", String(pct));
			window.sessionStorage.setItem("otrMeterAt", String(Date.now()));
		}} catch (err) {{}}
	}}

	function noteReal(pct) {{
		pct = Math.max(0, Math.min(100, pct));
		if (pct > realPct) {{
			realPct = pct;
			lastRealAt = Date.now();
			nextStallAt = Date.now() + randRange(1000, 5000);
		}}
		paint(Math.max(realPct, currentPct));
	}}

	noteReal(Math.max(6, currentPct));
	var timer = window.setInterval(function () {{
		if (Date.now() < nextStallAt || Date.now() - lastRealAt < 1000) {{
			return;
		}}
		if (currentPct >= 95) {{
			nextStallAt = Date.now() + randRange(1000, 5000);
			return;
		}}
		paint(Math.min(95, currentPct + Math.round(randRange(1, 2))));
		nextStallAt = Date.now() + randRange(1000, 5000);
	}}, 250);

	function fail() {{
		var next = new URL(window.location.href);
		next.searchParams.set("otr_content", "1");
		window.location.replace(next.toString());
	}}

	function concatChunks(chunks, total) {{
		var out = new Uint8Array(total);
		var offset = 0;
		var i;
		for (i = 0; i < chunks.length; i++) {{
			out.set(chunks[i], offset);
			offset += chunks[i].length;
		}}
		return out;
	}}

	function stylesheetHrefs(page) {{
		var hrefs = [];
		var re = /<link\\b[^>]*rel="stylesheet"[^>]*>/gi;
		var tag;
		var href;
		while ((tag = re.exec(page))) {{
			href = /href="([^"]+)"/i.exec(tag[0]);
			if (href && href[1] && href[1].indexOf(staticRoot) !== -1) {{
				hrefs.push(new URL(href[1].replace(/&amp;/g, "&"), window.location.href).toString());
			}}
		}}
		return hrefs;
	}}

	function fetchCss(hrefs) {{
		if (!hrefs.length) {{
			hrefs = [
				new URL(staticRoot + "/vendor/bootstrap/bootstrap.min.css", window.location.href).toString(),
				new URL(staticRoot + "/style.css", window.location.href).toString(),
				new URL(staticRoot + "/pwcn-otr.css", window.location.href).toString(),
				new URL(staticRoot + "/otr-motion.css", window.location.href).toString()
			];
		}}
		return Promise.all(hrefs.map(function (href) {{
			return fetch(href, {{ credentials: "same-origin" }}).then(function (res) {{
				return res.ok ? res.text() : "";
			}}).catch(function () {{
				return "";
			}});
		}})).then(function (parts) {{
			return parts.join("\\n");
		}});
	}}

	function inlineCss(page, css) {{
		var style;
		if (!css) {{
			return page;
		}}
		style = "<style id=\\"otr-inline-css\\">" + css.replace(/<\\/style/gi, "<\\\\/style") + "</style>";
		if (page.indexOf("</head>") !== -1) {{
			return page.replace("</head>", style + "</head>");
		}}
		return style + page;
	}}

	function looksLikeApp(page) {{
		return page.indexOf("pwcn") !== -1 || page.indexOf("otr-login") !== -1 || page.indexOf("APP_ROOT") !== -1;
	}}

	function readHtml(res) {{
		var total = parseInt(res.headers.get("Content-Length") || "0", 10);
		noteReal(14);
		if (!res.body || !res.body.getReader) {{
			return res.text().then(function (page) {{
				noteReal(92);
				return page;
			}});
		}}
		var reader = res.body.getReader();
		var chunks = [];
		var loaded = 0;
		function pump() {{
			return reader.read().then(function (result) {{
				if (result.done) {{
					noteReal(92);
					return new TextDecoder("utf-8").decode(concatChunks(chunks, loaded));
				}}
				chunks.push(result.value);
				loaded += result.value.length;
				if (total > 0 && loaded <= total) {{
					noteReal(Math.min(90, 14 + (loaded / total) * 76));
				}} else {{
					noteReal(Math.min(84, 16 + Math.log(1 + loaded / 900) * 14));
				}}
				return pump();
			}});
		}}
		return pump();
	}}

	fetch(window.location.href, {{
		credentials: "same-origin",
		headers: {{ "X-OTR-Content": "1" }}
	}}).then(function (res) {{
		return readHtml(res).then(function (page) {{
			if (!res.ok || !page || !looksLikeApp(page)) {{
				fail();
				return;
			}}
			noteReal(94);
			return fetchCss(stylesheetHrefs(page)).then(function (css) {{
				window.clearInterval(timer);
				noteReal(100);
				try {{
					window.sessionStorage.removeItem("otrMeterPct");
					window.sessionStorage.removeItem("otrMeterAt");
				}} catch (err) {{}}
				if (res.url && res.url !== window.location.href) {{
					window.history.replaceState(null, "", res.url);
				}}
				document.open();
				document.write(inlineCss(page, css));
				document.close();
			}});
		}});
	}}).catch(fail);
}}());
</script>
</body>
</html>
"""
    resp = Response(body, mimetype="text/html; charset=utf-8")
    resp.headers["Cache-Control"] = "no-store, max-age=0"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    return resp


def maybe_firstpaint():
    if wants_loader():
        return loader_response()
    return None
