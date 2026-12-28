/* Zuschauen: nur aktiv mit ?action=observe. Die Oberflaeche bleibt wie im Spiel, statt der
   Zugknoepfe gibt es eine Auswahl des Volks und dessen Auswertung. */
(function () {
  if ($.getUrlVar("action") != "observe") return;
  document.body.classList.add("zuschauer");
  var leiste = document.createElement("div"), wahl = null, gebaut = "", mitte = null;
  leiste.id = "n_schau";
  leiste.innerHTML = '<label><small>Du schaust zu bei</small><select aria-label="Volk auswählen"></select></label><button>Auswerten</button><small id="n_schaurunde"></small>';
  document.getElementById("n_haupt").after(leiste);
  var s = leiste.querySelector("select");

  function gewaehlt() { return client.conn.playing ? client.conn.playing.playerno : null; }
  var namen = {};
  fetch("/app/voelker.json").then(function (r) { return r.json(); }).then(function (l) { l.forEach(function (v) { namen[v.r] = v.n; }); }).catch(function () {});
  function volk(p) { var n = nations[p.nation], w = n.plural || n.adjective; if (namen[n.rule_name]) return namen[n.rule_name]; if (namen[n.adjective]) return namen[n.adjective]; return typeof DE_NAMEN != "undefined" && DE_NAMEN[w] || w; }
  function auffrischen() {
    if (client_state() != C_S_RUNNING) return;
    var l = Object.values(players).filter(function (p) { return nations[p.nation] && p.is_alive && !/barbarian|pirate|animal/i.test(nations[p.nation].rule_name || nations[p.nation].adjective); });
    var h = l.map(function (p) { return '<option value="' + p.playerno + '"></option>'; }).join(""), t = l.map(function (p) { return volk(p) + " (" + p.name + ")"; });
    if (h + t != gebaut) { gebaut = h + t; s.innerHTML = h; t.forEach(function (x, i) { s.options[i].textContent = x; }); }
    var g = gewaehlt(); if (g == null) return; if (players[g] && client.conn.playing != players[g]) client.conn.playing = players[g]; if (document.activeElement != s) s.value = g;
    document.getElementById("n_schaurunde").textContent = "Runde " + game_info.turn;
    if (mitte != null && g == mitte) zentrieren(g);
  }
  function zentrieren(p) {
    var c = Object.values(cities).filter(function (c) { return c.owner == p; }).sort(function (a, b) { return b.size - a.size; })[0], u = Object.values(units).find(function (u) { return u.owner == p; }), t = c ? city_tile(c) : u ? index_to_tile(u.tile) : null;
    if (t) { mitte = null; center_tile_mapcanvas(t); }
  }
  s.onchange = function () { var p = players[+s.value]; if (!p) return; wahl = mitte = p.playerno; client.conn.playing = p; current_focus = []; s.blur(); auffrischen(); };
  leiste.querySelector("button").onclick = function () {
    var p = s.value, auf = function () { Statistik.volk(civserverport, p); };
    if (typeof Statistik != "undefined") auf(); else $.getScript("/app/statistik.js", auf);
  };
  /* Der Client wartet auf eine Begruessung, die dieser Server nicht schickt. Darum selbst um den
     Zuschauerplatz bitten. Man sieht dann die ganze Welt; wessen Werte oben stehen, waehlt nur
     dieser Browser, der Server und die Spieler merken davon nichts. */
  /* Hier ist die ganze Welt aufgedeckt, jedes Neuzeichnen ist teuer. Zweimal je Sekunde genuegt,
     beim Verschieben der Karte oefter. */
  var malt = update_map_canvas_full, zuletzt = 0, lage = "";
  update_map_canvas_full = function () {
    var jetzt = Date.now(), neu = mapview.gui_x0 + "/" + mapview.gui_y0 + "/" + mapview.width;
    if (jetzt - zuletzt < (neu != lage || mapview_slide.active ? 60 : 500)) return;
    malt(); lage = neu; zuletzt = Math.max(Date.now(), jetzt + (Date.now() - jetzt) * 2);
  };
  var versuche = 0;
  setInterval(function () {
    if (!client.conn || client.conn.id == null || client.conn.id < 0) return;
    if (!client.conn.observer) { if (versuche++ % 6 == 0 && versuche < 40) send_message("/observe"); return; }
    if (client.conn.playing || client_state() != C_S_RUNNING) return;
    var l = Object.values(players).filter(function (p) { return p.name && p.is_alive; }), p = players[wahl] || l.find(function (p) { return !p.flags.isSet(PLRF_AI); }) || l[0];
    if (p) { wahl = mitte = p.playerno; client.conn.playing = p; }
  }, 500);
  setInterval(function () { try { auffrischen(); } catch (e) { console.error(e); } }, 700);
})();
