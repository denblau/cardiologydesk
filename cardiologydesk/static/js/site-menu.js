/*
 * Site menu (#58): the brand button opens a compact panel; items with a
 * chevron open a second pane beside it. Disclosure pattern: buttons with
 * aria-expanded control panels marked `hidden`, so links stay plain links
 * and Tab works as usual.
 *
 * - Click/tap the brand to open or close; click outside or press Escape to close.
 * - Submenus open on click, and on hover for mouse users.
 * - ArrowRight on a submenu button opens it and focuses its first item;
 *   ArrowLeft or Escape inside a submenu closes it and returns focus.
 * - Panes are kept inside the viewport, overlapping the panel on narrow
 *   screens.
 */
(function () {
  "use strict";

  const EDGE = 8; // px kept free between a pane and the viewport edge
  const HOVER_DELAY = 120; // ms before a hovered submenu opens or closes

  function init(menu) {
    const trigger = menu.querySelector("[data-cd-menu-trigger]");
    const panel = document.getElementById(trigger.getAttribute("aria-controls"));
    const subTriggers = Array.from(menu.querySelectorAll("[data-cd-sub-trigger]"));
    let hoverTimer = null;

    const paneFor = (button) => document.getElementById(button.getAttribute("aria-controls"));
    const isOpen = () => trigger.getAttribute("aria-expanded") === "true";

    function closeSub(button) {
      button.setAttribute("aria-expanded", "false");
      const pane = paneFor(button);
      pane.hidden = true;
      pane.style.left = "";
      pane.style.top = "";
    }

    function closeAllSubs(except) {
      subTriggers.forEach((b) => { if (b !== except) closeSub(b); });
    }

    // Hover never closes a pane the keyboard is working in.
    function hoverClose(button) {
      const pane = paneFor(button);
      if (!pane.contains(document.activeElement)) closeSub(button);
    }

    function hoverCloseAll() {
      subTriggers.forEach(hoverClose);
    }

    function placePane(pane, viewportWidth) {
      // Beside the panel, top aligned with the item; then nudge it back
      // inside the viewport (it overlaps the panel on phones).
      pane.style.left = "";
      pane.style.top = "";
      const rect = pane.getBoundingClientRect();
      const overflowRight = rect.right - (viewportWidth - EDGE);
      if (overflowRight > 0) {
        pane.style.left = `${pane.offsetLeft - overflowRight}px`;
      }
      const overflowBottom = rect.bottom - (window.innerHeight - EDGE);
      if (overflowBottom > 0 && rect.top - overflowBottom >= EDGE) {
        pane.style.top = `${pane.offsetTop - overflowBottom}px`;
      }
    }

    function openSub(button) {
      closeAllSubs(button);
      // Measure before showing the pane: a pane sticking out would widen
      // the page on phones and hide the overflow from the measurement.
      const viewportWidth = document.documentElement.clientWidth;
      const pane = paneFor(button);
      button.setAttribute("aria-expanded", "true");
      pane.hidden = false;
      placePane(pane, viewportWidth);
    }

    function openMenu() {
      trigger.setAttribute("aria-expanded", "true");
      panel.hidden = false;
    }

    function closeMenu({ focusTrigger = false } = {}) {
      clearTimeout(hoverTimer);
      closeAllSubs();
      trigger.setAttribute("aria-expanded", "false");
      panel.hidden = true;
      if (focusTrigger) trigger.focus();
    }

    trigger.addEventListener("click", () => (isOpen() ? closeMenu() : openMenu()));

    subTriggers.forEach((button) => {
      const item = button.closest(".cd-has-sub");

      button.addEventListener("click", () => {
        if (button.getAttribute("aria-expanded") === "true") closeSub(button);
        else openSub(button);
      });

      button.addEventListener("keydown", (event) => {
        if (event.key === "ArrowRight") {
          event.preventDefault();
          clearTimeout(hoverTimer);
          openSub(button);
          const first = paneFor(button).querySelector("a, button");
          if (first) first.focus();
        }
      });

      paneFor(button).addEventListener("keydown", (event) => {
        if (event.key === "ArrowLeft" || event.key === "Escape") {
          event.preventDefault();
          clearTimeout(hoverTimer);
          event.stopPropagation();
          closeSub(button);
          button.focus();
        }
      });

      // Hover only for real mouse pointers; touch uses the click above.
      item.addEventListener("pointerenter", (event) => {
        if (event.pointerType !== "mouse") return;
        clearTimeout(hoverTimer);
        hoverTimer = setTimeout(() => openSub(button), HOVER_DELAY);
      });
      item.addEventListener("pointerleave", (event) => {
        if (event.pointerType !== "mouse") return;
        clearTimeout(hoverTimer);
        hoverTimer = setTimeout(() => hoverClose(button), HOVER_DELAY * 2);
      });
    });

    // Hovering a plain item closes any open submenu, as in desktop menus.
    panel.querySelectorAll(":scope > .cd-menu-list > li:not(.cd-has-sub)").forEach((li) => {
      li.addEventListener("pointerenter", (event) => {
        if (event.pointerType !== "mouse") return;
        clearTimeout(hoverTimer);
        hoverTimer = setTimeout(hoverCloseAll, HOVER_DELAY);
      });
    });

    document.addEventListener("click", (event) => {
      if (isOpen() && !menu.contains(event.target)) closeMenu();
    });

    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && isOpen()) closeMenu({ focusTrigger: true });
    });

    // Keyboard users tabbing out of the menu close it.
    menu.addEventListener("focusout", (event) => {
      if (isOpen() && event.relatedTarget && !menu.contains(event.relatedTarget)) closeMenu();
    });

    window.addEventListener("resize", () => closeAllSubs());
  }

  document.querySelectorAll("[data-cd-menu]").forEach(init);
})();
