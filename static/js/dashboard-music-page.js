"use strict";

// The Music page (the Jukebox): a large view of one album, then every album, on the library page template
// (dashboard-shelf-page.js). Albums are square covers; Play opens the album in Navidrome. Only KotiBot's own
// /api/shelves/jukebox routes are read; music text is untrusted, so nodes are built with textContent.
(function () {
  const COVER = /^\/api\/shelves\/jukebox\/cover\/[A-Za-z0-9_-]+$/;
  const ALBUM_PATH = /^\/music\/app\/#\/album\/[A-Za-z0-9_-]+\/show$/;

  const parts = () => window.dashboardShelfParts;

  function load(get) {
    return get("/api/shelves/jukebox/albums").then(reply => {
      if (!reply || !reply.available || !Array.isArray(reply.items)) return null;

      return {
        watching: [],
        added: Array.isArray(reply.added) ? reply.added : [],
        items: reply.items,
        people: reply.people || {}
      };
    });
  }

  // The picture, only from KotiBot's own cover route.
  const art = item => (COVER.test(String(item.image)) ? item : { ...item, image: "" });

  // A square cover as wide as a film's, so the row differs from Theater's only in height.
  function cover(item) {
    const { el, poster } = parts();
    const node = el("a", "dashboard-home-library-cover shelf-album");

    node.append(...Array.from(poster(art(item)).children));
    node.href = "#";
    node.title = [item.title, item.subtitle].filter(Boolean).join(" \u00b7 ");
    node.setAttribute("aria-label", node.title);

    return node;
  }

  // One line that keeps its place whether or not it has anything to say.
  function credit(iconName, label, text) {
    const { el, icon } = parts();
    const row = el("div", "dashboard-home-nowplaying-line");
    const name = el("span", "dashboard-home-nowplaying-year");

    name.append(icon(iconName), ` ${label}`);
    row.append(name, el("span", "shelf-credit-text", text));

    return row;
  }

  function runtime(minutes) {
    if (!Number.isFinite(minutes) || minutes < 1) return "";

    return minutes >= 60 ? `${Math.floor(minutes / 60)}h ${minutes % 60}m` : `${minutes}m`;
  }

  // The album: title and year, genres, its tracks, how it is stored, who it is by, and Play; the cover on the right.
  function hero(item) {
    const { el, control, poster } = parts();
    const group = () => el("div", "shelf-group");
    const line = () => el("div", "dashboard-home-nowplaying-line");
    const tags = line();
    const capsules = group();
    const credits = group();

    tags.classList.add("shelf-tags");
    (item.quality || []).forEach(label => tags.appendChild(el("span", "videos-tag", label)));
    capsules.appendChild(tags);
    credits.append(
      credit("user-group", "Artist", item.subtitle || ""),
      credit("music", "Tracks", item.tracks ? String(item.tracks) : ""),
      credit("clock", "Runtime", runtime(item.runtime_minutes))
    );

    const path = String(item.path || "");
    const play = control(ALBUM_PATH.test(path) ? "a" : "button", "play", "Play", "is-primary");

    if (ALBUM_PATH.test(path)) {
      play.href = window.dashboardServiceUrl("jukebox", path);
      play.target = "_blank";
      play.rel = "noopener noreferrer";
    } else {
      // Its address arrives with the album's details; the button keeps its room until then.
      play.setAttribute("aria-hidden", "true");
      play.tabIndex = -1;
      play.classList.add("is-pending");
    }

    const picture = poster(art(item));

    picture.classList.add("is-square");

    const genres = line();

    genres.appendChild(el("span", "dashboard-home-nowplaying-year", (item.genres || []).join(", ")));

    const { root, name } = window.dashboardNowPlaying({
      art: picture, title: item.title, after: item.year ? String(item.year) : "",
      body: [el("p", "dashboard-home-nowplaying-overview", item.overview || ""), capsules, credits], controls: [play],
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

  const music = window.createDashboardShelfPage({
    name: "jukebox",
    title: "Jukebox",
    section: "sectionJukebox",
    aside: "jukebox",
    coverRatio: 2 / 3,
    rowLabels: ["Previous albums", "Next albums"],
    backdrop: COVER,
    backdrops: album => [album.image],
    detailUrl: id => `/api/shelves/jukebox/album/${encodeURIComponent(id)}`,
    cover,
    load,
    hero,
    filters: {
      key: "kotibot.music.filters",
      searchUrl: "/api/shelves/jukebox/search",
      placeholder: "Album, artist, song",
      unit: ["album", "album"],
      flags: [["favorites", "Favorites"], ["recent", "Recently added"], ["unwatched", "Unplayed"]],
      eras: [],
      people: [["artist", "Artists", "artists"], ["playlist", "Playlists", "playlists"]],
      portraits: { groups: ["artist"], pattern: /^\/api\/shelves\/jukebox\/cover\/ar-[A-Za-z0-9_-]+$/ }
    }
  });

  window.showJukeboxPage = music.show;
})();
