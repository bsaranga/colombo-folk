/* <map-focus href="/places/town-hall">: points the map at a place for as long as this is
   on the page. The server puts it in a panel; htmx swapping the panel does the rest. */
import { MapPart } from "./map-part.js";

export class MapFocus extends MapPart {
  start() { this.map.select(this.getAttribute("href")); }
  stop() { this.map.select(null); }
}

customElements.define("map-focus", MapFocus);
