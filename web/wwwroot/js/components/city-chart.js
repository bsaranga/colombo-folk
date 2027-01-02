/* <city-chart src="...">: a small map of the whole region, north up. It shows where the middle of the view is and
   which ground is on screen. Click or drag to go somewhere else. The server draws the <svg> inside it. */
import { loadSvg } from "../svg.js";

const FADE = 6000;                       // metres from the camera to where the ground on screen is no longer marked

export class CityChart extends HTMLElement {
  #listening;

  connectedCallback() {
    const city = this.closest("city-scene"), svg = this.querySelector("svg"), seen = svg.querySelector("polygon"), middle = svg.querySelector("circle"), light = svg.querySelector("radialGradient");
    const { signal } = this.#listening = new AbortController();
    light.setAttribute("r", FADE);
    loadSvg(this.getAttribute("src")).then((ground) => svg.querySelector("g").replaceChildren(...ground.childNodes), () => {});

    city.addEventListener("city:view", ({ detail: { east, north, camera, ground } }) => {
      seen.setAttribute("points", ground.map(([e, n]) => `${Math.round(e)},${Math.round(-n)}`).join(" "));
      for (const [mark, [e, n]] of [[middle, [east, north]], [light, camera]]) {
        mark.setAttribute("cx", Math.round(e));
        mark.setAttribute("cy", Math.round(-n));
      }
    }, { signal });

    const goTo = (e) => {
      const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(svg.getScreenCTM().inverse());
      city.goTo(p.x, -p.y);
    };
    svg.addEventListener("pointerdown", (e) => { svg.setPointerCapture(e.pointerId); goTo(e); }, { signal });
    svg.addEventListener("pointermove", (e) => { if (svg.hasPointerCapture(e.pointerId)) goTo(e); }, { signal });
    this.hidden = false;
  }

  disconnectedCallback() { this.#listening.abort(); }
}

customElements.define("city-chart", CityChart);
