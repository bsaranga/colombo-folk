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

  start() {}
  stop() {}
}
