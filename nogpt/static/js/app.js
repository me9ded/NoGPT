// NoGPT progressive enhancements. Everything works without JavaScript.
(function () {
  "use strict";

  // Loading state: disable submit buttons once a form is submitted.
  document.addEventListener("submit", function (event) {
    var form = event.target;
    if (form.dataset.submitting === "true") {
      event.preventDefault();
      return;
    }
    form.dataset.submitting = "true";
    form.setAttribute("aria-busy", "true");
    form.querySelectorAll("button[type=submit], button:not([type])").forEach(function (button) {
      if (button.dataset.loadingText) {
        button.textContent = button.dataset.loadingText;
      }
      button.disabled = true;
    });
  });

  // Restore buttons when the page is shown from the back/forward cache.
  window.addEventListener("pageshow", function (event) {
    if (!event.persisted) return;
    document.querySelectorAll("form[data-submitting]").forEach(function (form) {
      delete form.dataset.submitting;
      form.removeAttribute("aria-busy");
      form.querySelectorAll("button[disabled]").forEach(function (b) { b.disabled = false; });
    });
  });

  // Tabs: elements with data-tabs contain [role=tab] buttons controlling panels.
  document.querySelectorAll("[data-tabs]").forEach(function (tablist) {
    var tabs = Array.prototype.slice.call(tablist.querySelectorAll("[role=tab]"));
    function select(tab) {
      tabs.forEach(function (t) {
        var selected = t === tab;
        t.setAttribute("aria-selected", String(selected));
        t.tabIndex = selected ? 0 : -1;
        document.getElementById(t.getAttribute("aria-controls")).hidden = !selected;
      });
    }
    tablist.hidden = false;
    tabs.forEach(function (tab, index) {
      tab.addEventListener("click", function () { select(tab); });
      tab.addEventListener("keydown", function (e) {
        var delta = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
        if (!delta) return;
        var next = tabs[(index + delta + tabs.length) % tabs.length];
        next.focus();
        select(next);
      });
    });
    select(tabs.find(function (t) { return t.getAttribute("aria-selected") === "true"; }) || tabs[0]);
  });
})();
