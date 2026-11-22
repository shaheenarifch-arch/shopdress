/*!
 * ShopDress carousel (run by Chambelli). Drop-in product slider for blogs and websites.
 *
 * HOW TO ADD IT (paste where the carousel should appear):
 *   <div data-shopdress-carousel></div>
 *   <script src="https://shopdress.us/embed/carousel.js" async></script>
 *
 * Options (all optional, as attributes on the div):
 *   data-dept="women|intimates|men|kids|shoes|active|accessories"  show one department only
 *   data-count="12"                          how many products (default 12, max 30)
 *   data-title="Shop the Winter collection"  heading text
 *
 * It always shows the CURRENT season packet, so it switches by itself each season.
 * Clicks are tagged with utm_source=<this site> so traffic can be tracked per site.
 * Help: https://shopdress.us/help/faq.html
 */
(function () {
  var me = document.currentScript;
  var base = me && me.src ? me.src.replace(/\/embed\/carousel\.js.*$/, "") : "https://shopdress.us";
  var CSS = ":host{all:initial;display:block;font-family:system-ui,-apple-system,'Segoe UI',Roboto,Arial,sans-serif;color:#14213d;margin:24px 0}" +
    ".hd{display:flex;align-items:baseline;justify-content:space-between;gap:10px;margin-bottom:10px}" +
    ".hd h3{margin:0;font-size:20px}.hd a{color:#e63946;font-weight:700;text-decoration:none;font-size:14px;white-space:nowrap}" +
    ".by{font-size:12px;color:#5c6475;margin:-6px 0 10px}" +
    ".row{position:relative}.track{display:flex;gap:12px;overflow-x:auto;scroll-snap-type:x mandatory;scrollbar-width:none;padding-bottom:4px}.track::-webkit-scrollbar{display:none}" +
    ".c{flex:0 0 170px;scroll-snap-align:start;text-decoration:none;color:inherit}.im{aspect-ratio:3/4;border-radius:10px;overflow:hidden;background:#f4f5f8}" +
    ".im img{width:100%;height:100%;object-fit:cover;display:block}.n{font-size:13px;color:#5c6475;margin-top:6px;line-height:1.3;height:2.6em;overflow:hidden}" +
    ".p{font-weight:700;color:#e63946}.ar{position:absolute;top:38%;width:34px;height:34px;border-radius:50%;border:0;background:#fff;box-shadow:0 2px 8px rgba(0,0,0,.2);cursor:pointer;font-size:18px}" +
    ".l{left:-8px}.r{right:-8px}@media(max-width:600px){.ar{display:none}.c{flex-basis:140px}}";

  function esc(s) { return String(s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }

  function tag(url, season) {
    var src = (location.hostname || "embed").replace(/^www\./, "");
    return url + (url.indexOf("?") > -1 ? "&" : "?") + "utm_source=" + encodeURIComponent(src) + "&utm_medium=carousel&utm_campaign=" + encodeURIComponent(season.toLowerCase());
  }

  function render(el, feed) {
    var dept = el.getAttribute("data-dept");
    var n = Math.min(30, parseInt(el.getAttribute("data-count"), 10) || 12);
    var items = feed.items.filter(function (i) { return !dept || i.dept === dept; }).slice(0, n);
    if (!items.length) return;
    var title = el.getAttribute("data-title") || ("Shop the " + feed.season + " collection at ShopDress");
    var root = el.attachShadow ? el.attachShadow({ mode: "open" }) : el;
    root.innerHTML = "<style>" + CSS + "</style>" +
      '<div class="hd"><h3>' + esc(title) + '</h3><a href="' + esc(tag(feed.shop_url, feed.season)) + '" target="_blank" rel="noopener">See all →</a></div>' +
      '<p class="by">Off-price family fashion · ships from the US · free US shipping over $49</p>' +
      '<div class="row"><button class="ar l" aria-label="Previous">‹</button><div class="track">' +
      items.map(function (i) {
        return '<a class="c" href="' + esc(tag(i.url, feed.season)) + '" target="_blank" rel="noopener"><div class="im"><img loading="lazy" src="' + esc(i.image) + '" alt="' + esc(i.name) + '"></div>' +
          '<div class="n">' + esc(i.name) + '</div><div class="p">' + (i.from ? "From " : "") + "$" + Number(i.price).toFixed(2) + "</div></a>";
      }).join("") + '</div><button class="ar r" aria-label="Next">›</button></div>';
    var track = root.querySelector(".track");
    root.querySelector(".l").onclick = function () { track.scrollBy({ left: -track.clientWidth * 0.8, behavior: "smooth" }); };
    root.querySelector(".r").onclick = function () { track.scrollBy({ left: track.clientWidth * 0.8, behavior: "smooth" }); };
  }

  var els = document.querySelectorAll("[data-shopdress-carousel]");
  if (!els.length) return;
  fetch(base + "/embed/feed.json").then(function (r) { return r.json(); }).then(function (feed) {
    for (var i = 0; i < els.length; i++) if (!els[i].getAttribute("data-sd-done")) { els[i].setAttribute("data-sd-done", "1"); render(els[i], feed); }
  }).catch(function () { /* stay hidden if the feed can't load */ });
})();
