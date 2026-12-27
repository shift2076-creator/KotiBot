"use strict";

// The Theater page: the film being watched with its details, then every film, on the library page template
// (dashboard-shelf-page.js). It uses the Home Theater card's parts and KotiBot's own routes; the browser never talks
// to Jellyfin.
(function () {
  const parts = () => window.dashboardShelfParts;

  function load(get) {
    return Promise.all([get("/api/shelves/jellyfin/continue"), get("/api/shelves/jellyfin/movies")]).then(([shelf, movies]) => {
      if (!shelf || !shelf.available) return null;

      return {
        watching: Array.isArray(shelf.items) ? shelf.items : [],
        added: Array.isArray(shelf.added) ? shelf.added : [],
        items: movies && movies.available && Array.isArray(movies.items) ? movies.items : [],
        people: (movies && movies.available && movies.people) || {}
      };
    });
  }

  const group = () => parts().el("div", "shelf-group");

  function line(...nodes) {
    const { el } = parts();
    const row = el("div", "dashboard-home-nowplaying-line");

    nodes.filter(Boolean).forEach(node => row.appendChild(typeof node === "string" ? el("span", "", node) : node));

    return row;
  }

  // One line that keeps its place whether or not it has anything to say; a long list is cut with an ellipsis.
  function credit(iconName, label, names, extra) {
    const { el, icon } = parts();
    const name = el("span", "dashboard-home-nowplaying-year");

    name.append(icon(iconName), ` ${label}`);

    return line(name, el("span", "shelf-credit-text", names.join(", ")), extra);
  }

  function runtime(minutes) {
    if (!Number.isFinite(minutes) || minutes < 1) return "";

    return minutes >= 60 ? `${Math.floor(minutes / 60)}h ${minutes % 60}m` : `${minutes}m`;
  }

  // The film being watched: title and year, genres, the overview, rating and score and how it looks and sounds, who made
  // it, who is in it, how long it runs and how far along they are, and the buttons; its cover sits on the right.
  // Every line keeps its place whether or not it has anything to say, so the hero never moves from film to film.
  function hero(item, reload) {
    const { el, icon, control, poster, detailsUrl, postReset, percentOf } = parts();
    const href = detailsUrl(item.id);
    const body = [el("p", "dashboard-home-nowplaying-overview", item.overview || "")];

    // Under the overview, one row of capsules: the rating, the score, then how it looks and sounds; a sound label
    // carries a speaker.
    const capsules = group();
    const tags = line(item.rating ? el("span", "videos-tag", item.rating) : null);
    const sound = new Set(item.sound || []);

    tags.classList.add("shelf-tags");

    if (item.score) {
      const score = el("span");

      score.append(icon("star"), ` ${item.score.toFixed(1)}`);
      tags.appendChild(score);
    }

    (item.quality || []).forEach(label => {
      const tag = el("span", "videos-tag");

      if (sound.has(label)) tag.appendChild(icon("volume-high"));
      tag.append(label);
      tags.appendChild(tag);
    });

    capsules.appendChild(tags);
    body.push(capsules);

    // The progress bar follows the length on its line, and only a film that has been watched has one.
    const length = runtime(item.runtime_minutes);
    const percent = percentOf(item);
    let track = null;

    if (percent > 0) {
      track = el("span", "dashboard-home-nowplaying-track");

      const fill = el("span");

      fill.style.width = `${percent}%`;
      track.setAttribute("role", "progressbar");
      track.setAttribute("aria-valuemin", "0");
      track.setAttribute("aria-valuemax", "100");
      track.setAttribute("aria-valuenow", String(percent));
      track.setAttribute("aria-label", `${item.title} progress`);
      track.appendChild(fill);
    }

    const people = group();

    people.append(
      credit("clapperboard", "Director", item.directors || []),
      credit("user-group", "Cast", item.cast || []),
      credit("clock", "Runtime", length ? [length] : [], track)
    );
    body.push(people);

    // Until the film's details arrive its progress is not known, so the buttons wait (their room is kept).
    const ready = item.loaded !== false;
    const started = percent > 0;
    const resume = control(href ? "a" : "button", "play", started ? "Resume" : "Play", "is-primary");

    if (href) {
      resume.href = href;
      resume.target = "_blank";
      resume.rel = "noopener noreferrer";
    } else {
      resume.disabled = true;
    }

    const restart = control("button", "rotate", "Restart");
    const remove = control("button", "xmark", "Remove");

    restart.addEventListener("click", () => {
      restart.disabled = true;
      postReset(item.id).then(ok => {
        if (ok && href) window.open(href, "_blank", "noopener,noreferrer");
        return reload();
      });
    });
    remove.addEventListener("click", () => {
      remove.disabled = true;
      postReset(item.id).then(reload);
    });

    if (!ready) {
      resume.setAttribute("aria-hidden", "true");
      resume.tabIndex = -1;
      resume.classList.add("is-pending");
    }

    // The genres sit tight under the name, as one group with it.
    const genres = line(el("span", "dashboard-home-nowplaying-year", (item.genres || []).join(", ")));
    const { root, name } = window.dashboardNowPlaying({
      art: poster(item), title: item.title, after: item.year || item.subtitle ? String(item.year || item.subtitle) : "",
      body, controls: ready && started ? [resume, restart, remove] : [resume],
      group: title => {
        const head = group();

        head.append(title, genres);

        return head;
      }
    });

    name.classList.add("shelf-title");
    name.title = item.title;

    return root;
  }

  const theater = window.createDashboardShelfPage({
    name: "theater",
    title: "Theater",
    section: "sectionTheater",
    aside: "theater",
    coverRatio: 2 / 3,
    rowLabels: ["Previous films", "Next films"],
    backdrop: /^\/api\/shelves\/jellyfin\/backdrop\/[0-9a-f]{32}\?tag=[0-9A-Za-z_-]{1,64}&index=[0-4]$/,
    backdrops: film => film.backdrops,
    detailUrl: id => `/api/shelves/jellyfin/movie/${encodeURIComponent(id)}`,
    cover: item => parts().cover(item),
    load,
    hero,
    filters: {
      key: "kotibot.theater.filters",
      searchUrl: "/api/shelves/jellyfin/search",
      placeholder: "Title, name, genre",
      unit: ["film", "title"],
      flags: [["favorites", "Favorites"], ["recent", "Recently added"], ["unwatched", "Unwatched"]],
      eras: [["Silent", "Silent", 0, 1929], ["Golden Age", "Golden", 1930, 1959],
        ["New Hollywood", "New wave", 1960, 1979], ["Modern", "Modern", 1980, 9999]],
      people: [["director", "Directors", "directors"], ["cast", "Cast", "cast"], ["shelf", "Shelves", "shelves"],
        ["playlist", "Playlists", "playlists"]],
      portraits: { groups: ["director", "cast"], pattern: /^\/api\/shelves\/jellyfin\/image\/[0-9a-f]{32}\?tag=[0-9A-Za-z_-]{1,64}$/ }
    }
  });

  window.showTheaterPage = theater.show;
  window.hideTheaterPage = theater.hide;
})();
