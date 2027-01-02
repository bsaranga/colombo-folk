/* <city-compass>: a compass whose card turns with the view, so that the mark on its rim points at the direction one
   looks in. Its button turns the view to the north. */
export class CityCompass extends HTMLElement {
  #listening;

  connectedCallback() {
    const city = this.closest("city-scene"), card = this.querySelector(".card");
    const { signal } = this.#listening = new AbortController();
    city.addEventListener("city:view", ({ detail: { heading } }) => card.style.rotate = `${-heading.toFixed(1)}deg`, { signal });
    this.querySelector("button").addEventListener("click", () => city.turnTo(0), { signal });
    this.hidden = false;
  }

  disconnectedCallback() { this.#listening.abort(); }
}

customElements.define("city-compass", CityCompass);
