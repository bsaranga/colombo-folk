/* <map-focus href="/places/town-hall">: points the city at a place for as long as this is
   on the page. The server puts it in a panel; htmx swapping the panel does the rest. */
export class MapFocus extends HTMLElement {
  #city;

  connectedCallback() {
    this.#city = this.closest("city-scene");
    this.#city.select(this.getAttribute("href"));
  }

  disconnectedCallback() { this.#city.select(null); }
}

customElements.define("map-focus", MapFocus);
