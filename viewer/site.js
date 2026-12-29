/* What every page of the site needs a script for: the star count, copy buttons, the fetcher's code,
   the old viewer's addresses, and reloading when ./ofd serve sees a changed record. Pages read fine without it. */
(() => {
  const root = new URL(".", document.currentScript.src);

  // The old viewer kept its views behind a # on the front page. Send those links on.
  if (document.body.classList.contains("front")) {
    const [view, id] = decodeURIComponent(location.hash.slice(1)).split("/");
    if (view === "graph") return location.replace(new URL("map/" + (id ? "#" + id : ""), root));
    if (view === "sources" || view === "table") return location.replace(new URL("browse/" + (id ? "#" + id : ""), root));
  }

  // The header lies on the page's own ground, and gets one of its own once something scrolls beneath it.
  const top = document.querySelector(".top"), menu = document.querySelector(".more");
  const lift = () => top.classList.toggle("off", scrollY > 6);
  top.classList.add("live");
  addEventListener("scroll", lift, {passive: true});
  lift();
  document.addEventListener("click", event => { if (menu.open && !menu.contains(event.target)) menu.open = false; });
  document.addEventListener("keydown", event => { if (event.key === "Escape" && menu.open) { menu.open = false; menu.firstElementChild.focus(); } });

  // GitHub gives the count for a public repository; if it will not, the button carries no number.
  const show = n => { for (const el of document.querySelectorAll("[data-stars]")) { el.textContent = n.toLocaleString("en-US"); el.hidden = false; } };
  (async () => {
    try {
      let n = Number(sessionStorage.getItem("ofd-stars"));
      if (!n) {
        const answer = await fetch("https://api.github.com/repos/naturalintell/open-financial-data", {headers: {Accept: "application/vnd.github+json"}});
        if (!answer.ok) return;
        n = Number((await answer.json()).stargazers_count);
        if (n) sessionStorage.setItem("ofd-stars", String(n));
      }
      if (n) show(n);
    } catch (error) { /* offline, or storage is off */ }
  })();

  document.addEventListener("click", async event => {
    const button = event.target.closest("[data-copy]");
    if (!button) return;
    try { await navigator.clipboard.writeText(button.dataset.copy); } catch (error) { return; }
    const use = button.querySelector("use"), before = use.getAttribute("href");
    use.setAttribute("href", "#i-check");
    button.classList.add("done");
    setTimeout(() => { use.setAttribute("href", before); button.classList.remove("done"); }, 1400);
  });

  document.addEventListener("toggle", async event => {
    const box = event.target;
    if (!box.open || !box.dataset.code) return;
    const pre = box.querySelector("pre"), id = box.dataset.code;
    delete box.dataset.code;
    try {
      const answer = await fetch(new URL("data/code/" + id + ".txt", root));
      pre.textContent = answer.ok ? await answer.text() : "The code could not be loaded.";
    } catch (error) { pre.textContent = "The code could not be loaded."; }
  }, true);

  // ./ofd serve answers from the files on disk: when a record changes, show the page again.
  if (["localhost", "127.0.0.1"].includes(location.hostname)) {
    let seen = null;
    const look = async () => {
      try {
        const info = await (await fetch(new URL("data/version.json", root), {cache: "no-store"})).json();
        if (!info.live) return;
        if (seen && info.version !== seen) return location.reload();
        seen = info.version;
      } catch (error) { /* the server stopped */ }
      setTimeout(look, 4000);
    };
    look();
  }
})();
