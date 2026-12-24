// Now playing template: the one thing a card is showing now, its text beside its cover. The Theater, Arcade,
// Library and Steam cards and the Theater page use it. The layout is in style.css; a card says which side the
// cover (thumb) sits on and what it has to say.
(function () {
  const BASE = "dashboard-home-nowplaying";

  function node(tag, className, text) {
    const item = document.createElement(tag);

    item.className = className;
    if (text !== undefined) item.textContent = text;

    return item;
  }

  // art: the cover. thumb: "right" or "left". after: words beside the name. body: what sits between the name and
  // the buttons, in order. group: for a card with more lines under its name, takes the name's line and returns
  // the block that stands in its place.
  window.dashboardNowPlaying = function ({ art, thumb = "right", title, after = "", body = [], controls = [], group }) {
    const left = thumb === "left";
    const root = node("div", left ? `${BASE} is-thumb-left` : BASE);
    const main = node("div", `${BASE}-main`);
    const line = node("div", `${BASE}-line`);
    const name = node("div", `${BASE}-title`, title);
    const buttons = node("div", `${BASE}-controls`);

    line.appendChild(name);
    if (after) line.appendChild(node("span", `${BASE}-year`, after));
    main.appendChild(group ? group(line) : line);
    body.forEach(item => main.appendChild(item));
    controls.forEach(button => buttons.appendChild(button));
    main.appendChild(buttons);

    // Source order follows the eye.
    (left ? [art, main] : [main, art]).forEach(item => root.appendChild(item));

    return { root, main, line, name };
  };
})();
