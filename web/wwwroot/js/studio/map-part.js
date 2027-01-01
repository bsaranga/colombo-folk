/* Base for everything that works with the map. Finds the <city-map> around it, and stops
   listening when it is taken off the page. */
import "./city-map.js";   // the map must be ready before its parts

export class MapPart extends HTMLElement {
  #listening;

  connectedCallback() {
    this.map = this.closest("city-map");
    this.#listening = new AbortController();
    this.start();
  }

  disconnectedCallback() {
    this.#listening.abort();
    this.stop();
  }

  /** Listens until this element leaves the page. */
  on(target, type, listener) {
    target.addEventListener(type, listener, { signal: this.#listening.signal });
  }

  /** Where on the map a pointer is. */
  under(e) {
    const { camera } = this.map;
    return { x: (e.clientX - camera.x) / camera.k, y: (e.clientY - camera.y) / camera.k };
  }

  /** Follows a pointer that went down on a knob, until it is let go. The map stays where it is. */
  drag(e, move, done) {
    e.stopPropagation();
    const dragging = new AbortController(), { signal } = dragging;
    // On the window, because a knob may be drawn anew at every step.
    window.addEventListener("pointermove", (next) => { if (next.pointerId === e.pointerId) move(this.under(next)); }, { signal });
    for (const type of ["pointerup", "pointercancel"]) window.addEventListener(type, (last) => {
      if (last.pointerId !== e.pointerId) return;
      dragging.abort();
      done?.();
    }, { signal });
  }

  start() {}
  stop() {}
}
