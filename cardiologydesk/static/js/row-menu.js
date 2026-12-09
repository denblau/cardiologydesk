/*
 * Row action menus ("⋯" in list tables). The tables sit in .table-responsive,
 * a scroll container; iOS Safari hides position:fixed descendants of such
 * containers, so the menu is moved to <body> while open and put back when it
 * closes.
 */
(function () {
  "use strict";

  const homes = new WeakMap(); // menu -> {parent, next}

  document.addEventListener("show.bs.dropdown", (event) => {
    const toggle = event.target;
    if (!toggle.classList || !toggle.classList.contains("cd-row-menu-toggle")) return;
    const menu = toggle.nextElementSibling;
    if (!menu || !menu.classList.contains("dropdown-menu")) return;
    homes.set(menu, { parent: menu.parentNode, next: menu.nextSibling });
    document.body.appendChild(menu);
  });

  document.addEventListener("hidden.bs.dropdown", (event) => {
    const toggle = event.target;
    if (!toggle.classList || !toggle.classList.contains("cd-row-menu-toggle")) return;
    // The menu is no longer next to the toggle; find it by its recorded home.
    const parent = toggle.parentNode;
    document.querySelectorAll("body > .cd-dropdown").forEach((menu) => {
      const home = homes.get(menu);
      if (home && home.parent === parent) {
        parent.insertBefore(menu, home.next);
        homes.delete(menu);
      }
    });
  });
})();
