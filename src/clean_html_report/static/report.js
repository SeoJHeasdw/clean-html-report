/* clean-html-report runtime: tooltips, table sort, copy, print, TOC highlight. No dependencies, works offline. */
(function () {
  "use strict";
  var tt = document.getElementById("tt");
  var cur = null;

  function build(el) {
    var d;
    try { d = JSON.parse(el.getAttribute("data-tip")); } catch (e) { return false; }
    tt.textContent = "";
    if (d.t) {
      var h = document.createElement("div");
      h.className = "tt-t";
      h.textContent = d.t;
      tt.appendChild(h);
    }
    (d.r || []).forEach(function (r) {
      var row = document.createElement("div");
      row.className = "tt-r";
      var k = document.createElement("i");
      k.className = "tt-k " + (r[2] || "") + " k-" + (r[3] || "");
      row.appendChild(k);
      var v = document.createElement("b");
      v.textContent = r[1];
      row.appendChild(v);
      if (r[0]) {
        var n = document.createElement("span");
        n.textContent = r[0];
        row.appendChild(n);
      }
      tt.appendChild(row);
    });
    return true;
  }

  function place(x, y) {
    var w = tt.offsetWidth, h = tt.offsetHeight;
    var left = x + 14, top = y + 14;
    if (left + w > window.innerWidth - 8) left = x - w - 14;
    if (top + h > window.innerHeight - 8) top = y - h - 14;
    tt.style.left = Math.max(8, left) + "px";
    tt.style.top = Math.max(8, top) + "px";
  }

  if (tt) {
    document.addEventListener("pointermove", function (e) {
      var el = e.target && e.target.closest ? e.target.closest("[data-tip]") : null;
      if (!el) {
        if (!tt.hidden) tt.hidden = true;
        cur = null;
        return;
      }
      if (el !== cur) {
        cur = el;
        if (!build(el)) return;
        tt.hidden = false;
      }
      place(e.clientX, e.clientY);
    }, { passive: true });
    document.addEventListener("pointerleave", function () { tt.hidden = true; cur = null; });
    document.addEventListener("focusin", function (e) {
      var el = e.target.closest ? e.target.closest("[data-tip]") : null;
      if (!el || !build(el)) return;
      var r = el.getBoundingClientRect();
      tt.hidden = false;
      place(r.left + r.width / 2, r.top);
    });
    document.addEventListener("focusout", function () { tt.hidden = true; });
  }

  document.addEventListener("click", function (e) {
    var btn = e.target.closest && e.target.closest("[data-action]");
    if (!btn) return;
    var a = btn.getAttribute("data-action");
    if (a === "print") window.print();
    if (a === "copy") {
      var code = btn.closest(".code-block").querySelector("code");
      var txt = code ? code.textContent : "";
      var done = function () { btn.textContent = "copied"; setTimeout(function () { btn.textContent = "copy"; }, 1200); };
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(txt).then(done, function () {});
      else {
        var ta = document.createElement("textarea");
        ta.value = txt; document.body.appendChild(ta); ta.select();
        try { document.execCommand("copy"); done(); } catch (err) {}
        document.body.removeChild(ta);
      }
    }
  });

  // Sortable tables: click a header to sort (numeric-aware); a total row stays last.
  function cellKey(td) {
    var s = (td.textContent || "").trim();
    var n = parseFloat(s.replace(/[,\s%₩$€£¥원건명개회]/g, "").replace(/[^\d.+\-eE]/g, ""));
    return { s: s, n: isNaN(n) || !/\d/.test(s) ? null : n };
  }
  Array.prototype.forEach.call(document.querySelectorAll("table[data-sortable]"), function (table) {
    var ths = table.querySelectorAll("thead th");
    Array.prototype.forEach.call(ths, function (th, idx) {
      th.addEventListener("click", function () {
        var dir = th.getAttribute("aria-sort") === "ascending" ? "descending" : "ascending";
        Array.prototype.forEach.call(ths, function (o) { o.removeAttribute("aria-sort"); });
        th.setAttribute("aria-sort", dir);
        var body = table.tBodies[0];
        var rows = Array.prototype.slice.call(body.rows);
        var total = rows.filter(function (r) { return r.classList.contains("total"); });
        rows = rows.filter(function (r) { return !r.classList.contains("total"); });
        rows.sort(function (a, b) {
          var x = cellKey(a.cells[idx]), y = cellKey(b.cells[idx]);
          var c = (x.n !== null && y.n !== null) ? x.n - y.n : x.s.localeCompare(y.s, document.documentElement.lang || "ko", { numeric: true });
          return dir === "ascending" ? c : -c;
        });
        rows.concat(total).forEach(function (r) { body.appendChild(r); });
      });
    });
  });

  // Sidebar TOC: highlight the section in view.
  var side = document.querySelector(".toc-side");
  if (side && "IntersectionObserver" in window) {
    var links = {};
    Array.prototype.forEach.call(side.querySelectorAll("a[href^='#']"), function (a) { links[a.getAttribute("href").slice(1)] = a; });
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (en.isIntersecting && links[en.target.id]) {
          Object.keys(links).forEach(function (k) { links[k].classList.remove("active"); });
          links[en.target.id].classList.add("active");
        }
      });
    }, { rootMargin: "0px 0px -70% 0px" });
    Object.keys(links).forEach(function (id) { var el = document.getElementById(id); if (el) io.observe(el); });
  }
})();
