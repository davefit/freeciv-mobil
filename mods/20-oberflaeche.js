/* Neue Oberflaeche fuers Handy: ersetzt Reiter, Chatfenster und Dialoge des Originals.
   Das Spiel dahinter (Karte, Pakete, Regeln) bleibt unveraendert Freeciv-web.
   Klassische Ansicht: ?klassisch=1 an die Adresse haengen. */
(function () {
  if ($.getUrlVar("klassisch")) return;

  var $id = function (i) { return document.getElementById(i); };
  var esc = function (s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return "&#" + c.charCodeAt(0) + ";"; }); };
  var de = function (s) { s = String(s == null ? "" : s).replace(/^\?[^:]*:/, ""); return Object.prototype.hasOwnProperty.call(DE_NAMEN, s) ? DE_NAMEN[s] : s; };
  var me = function () { return client.conn.playing; };
  var mine = function (o) { return me() != null && o != null && o.owner == me().playerno; };
  var spielt = function () { return client_state() == C_S_RUNNING && me() != null; };
  var plus = function (n) { return (n > 0 ? "+" : "") + n; };

  // ------------------------------------------------------------- Grundgeruest
  document.documentElement.lang = "de";
  document.body.classList.add("neu");
  document.body.insertAdjacentHTML("beforeend",
    '<div id="n_ui" hidden>' +
    '<header id="n_top"><button id="n_gold" aria-label="Steuern"></button><button id="n_forsch"></button><button id="n_menu" aria-label="Menü"><svg viewBox="0 0 24 24"><path d="M4 7h16M4 12h16M4 17h16"/></svg></button></header>' +
    '<div id="n_toasts" aria-live="polite"></div>' +
    '<div id="n_zoom"><button aria-label="Vergrößern">+</button><button aria-label="Verkleinern">−</button></div>' +
    '<footer id="n_unten"><div id="n_info"></div><div id="n_akt"></div><div id="n_haupt"><button id="n_ende" aria-label="Runde beenden">Runde beenden</button><button id="n_weiter"></button></div></footer></div>' +
    '<div id="n_blatt" hidden><div class="n_schleier"></div><section role="dialog" aria-modal="true"><div class="n_kopf"><h2></h2><button aria-label="Schließen"><svg viewBox="0 0 24 24"><path d="M6 6l12 12M18 6L6 18"/></svg></button></div><div class="n_rumpf"></div></section></div>' +
    '<div id="n_laden"><h1>Freeciv</h1><p>Die Welt entsteht …</p><i></i></div>');

  var blattArt = null, blattDaten = null;
  function blatt(art, daten) { blattArt = art; blattDaten = daten; $id("n_blatt").hidden = false; zeichneBlatt(); $id("n_blatt").querySelector(".n_rumpf").scrollTop = 0; }
  function zu() { if (blattArt == "vertrag") cancel_meeting_req(blattDaten); blattArt = null; $id("n_blatt").hidden = true; malen(); }
  function zeichneBlatt() {
    if (!blattArt) return;
    var r = BLATT[blattArt](blattDaten); if (!r) return zu();
    var h = $id("n_blatt").querySelector("h2"), b = $id("n_blatt").querySelector(".n_rumpf"), y = b.scrollTop;
    h.textContent = r[0]; if (b.dataset.html !== r[1]) { b.innerHTML = r[1]; b.dataset.html = r[1]; b.scrollTop = y; }
  }
  $id("n_blatt").querySelector(".n_schleier").onclick = zu;
  $id("n_blatt").querySelector(".n_kopf button").onclick = zu;

  function bild(s, k) { if (!s) return '<span class="n_bild"></span>'; k = k || 1; return '<span class="n_bild"><span style="width:' + s.width + "px;height:" + s.height + "px;zoom:" + k + ";background:url(" + s["image-src"] + ") -" + s["tileset-x"] + "px -" + s["tileset-y"] + 'px"></span></span>'; }
  function balken(p) { return '<span class="n_balken"><i style="width:' + Math.max(0, Math.min(100, Math.round(p))) + '%"></i></span>'; }
  function runden(n) { return n >= FC_INFINITY || n > 999 || n < 0 ? "–" : n <= 1 ? "1 Runde" : n + " Runden"; }

  // ------------------------------------------------------------- Karte: tippen, schieben, zoomen
  var zoom = 1.15, finger = new Map(), start = null, spreiz = 0;
  try { zoom = parseFloat(localStorage.getItem("n_zoom")) || zoom; } catch (e) {}
  var groesse = setup_window_size;
  setup_window_size = function () {
    groesse();
    if (!mapview_canvas || renderer != RENDERER_2DCANVAS) return;
    var w = Math.round(innerWidth * zoom), h = Math.round(innerHeight * zoom);
    [mapview_canvas, buffer_canvas].forEach(function (c, i) { c.width = i ? Math.floor(w * 1.5) : w; c.height = i ? Math.floor(h * 1.5) : h; });
    mapview.width = mapview.store_width = w; mapview.height = mapview.store_height = h;
    mapview_canvas_ctx.font = buffer_canvas_ctx.font = canvas_text_font;
  };
  function zoomen(z, cx, cy) {
    z = Math.max(0.7, Math.min(2.6, z)); if (cx == null) { cx = innerWidth / 2; cy = innerHeight / 2; }
    mapview.gui_x0 += cx * (zoom - z); mapview.gui_y0 += cy * (zoom - z); zoom = z; setup_window_size();
    try { localStorage.setItem("n_zoom", z); } catch (e) {}
  }
  mapctrl_init_2d = function () {
    var c = $id("canvas"); c.style.touchAction = "none";
    c.addEventListener("pointerdown", function (e) { try { c.setPointerCapture(e.pointerId); } catch (x) {} finger.set(e.pointerId, [e.clientX, e.clientY]); if (finger.size == 1) start = { x: e.clientX, y: e.clientY, tipp: true }; else { start.tipp = false; spreiz = 0; } });
    c.addEventListener("pointermove", function (e) {
      if (!finger.has(e.pointerId) || !start) return; var alt = finger.get(e.pointerId); finger.set(e.pointerId, [e.clientX, e.clientY]);
      if (finger.size == 1) { if (start.tipp && Math.hypot(e.clientX - start.x, e.clientY - start.y) < 9) return; if (start.tipp) { start.tipp = false; alt = [start.x, start.y]; } mapview.gui_x0 -= (e.clientX - alt[0]) * zoom; mapview.gui_y0 -= (e.clientY - alt[1]) * zoom; }
      else if (finger.size == 2) { var p = Array.from(finger.values()), d = Math.hypot(p[0][0] - p[1][0], p[0][1] - p[1][1]); if (spreiz) zoomen(zoom * spreiz / d, (p[0][0] + p[1][0]) / 2, (p[0][1] + p[1][1]) / 2); spreiz = d; }
    });
    function los(e) { var war = finger.delete(e.pointerId); spreiz = 0; if (war && e.type == "pointerup" && !finger.size && start && start.tipp) tippen(canvas_pos_to_tile(e.clientX * zoom, e.clientY * zoom)); }
    c.addEventListener("pointerup", los); c.addEventListener("pointercancel", los);
    c.addEventListener("wheel", function (e) { e.preventDefault(); zoomen(zoom * (e.deltaY > 0 ? 1.1 : 0.9), e.clientX, e.clientY); }, { passive: false });
    window.addEventListener("contextmenu", function (e) { if (e.target == c) { e.preventDefault(); e.stopImmediatePropagation(); } }, true);
  };
  $id("n_zoom").onclick = function (e) { var b = e.target.closest("button"); if (b) zoomen(zoom * (b.textContent == "+" ? 0.8 : 1.25)); };
  window.addEventListener("resize", function () { if (mapview_canvas) setup_window_size(); });

  var ziel = null, zielModus = false, feld = null, stapel = null;
  function einheit() { var u = current_focus[0]; return u && units[u.id] && mine(u) ? units[u.id] : null; }
  function waehle(u) { ziel = null; zielModus = false; feld = null; clear_goto_tiles(); set_unit_focus_and_redraw(u); malen(); }
  function tippen(t) {
    if (!t || !spielt()) return; var u = einheit(), da = (tile_units(t) || []).filter(mine), stadt = tile_city(t);
    if (action_tgt_sel_active && u) { request_unit_act_sel_vs(t); action_tgt_sel_active = false; return malen(); }
    if (zielModus && u && t.index != u.tile) return planen(u, t);
    if (ziel && ziel.t == t) return ziehen();
    if (stadt && mine(stadt)) { ziel = null; clear_goto_tiles(); return blatt("stadt", stadt.id); }
    if (da.length) { if (u && u.tile == t.index && da.length > 1) { var k = da.findIndex(function (o) { return o.id == u.id; }); return waehle(da[(k + 1) % da.length]); } if (u && u.tile == t.index) { set_unit_focus_and_redraw(null); feld = t; return malen(); } return waehle(da[0]); }
    if (u) return planen(u, t);
    feld = t; malen();
  }
  function planen(u, t) {
    clear_goto_tiles(); goto_request_map = {}; goto_turns_request_map = {}; ziel = { t: t, u: u.id, weg: null }; zielModus = false; feld = null; var st = tile_city(t); if (nachbar(index_to_tile(u.tile), t) && ((st && !mine(st)) || (tile_units(t) || []).some(function (o) { return !mine(o); }))) { ziel.weg = { nah: true }; return malen(); } request_goto_path(u.id, t.x, t.y); malen();
    var z = ziel; setTimeout(function () { if (ziel == z && !z.weg) { ziel = null; feld = t; meldung("Dorthin führt kein Weg", "warn"); malen(); } }, 2500);
  }
  var weg = update_goto_path;
  update_goto_path = function (p) { if (p === true) return; weg(p); if (ziel && ziel.u == p.unit_id && ziel.t.index == p.dest) { ziel.weg = p; malen(); } };
  packet_hand_table[packet_web_goto_path_req + 1] = function (p) { update_goto_path(p); };
  function nachbar(a, b) { for (var d = 0; d < 8; d++) if (mapstep(a, d) == b) return true; return false; }
  function ziehen() {
    if (!ziel || !ziel.weg) return; var u = units[ziel.u], t = ziel.t, nah = ziel.weg.nah; ziel = null; if (!u) return malen();
    if (nah) { current_focus = [u]; request_unit_act_sel_vs(t); return malen(); }
    current_focus = [u]; goto_active = true; goto_last_order = ORDER_LAST; goto_last_action = ACTION_COUNT; do_map_click(t, SELECT_POPUP, false); goto_active = false; malen();
  }

  // ------------------------------------------------------------- Befehle
  function an(i) { var e = $id("order_" + i); return e && e.style.display != "none"; }
  var BEF = [
    ["build_city", "Stadt gründen", "build_city_default", function () { request_unit_build_city(); }],
    ["auto_workers", "Automatisch", "auto_workers_default", function () { key_unit_auto_work(); }],
    ["explore", "Erkunden", "auto_explore_default", function () { key_unit_auto_explore(); }],
    ["fortify", "Befestigen", "fortify_default", function () { key_unit_fortify(); }],
    ["road", "Straße", "road_default", function () { key_unit_road(); }],
    ["railroad", "Eisenbahn", "railroad_default", function () { key_unit_road(); }],
    ["maglev", "Magnetbahn", "railroad_default", function () { key_unit_road(); }],
    ["irrigate", "Bewässern", "irrigate_default", function () { key_unit_irrigate(); }],
    ["build_farmland", "Ackerland", "irrigate_default", function () { key_unit_irrigate(); }],
    ["mine", "Mine", "mine_default", function () { key_unit_mine(); }],
    ["forest_remove", "Roden", "forest_remove_default", function () { key_unit_cultivate(); }],
    ["forest_add", "Aufforsten", "forest_add_default", function () { key_unit_plant(); }],
    ["transform", "Umwandeln", "transform_default", function () { key_unit_transform(); }],
    ["clean", "Säubern", "clean", function () { key_unit_clean(); }],
    ["sentry", "Wache", "sentry_default", function () { key_unit_sentry(); }],
    ["change_homecity", "Heimatstadt", "rehome_default", function () { key_unit_homecity(); }],
    ["pillage", "Plündern", "pillage", function () { key_unit_pillage(); }],
    ["paradrop", "Absprung", "paradrop", function () { key_unit_paradrop(); }],
    ["nuke", "Zünden", "nuke", function () { key_unit_nuke(); }]
  ];
  var MEHR = [
    ["n_goto", "Gehe zu", "goto_default", function () { zielModus = !zielModus; ziel = null; clear_goto_tiles(); }],
    ["n_warten", "Überspringen", "sentry_default", function () { key_unit_noorders(); }],
    ["n_ziel", "Aktion …", "goto_default", function () { action_tgt_sel_active = true; meldung("Tippe auf das Zielfeld"); }],
    ["n_weg", "Auflösen", "disband_default", function () { blatt("frage", { t: "Einheit auflösen?", x: "Die Einheit verschwindet endgültig.", j: "Auflösen", f: function () { key_unit_disband(); } }); }]
  ];
  function befehle(u) {
    var n = unit_type(u).rule_name || unit_type(u).name, l = BEF.filter(function (b) { return an(b[0]) && !(b[0] == "fortify" && /Explorer|Settlers|Workers|Migrants/.test(n)) && !(b[0] == "explore" && /Settlers|Workers|Engineers|Migrants|Caravan/.test(n)); });
    if (tile_city(index_to_tile(u.tile))) l = l.filter(function (b) { return b[0] != "build_city" || !/Settlers/.test(n) ? true : false; });
    var ob = unit_types[unit_type(u).obsoleted_by], q = tile_city(index_to_tile(u.tile)); if (ob && q && can_player_build_unit_direct(me(), ob)) l.unshift(["n_up", "Aufrüsten", "fortify_default", function () { key_unit_upgrade(); }]);
    return l.slice(0, 3).concat([MEHR[0], MEHR[1]], l.slice(3), MEHR.slice(2));
  }
  var aktuell = [];
  $id("n_akt").onclick = function (e) { var b = e.target.closest("button"); if (!b) return; var a = aktuell.find(function (x) { return x[0] == b.dataset.b; }); if (a) { a[3](); malen(); setTimeout(malen, 300); setTimeout(malen, 900); } };

  function wartend() { return Object.values(units).filter(function (u) { return mine(u) && u.movesleft > 0 && !u.done_moving && !u.transported && u.ssa_controller == SSA_NONE && u.activity == ACTIVITY_IDLE && !unit_has_goto(u); }); }
  var gesendet = 0;
  function runde() { if (gesendet == game_info.turn) return; gesendet = game_info.turn; ziel = null; clear_goto_tiles(); send_end_turn(); malen(); }
  function forschtNicht() { return me().researching == null || me().researching == 0 || !techs[me().researching]; }
  function naechste() {
    if (ziel && ziel.weg) return ziehen(); if (forschtNicht()) return blatt("forschung"); var w = wartend(); if (!w.length) return runde();
    var u = einheit(), k = u ? w.findIndex(function (o) { return o.id == u.id; }) : -1; waehle(w[(k + 1) % w.length]);
  }
  $id("n_weiter").onclick = naechste; $id("n_ende").onclick = runde;
  // Stadt sofort mit dem vorgeschlagenen Namen gruenden, umbenennen geht im Stadtblatt
  city_name_dialog = function (name, unit) { var u = game_find_unit_by_number(unit); if (u) request_unit_do_action(ACTION_FOUND_CITY, unit, u.tile, 0, encodeURIComponent(name)); act_sel_queue_done(unit); };

  // ------------------------------------------------------------- Anzeige
  var geplant = false;
  function malen() { if (geplant) return; geplant = true; requestAnimationFrame(function () { geplant = false; try { zeichnen(); } catch (e) { console.error(e); } }); }
  function setze(i, h) { var e = $id(i); if (e.dataset.html !== h) { e.innerHTML = h; e.dataset.html = h; } }
  function terrainText(t) { var x = tile_terrain(t); if (!x) return "Unbekannt"; var s = de(x.name); [["EXTRA_RIVER", "Fluss"], ["EXTRA_ROAD", "Straße"], ["EXTRA_RAIL", "Bahn"], ["EXTRA_MINE", "Mine"], ["EXTRA_IRRIGATION", "bewässert"], ["EXTRA_HUT", "Dorf"]].forEach(function (z) { if (typeof window[z[0]] != "undefined" && tile_has_extra(t, window[z[0]])) s += ", " + z[1]; }); if (t.resource != null && extras[t.resource]) s += ", " + de(extras[t.resource].name); return s; }
  var besiegt = false;
  function zeichnen() {
    if (!spielt()) return; $id("n_ui").hidden = false; $id("n_laden").hidden = true;
    var p = me(), f = techs[p.researching], bis = p.researching_cost || 0, ha = p.bulbs_researched || 0, cb = get_current_bulbs_output(), pro = cb.self_bulbs - cb.self_upkeep;
    setze("n_gold", '<b>' + p.gold + '</b><small>Gold ' + plus(p.expected_income || 0) + "</small>");
    setze("n_forsch", forschtNicht() ? "<b>Forschung wählen</b><small>" + esc(jahr()) + "</small>" : "<b>" + esc(de(f.name)) + "</b>" + balken(bis ? ha / bis * 100 : 0) + "<small>" + (pro > 0 && bis ? "noch " + runden(Math.ceil((bis - ha) / pro)) : "ruht") + ", " + esc(jahr()) + "</small>");
    var u = einheit(), info = "", akt = ""; aktuell = [];
    if (ziel && (!u || u.id != ziel.u)) { ziel = null; clear_goto_tiles(); }
    if (u) {
      var T = unit_type(u), n = (tile_units(index_to_tile(u.tile)) || []).filter(mine).length;
      info = bild(get_unit_image_sprite(u)) + "<div><b>" + esc(de(T.name)) + (u.veteran ? " ★" : "") + "</b><span>" + (ziel ? "Ziel: " + esc(terrainText(ziel.t)) : zielModus ? "Tippe auf das Ziel" : "Züge " + esc(String(get_unit_moves_left(u)).replace(/^Moves:/, "")) + ", Angriff " + T.attack_strength + ", Abwehr " + T.defense_strength) + "</span>" + balken(u.hp / T.hp * 100) + "</div>" + (n > 1 ? '<em>' + n + " hier</em>" : "");
      if (!ziel) { aktuell = befehle(u); akt = aktuell.map(function (b) { return '<button data-b="' + b[0] + '"' + (b[0] == "n_goto" && zielModus ? ' class="an"' : "") + '><img alt="" src="/images/orders/' + b[2] + '.png">' + b[1] + "</button>"; }).join(""); }
    } else if (feld) {
      var fu = (tile_units(feld) || [])[0], st = tile_city(feld), wem = st ? st.owner : fu ? fu.owner : feld.owner, pl = players[wem];
      info = (fu ? bild(get_unit_image_sprite(fu)) : "") + "<div><b>" + esc(st ? st.name + " (" + st.size + ")" : fu ? de(unit_type(fu).name) : terrainText(feld)) + "</b><span>" + esc((pl ? de(nations[pl.nation].plural || nations[pl.nation].adjective) + ", " : "") + terrainText(feld)) + "</span></div>";
    }
    setze("n_info", info); $id("n_info").hidden = !info; setze("n_akt", akt); $id("n_akt").hidden = !akt;
    var w = wartend(), b = $id("n_weiter"), warte = gesendet == game_info.turn, art = warte ? "warte" : ziel ? "zug" : forschtNicht() ? "forsch" : w.length ? "einheit" : "ende";
    b.className = art; b.disabled = warte || !!(ziel && !ziel.weg);
    b.textContent = { warte: "Die anderen ziehen …", zug: ziel && ziel.weg && ziel.weg.nah ? "Angreifen oder handeln" : ziel && ziel.weg ? "Hierher ziehen (" + runden(ziel.weg.turns + 1) + ")" : "Weg wird gesucht …", forsch: "Forschung wählen", einheit: w.length == 1 ? "Letzte freie Einheit" : "Nächste Einheit (" + w.length + ")", ende: "Runde beenden" }[art];
    if (!p.is_alive) { b.className = "warte"; b.disabled = true; b.textContent = "Runde " + game_info.turn + ": Die anderen spielen zu Ende …"; }
    if (!p.is_alive && !besiegt) { besiegt = true; blatt("text", { t: "Dein Volk ist besiegt", x: "Du hast deinen Herrscher oder dein ganzes Reich verloren. Die anderen Völker spielen die Partie jetzt ohne dich zu Ende. Danach siehst du den Endstand. Unter Menü, Statistik kannst du zusehen." }); }
    $id("n_ende").hidden = art == "ende" || warte || !p.is_alive; $id("n_ende").innerHTML = ziel ? "Abbrechen" : "Runde beenden";
    zeichneBlatt();
  }
  $id("n_ende").onclick = function () { if (ziel) { ziel = null; clear_goto_tiles(); malen(); } else runde(); };
  function jahr() { return Math.abs(game_info.year) + (game_info.year < 0 ? " v. Chr." : " n. Chr."); }

  // ------------------------------------------------------------- Meldungen
  var log = [], MUSTER = [
    [/^Your attacking (.+?) failed against the (.+?)!.*/, "Angriff gescheitert: $1 verliert gegen $2"], [/^Your attacking (.+?) succeeded against the (.+?)!.*/, "Sieg: $1 schlägt $2"], [/^Your (.+?) lost to an attack by the (.+?)[.!].*/, "Verlust: $1 fällt gegen $2"], [/^Your (.+?) survived the pathetic attack from the (.+?)[.!].*/, "$1 wehrt $2 ab"],
    [/^You have founded (.+?)\.?$/, "$1 gegründet"], [/^(?:Learned|You acquire|You discover) (.+?)\./, "Entdeckt: $1"], [/^Game saved/, "Spiel gespeichert"],
    [/^(.+) is finished building (.+?)\.$/, "$1: $2 fertig"], [/^(.+) is (?:now )?building (.+?)\.$/, ""], [/^(.+) grows to size (\d+)/, "$1 wächst auf Größe $2"], [/^(.+) (?:may soon grow|will grow).*/, ""],
    [/^You found (\d+) gold\.?/, "$1 Gold gefunden"], [/^Civil disorder in (.+?)[.!].*/, "Unruhen in $1"], [/^Order is restored in (.+?)\.$/, "Ordnung in $1 wiederhergestellt"], [/^Famine (?:feared )?in (.+?)[.,].*/, "Hungersnot in $1"],
    [/^Your (.+?) (?:survived|was killed|lost to|died|killed|were killed).*/, null], [/^Researching (.+?)\./, "Forschung: $1"], [/^You found a band of friendly mercenaries.*/, "Söldner schließen sich dir an"], [/^You found (.+) in ancient scrolls.*/, "Alte Schriften: $1"],
    [/^You have unleashed a horde of barbarians.*/, "Barbaren überfallen dich"], [/^(?:Beginning turn|Year:|Turn change|Game:|You are logged in|Anyone can|Lost connection|Welcome|Your nation is|The (?:game|server)).*/, ""], [/^Can.t do .*this close to a city.*/, "Zu nah an einer anderen Stadt"], [/^Friendly nomads.*/, "Nomaden schließen sich dir an"]
  ];
  /* Aus den Vorlagen mit %s und %d werden Suchmuster, laengste zuerst. */
  var VORLAGEN = null, FELD = /%(?:(\d+)\$)?[-+0-9.]*l*([a-zA-Z%])/g;
  function vorlage(x) {
    if (!VORLAGEN) VORLAGEN = DE_MELDUNGEN.map(function (v) { var r = "", o = 0, m; FELD.lastIndex = 0; while ((m = FELD.exec(v[0]))) { r += v[0].slice(o, m.index).replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + (m[2] == "%" ? "%" : /[du]/.test(m[2]) ? "([-+]?\\d+)" : "(.+?)"); o = FELD.lastIndex; } r += v[0].slice(o).replace(/[.*+?^${}()|[\]\\]/g, "\\$&"); return { r: r, d: v[1], n: v[0].replace(FELD, "").length }; }).sort(function (a, b) { return b.n - a.n; });
    for (var i = 0; i < VORLAGEN.length; i++) { var v = VORLAGEN[i]; if (typeof v.r == "string") try { v.r = new RegExp("^" + v.r + "$"); } catch (e) { v.r = /$^/; } var m = v.r.exec(x); if (m) { var k = 0; return v.d.replace(FELD, function (_, nr, art) { return art == "%" ? "%" : de(m[nr ? +nr : ++k]); }); } }
    return null;
  }
  function uebersetze(x) {
    x = x.replace(/\s*\[id:[^\]]*\]/g, "").replace(/\b(?:green|veteran|hardened|elite) (?=[A-Z])/g, "").replace(/\s+/g, " ");
    for (var i = 0; i < MUSTER.length; i++) { var m = MUSTER[i][0].exec(x); if (!m) continue; if (MUSTER[i][1] === null) break; return MUSTER[i][1].replace(/\$(\d)/g, function (_, k) { return de(m[k]); }); }
    var v = vorlage(x); if (v) return v;
    return x.replace(/\b[A-Z][a-z]+(?: [A-Z][a-z]+)*\b/g, function (w) { return Object.prototype.hasOwnProperty.call(DE_NAMEN, w) ? DE_NAMEN[w] : w; });
  }
  function meldung(text, art, tile) {
    log.unshift({ x: text, t: game_info ? game_info.turn : 0, tile: tile }); if (log.length > 80) log.pop();
    var d = document.createElement("button"); d.textContent = text; if (art) d.className = art; d.onclick = function () { d.remove(); if (tile != null && tiles[tile]) { center_tile_mapcanvas(tiles[tile]); } };
    var box = $id("n_toasts"); box.prepend(d); while (box.children.length > 3) box.lastChild.remove(); setTimeout(function () { d.remove(); }, 5000);
  }
  var chat = add_chatbox_text;
  add_chatbox_text = function (p) {
    chat(p); if (client_state() != C_S_RUNNING || p.message == null) return; var x = new DOMParser().parseFromString(p.message, "text/html").body.textContent.trim(), t = uebersetze(x); if (!t) return;
    var e = p.event, still = [E_TURN_BELL, E_CONNECTION, E_SETTING, E_CHAT_MSG, E_BEGINNER_HELP, E_NEXT_YEAR, E_LOG_ERROR, E_AI_DEBUG].indexOf(e) >= 0 || /^>|^\//.test(x);
    if (still) return void log.unshift({ x: t, t: game_info.turn, tile: p.tile });
    meldung(t, /\b(?:failed|lost|destroy\w*|captured?|killed|disorder|famine|war|barbarians?|died|pillaged?|can't|cannot|not)\b/i.test(x) ? "warn" : "", p.tile);
  };
  show_tech_gained_dialog = function (id) { malen(); if (forschtNicht()) setTimeout(function () { if (forschtNicht()) blatt("forschung"); }, 900); };
  /* Klappt der Start nicht, nie stumm haengen bleiben. */
  function startFehler(x) { var l = $id("n_laden"); if (l.hidden || $id("n_zurueck")) return; l.querySelector("p").textContent = x; l.querySelector("i").remove(); l.insertAdjacentHTML("beforeend", '<button id="n_nochmal">Noch einmal versuchen</button><button id="n_zurueck">Zur Startseite</button>'); $id("n_nochmal").onclick = function () { $(window).unbind("beforeunload"); location.reload(); }; $id("n_zurueck").onclick = function () { $(window).unbind("beforeunload"); location.href = "/"; }; }
  setTimeout(function () { startFehler("Das dauert ungewöhnlich lange."); }, 75000);
  show_dialog_message = function (t, x) { if (!$id("n_laden").hidden) return startFehler("Die Partie konnte nicht gestartet werden."); blatt("text", { t: de(t), x: new DOMParser().parseFromString(String(x).replace(/<br>/g, "\n"), "text/html").body.textContent }); };
  function zeigeStatistik(endstand) { if (typeof Statistik != "undefined") return Statistik.zeige(civserverport, endstand); $.getScript("/app/statistik.js", function () { Statistik.zeige(civserverport, endstand); }); }
  show_endgame_dialog = function () {
    var punkte = {}; endgame_player_info.forEach(function (e) { punkte[e.player_id] = e.score; }); setTimeout(function () { zeigeStatistik(punkte); }, 300);
    var l = endgame_player_info.slice().sort(function (a, b) { return b.score - a.score; });
    $id("n_laden").hidden = true; $id("n_ui").hidden = false; $id("n_ende").hidden = true; var b = $id("n_weiter"); b.className = "warte"; b.disabled = true; b.textContent = "Die Partie ist zu Ende";
    blatt("text", { t: "Endstand", x: l.map(function (e, i) { var p = players[e.player_id]; return (i + 1) + ". " + de(nations[p.nation].plural || nations[p.nation].adjective) + (mine({ owner: e.player_id }) ? " (du)" : "") + ": " + e.score + " Punkte"; }).join("\n") });
  };
  show_new_game_message = function () { clear_chatbox(); };
  show_city_dialog = function (c) { if (c && mine(c)) { blatt("stadt", c.id); } };
  show_tax_rates_dialog = function () { blatt("steuern"); };

  // Verhandlungen als Blatt
  var ja = {};
  create_diplomacy_dialog = function (p) { ja = {}; blatt("vertrag", p.playerno); };
  cleanup_diplomacy_dialog = function (id) { if (blattArt == "vertrag" && blattDaten == id) { blattArt = null; $id("n_blatt").hidden = true; malen(); } };
  show_diplomacy_clauses = function () { malen(); };
  accept_treaty = function (id, ich, er) { ja = { ich: ich, er: er }; malen(); };
  client_diplomacy_clause_string = function (_, g, t, v) {
    var w = g == me().playerno ? "Du gibst" : "Du bekommst";
    return { 0: w + ": " + (techs[v] ? de(techs[v].name) : ""), 1: w + ": " + v + " Gold", 2: w + ": Weltkarte", 3: w + ": Seekarte", 4: w + ": " + (cities[v] ? cities[v].name : "eine Stadt"), 5: "Feuerpause", 6: "Frieden", 7: "Bündnis", 8: w + ": gemeinsame Sicht", 9: w + ": Botschaft", 10: w + ": gemeinsame Felder" }[t] || "";
  };

  // ------------------------------------------------------------- Blaetter
  var reiter = "u", steuer = null;
  function posten(c, k, v) {
    var o = k == VUT_UTYPE ? unit_types[v] : improvements[v], z = city_turns_to_build(c, o, true), nutz = k == VUT_UTYPE ? "Angriff " + o.attack_strength + ", Abwehr " + o.defense_strength + ", Züge " + Math.floor(o.move_rate / SINGLE_MOVE) : o.genus === 0 ? "Weltwunder" : o.genus === 1 ? "Kleines Wunder" : "Gebäude", geld = o.name == "Coinage";
    return '<div class="n_zeile"><button data-tu="bau" data-k="' + k + '" data-v="' + v + '">' + bild(k == VUT_UTYPE ? get_unit_type_image_sprite(o) : get_improvement_image_sprite(o)) + "<span><b>" + esc(de(o.name)) + "</b><small>" + (geld ? "Produktion wird zu Gold" : nutz) + "</small></span><em>" + (geld ? "" : runden(z)) + '</em></button><button data-tu="dazu" data-k="' + k + '" data-v="' + v + '" aria-label="In die Warteschlange">+</button></div>';
  }
  var BLATT = {
    stadt: function (id) {
      var c = cities[id]; if (!c || !mine(c)) return null; var s = c.surplus || [], prod = c.prod || [], typ = get_city_production_type_sprite(c), kost = typ ? universal_build_shield_cost(c, typ.type) : 0, geld = typ && typ.type.name == "Coinage", kann = !geld && !c.did_buy && c.buy_cost > 0 && c.buy_cost <= me().gold && c.turn_founded != game_info.turn;
      var g = c.granary_turns, wachs = g == 0 ? "wächst nicht" : g > 1000000 ? "wächst nicht" : g < 0 ? "hungert" : "wächst in " + runden(g), u = [], b = [];
      Object.keys(unit_types).forEach(function (k) { if (can_city_build_unit_now(c, +k) && !/Leader/.test(unit_types[k].name)) u.push(+k); }); Object.keys(improvements).forEach(function (k) { if (can_city_build_improvement_now(c, +k)) b.push(+k); });
      var ge = Object.keys(improvements).filter(function (k) { return c.improvements && c.improvements.isSet(+k); }), da = (tile_units(city_tile(c)) || []).filter(mine);
      return [c.name + ", Größe " + c.size,
        '<div class="n_werte"><div><b>' + plus(s[O_FOOD] || 0) + "</b><small>Nahrung</small></div><div><b>" + plus(s[O_SHIELD] || 0) + "</b><small>Produktion</small></div><div><b>" + (prod[O_GOLD] || 0) + "</b><small>Gold</small></div><div><b>" + (prod[O_SCIENCE] || 0) + "</b><small>Forschung</small></div></div>" +
        '<p class="n_leise">' + wachs + (c.unhappy || city_unhappy(c) ? ". Die Bürger sind unruhig: Baue einen Tempel oder erhöhe den Luxus." : "") + "</p>" +
        '<div class="n_bau">' + (typ ? bild(typ.sprite) : "") + "<div><small>Im Bau</small><b>" + esc(typ ? de(typ.type.name) : "Nichts") + "</b>" + (geld ? "" : balken(kost ? c.shield_stock / kost * 100 : 0) + "<small>" + c.shield_stock + " von " + kost + ", " + runden(get_city_production_time(c)) + "</small>") + "</div>" + (geld ? "" : '<button data-tu="kauf"' + (kann ? "" : " disabled") + ">Kaufen<small>" + (c.buy_cost || 0) + " Gold</small></button>") + "</div>" +
        (c.worklist && c.worklist.length ? '<p class="n_schl">Danach: ' + c.worklist.map(function (w, i) { var o = w.kind == VUT_UTYPE ? unit_types[w.value] : improvements[w.value]; return '<button data-tu="raus" data-v="' + i + '">' + esc(de(o.name)) + " ×</button>"; }).join(" ") + "</p>" : "") +
        '<div class="n_reiter"><button data-tu="rt" data-v="u" aria-pressed="' + (reiter == "u") + '">Einheiten</button><button data-tu="rt" data-v="b" aria-pressed="' + (reiter == "b") + '">Gebäude</button><button data-tu="rt" data-v="s" aria-pressed="' + (reiter == "s") + '">Stadt</button></div>' +
        (reiter == "u" ? u.map(function (k) { return posten(c, VUT_UTYPE, k); }).join("") : reiter == "b" ? b.map(function (k) { return posten(c, VUT_IMPROVEMENT, k); }).join("") :
          "<h3>Einheiten in der Stadt</h3>" + (da.map(function (o) { return '<button class="n_reihe" data-tu="einheit" data-v="' + o.id + '">' + bild(get_unit_image_sprite(o)) + "<span><b>" + esc(de(unit_type(o).name)) + "</b></span><em>Auswählen</em></button>"; }).join("") || "<p>Keine. Eine Wache wäre gut.</p>") +
          "<h3>Gebäude</h3><p>" + (ge.map(function (k) { return esc(de(improvements[k].name)); }).join(", ") || "Noch keine") + "</p>" +
          '<h3>Name</h3><div class="n_name"><input id="n_stadtname" maxlength="30" value="' + esc(c.name) + '"><button data-tu="name">Umbenennen</button></div>')];
    },
    forschung: function () {
      var p = me(), l = Object.values(techs).filter(function (t) { return player_invention_state(p, t.id) == TECH_PREREQS_KNOWN; }).sort(function (a, b) { return a.cost - b.cost; }), fern = Object.values(techs).filter(function (t) { return t.id && player_invention_state(p, t.id) == TECH_UNKNOWN && reqtree[t.id]; }).sort(function (a, b) { return de(a.name).localeCompare(de(b.name)); });
      return ["Forschung", l.map(function (t) {
        var neu = Object.values(unit_types).concat(Object.values(improvements)).filter(function (o) { return o.tech_requirement == t.id || (o.build_reqs || o.reqs || []).some(function (r) { return r.kind == VUT_ADVANCE && r.value == t.id && r.present; }); }).map(function (o) { return de(o.name); }).join(", "), an = p.researching == t.id;
        return '<button class="n_reihe' + (an ? " an" : "") + '" data-tu="forsch" data-v="' + t.id + '"><span><b>' + esc(de(t.name)) + "</b><small>" + esc(neu || "Grundlage für Weiteres") + "</small></span><em>" + (an ? "läuft" : Math.floor(t.cost) + " Punkte") + "</em></button>"; }).join("") +
        '<h3>Fernziel</h3><p class="n_leise">Alles Nötige bis dahin wird nacheinander erforscht.</p><select id="n_fern"><option value="">Kein Fernziel</option>' + fern.map(function (t) { return '<option value="' + t.id + '"' + (p.tech_goal == t.id ? " selected" : "") + ">" + esc(de(t.name)) + "</option>"; }).join("") + "</select>"];
    },
    menu: function () {
      var c = Object.values(cities).filter(mine);
      return [de(nations[me().nation].plural || nations[me().nation].adjective), "<h3>Städte</h3>" + (c.map(function (o) { var t = get_city_production_type(o); return '<button class="n_reihe" data-tu="zustadt" data-v="' + o.id + '"><span><b>' + esc(o.name) + "</b><small>Größe " + o.size + ", baut " + esc(t ? de(t.name) : "nichts") + "</small></span><em>" + runden(get_city_production_time(o)) + "</em></button>"; }).join("") || "<p>Noch keine. Wähle einen Siedler und tippe auf „Stadt gründen“.</p>") +
        '<h3>Reich</h3><div class="n_gitter"><button data-tu="blatt" data-v="steuern">Steuern</button><button data-tu="blatt" data-v="regierung">Regierung</button><button data-tu="blatt" data-v="voelker">Völker</button><button data-tu="blatt" data-v="log">Meldungen</button><button data-tu="statistik">Statistik</button><button data-tu="speichern">Speichern</button><button data-tu="klassisch">Klassische Ansicht</button><button data-tu="blatt" data-v="start">Hilfe</button><button data-tu="heim">Hauptmenü</button></div>'];
    },
    steuern: function () {
      var p = me(), max = government_max_rate(p.government); if (!steuer) steuer = { tax: p.tax, luxury: p.luxury, science: p.science };
      return ["Steuern", '<p class="n_leise">Zusammen 100 %, höchstens ' + max + " % je Bereich.</p>" + [["tax", "Gold"], ["science", "Forschung"], ["luxury", "Luxus"]].map(function (z) { return '<div class="n_satz"><b>' + z[1] + '</b><button data-tu="satz" data-k="' + z[0] + '" data-v="-10" aria-label="' + z[1] + ' senken">−</button><strong>' + steuer[z[0]] + ' %</strong><button data-tu="satz" data-k="' + z[0] + '" data-v="10" aria-label="' + z[1] + ' erhöhen">+</button></div>'; }).join("") + '<button class="n_gross" data-tu="steuerok">Übernehmen</button>'];
    },
    regierung: function () {
      var p = me(); return ["Regierung", '<p class="n_leise">Ein Wechsel bringt einige Runden Anarchie.</p>' + Object.values(governments).filter(function (g) { return g.id == p.government || g.id && can_player_get_gov(g.id); }).map(function (g) { return '<button class="n_reihe' + (g.id == p.government ? " an" : "") + '" data-tu="regierung" data-v="' + g.id + '"><span><b>' + esc(de(g.name)) + "</b></span><em>" + (g.id == p.government ? "aktiv" : "Wechseln") + "</em></button>"; }).join("")];
    },
    voelker: function () {
      var Z = ["Waffenstillstand", "Krieg", "Feuerpause", "Frieden", "Bündnis", "Kein Kontakt", "Team"];
      return ["Völker", Object.values(players).filter(function (p) { return p.playerno != me().playerno && p.is_alive && nations[p.nation] && !/animal|barbar|pirate/i.test(nations[p.nation].rule_name || nations[p.nation].adjective); }).map(function (p) { var d = me().diplstates ? me().diplstates[p.playerno] : null, z = d ? d.state : 5; return '<div class="n_volk"><span><b>' + esc(de(nations[p.nation].plural || nations[p.nation].adjective)) + "</b><small>" + esc(p.name) + ", " + Z[z] + (p.score > 0 ? ", " + p.score + " Punkte" : "") + "</small></span>" + (z == 5 ? "" : '<button data-tu="treffen" data-v="' + p.playerno + '">Verhandeln</button>' + (z != 1 ? '<button data-tu="kuendigen" data-v="' + p.playerno + '">Vertrag kündigen</button>' : "")) + "</div>"; }).join("") || "<p>Noch niemanden getroffen.</p>"];
    },
    vertrag: function (id) {
      var p = players[id]; if (!p) return null; var l = diplomacy_clause_map[id] || [], k = function (t, g, v, x) { return '<button data-tu="klausel" data-t="' + t + '" data-g="' + g + '" data-v="' + v + '">' + x + "</button>"; }, ich = me().playerno;
      return ["Verhandlung: " + de(nations[p.nation].plural || nations[p.nation].adjective), "<h3>Vertrag</h3>" + (l.map(function (c, i) { return '<button class="n_reihe" data-tu="klauselweg" data-v="' + i + '"><span><b>' + esc(client_diplomacy_clause_string(id, c.giver, c.type, c.value)) + "</b></span><em>Streichen</em></button>"; }).join("") || "<p>Noch leer. Wähle unten einen Vorschlag.</p>") +
        '<p class="n_leise">' + esc(p.name) + (ja.er ? " stimmt zu." : " hat noch nicht zugestimmt.") + (ja.ich ? " Du stimmst zu." : "") + "</p>" + (l.length ? '<button class="n_gross" data-tu="annehmen">' + (ja.ich ? "Zustimmung zurückziehen" : "Zustimmen") + "</button>" : "") +
        '<h3>Vorschlagen</h3><div class="n_gitter">' + k(5, ich, 0, "Feuerpause") + k(6, ich, 0, "Frieden") + k(7, ich, 0, "Bündnis") + '<button data-tu="botschaft">Botschaften tauschen</button>' + k(1, ich, 50, "50 Gold bieten") + k(1, id, 50, "50 Gold verlangen") + "</div>" + '<button class="n_reihe" data-tu="abbruch" style="margin-top:12px"><span>Gespräch beenden</span></button>'];
    },
    log: function () { return ["Meldungen", log.map(function (l, i) { return '<button class="n_reihe" data-tu="logziel" data-v="' + i + '"><span><small>Runde ' + l.t + "</small>" + esc(l.x) + "</span></button>"; }).join("") || "<p>Noch nichts passiert.</p>"]; },
    start: function () { return ["So geht es los", '<ol class="n_hilfe"><li><b>Stadt gründen.</b> Wähle einen Siedler und tippe auf „Stadt gründen“. Am besten gleich in der ersten Runde.</li><li><b>Umschauen.</b> Schick den Entdecker los: „Erkunden“ macht das von allein.</li><li><b>Bautrupps arbeiten lassen.</b> „Automatisch“ genügt für den Anfang.</li><li><b>Dem großen Knopf folgen.</b> Er zeigt immer, was als Nächstes ansteht.</li></ol><button class="n_gross" data-tu="los">Los geht es</button>']; },
    text: function (d) { return [d.t, '<p style="white-space:pre-line">' + esc(d.x) + "</p>"]; },
    frage: function (d) { return [d.t, "<p>" + esc(d.x) + '</p><button class="n_gross" data-tu="ja">' + esc(d.j) + "</button>"]; }
  };
  var TU = {
    los: function () { zu(); var s = wartend().find(function (u) { return unit_type(u).name == "Settlers"; }); if (s) waehle(s); },
    klausel: function (d) { create_clause_req(blattDaten, +d.g, +d.t, +d.v); },
    klauselweg: function (d) { remove_clause_req(blattDaten, +d.v); },
    botschaft: function () { create_clause_req(blattDaten, me().playerno, CLAUSE_EMBASSY, 1); create_clause_req(blattDaten, blattDaten, CLAUSE_EMBASSY, 1); },
    annehmen: function () { accept_treaty_req(blattDaten); },
    abbruch: function () { zu(); },
    bau: function (d) { send_city_change(blattDaten, +d.k, +d.v); },
    dazu: function (d) { send_city_worklist_add(blattDaten, +d.k, +d.v); meldung("Kommt in die Warteschlange"); },
    raus: function (d) { cities[blattDaten].worklist.splice(+d.v, 1); send_city_worklist(blattDaten); },
    kauf: function () { send_request(JSON.stringify({ pid: packet_city_buy, city_id: blattDaten })); },
    rt: function (d) { reiter = d.v; },
    einheit: function (d) { var u = units[d.v]; zu(); if (u) { if (u.activity != ACTIVITY_IDLE || u.ssa_controller != SSA_NONE) { request_unit_cancel_orders(u); request_new_unit_activity(u, ACTIVITY_IDLE, EXTRA_NONE); } waehle(u); } },
    name: function () { var n = $id("n_stadtname").value.trim(); if (n) { send_request(JSON.stringify({ pid: packet_city_rename, city_id: blattDaten, name: encodeURIComponent(n) })); } },
    forsch: function (d) { send_request(JSON.stringify({ pid: packet_player_research, tech: +d.v })); zu(); },
    zustadt: function (d) { center_tile_mapcanvas(city_tile(cities[d.v])); blatt("stadt", +d.v); },
    blatt: function (d) { steuer = null; blatt(d.v); },
    satz: function (d) { var max = government_max_rate(me().government), k = d.k, v = +d.v, o = ["luxury", "tax", "science"].filter(function (x) { return x != k; }); if (steuer[k] + v < 0 || steuer[k] + v > max) return; var g = o.find(function (x) { return steuer[x] - v >= 0 && steuer[x] - v <= max; }); if (g) { steuer[k] += v; steuer[g] -= v; } },
    steuerok: function () { send_request(JSON.stringify({ pid: packet_player_rates, tax: steuer.tax, luxury: steuer.luxury, science: steuer.science })); steuer = null; zu(); },
    regierung: function (d) { if (+d.v != me().government) send_player_change_government(+d.v); zu(); },
    treffen: function (d) { diplomacy_init_meeting_req(+d.v); zu(); },
    kuendigen: function (d) { blatt("frage", { t: "Vertrag kündigen?", x: "Das kann zum Krieg führen.", j: "Kündigen", f: function () { diplomacy_cancel_treaty(+d.v); } }); },
    logziel: function (d) { var l = log[d.v]; zu(); if (l && l.tile != null && tiles[l.tile]) center_tile_mapcanvas(tiles[l.tile]); },
    ja: function () { var f = blattDaten.f; zu(); f(); },
    statistik: function () { zu(); zeigeStatistik(); },
    speichern: function () { send_message("/save"); zu(); meldung("Spiel gespeichert"); },
    klassisch: function () { $(window).unbind("beforeunload"); location.href = "/webclient/?klassisch=1&action=hack&type=singleplayer&civserverport=" + civserverport + "&username=" + encodeURIComponent(username); },
    heim: function () { send_message("/save"); $(window).unbind("beforeunload"); setTimeout(function () { location.href = "/"; }, 400); }
  };
  $id("n_blatt").querySelector(".n_rumpf").onclick = function (e) { var b = e.target.closest("button[data-tu]"); if (!b || b.disabled) return; TU[b.dataset.tu](b.dataset); malen(); };
  $id("n_blatt").querySelector(".n_rumpf").onchange = function (e) { if (e.target.id == "n_fern" && e.target.value) send_player_tech_goal(+e.target.value); };
  $id("n_gold").onclick = function () { steuer = null; blatt("steuern"); }; $id("n_forsch").onclick = function () { blatt("forschung"); }; $id("n_menu").onclick = function () { blatt("menu"); };

  // Originaldialoge (Kampf, Diplomatie), die noch erscheinen: Beschriftung uebersetzen
  var KNOPF = { "Cancel": "Abbrechen", "Close": "Schließen", "Yes": "Ja", "No": "Nein", "Ok": "OK", "Attack": "Angreifen", "Auto attack from now on!": "Ab jetzt immer angreifen", "Expel Unit": "Ausweisen", "Investigate City": "Stadt ausspähen", "Incite a Revolt": "Aufstand anzetteln", "Sabotage City": "Sabotieren", "Steal Technology": "Technologie stehlen", "Steal Gold": "Gold stehlen", "Bribe Enemy Unit": "Einheit bestechen", "Bribe Unit Stack": "Einheiten bestechen", "Conquer City 2": "Stadt erobern", "Raze City": "Stadt niederbrennen", "Fortify Unit": "Befestigen", "Conquer City": "Stadt erobern", "Fortify": "Befestigen", "Keep moving": "Weiterziehen", "Just move": "Nur bewegen", "Wait": "Warten", "Accept treaty": "Annehmen", "Cancel meeting": "Abbrechen", "Join City": "Der Stadt beitreten", "Disband Unit": "Einheit auflösen", "Help Wonder": "Wunder fördern", "Enter Marketplace": "Markt betreten", "Establish Trade Route": "Handelsweg einrichten", "Establish Embassy": "Botschaft einrichten", "Capture Units": "Einheiten gefangen nehmen" };
  new MutationObserver(function () { document.querySelectorAll(".ui-dialog button, .ui-dialog-title, .ui-dialog-content").forEach(function (b) { var n = b.childNodes; for (var i = 0; i < n.length; i++) if (n[i].nodeType == 3) { var k = n[i].data.trim().replace(/^_|[“”"]/g, ""), z = /^(.*?)(\s*\(.*\))?$/.exec(k), m, v = z && KNOPF[z[1]] ? KNOPF[z[1]] + (z[2] || "") : (m = /^Choose Your (.+)'s Strategy$/.exec(k)) ? de(m[1]) + ": Was tun?" : /is waiting for your command/.test(k) ? "Wähle eine Aktion." : null; if (v && n[i].data != v) n[i].data = v; } }); }).observe($id("game_page") || document.body, { childList: true, subtree: true });

  // ------------------------------------------------------------- Ablauf
  var pakete = client_handle_packet; client_handle_packet = function (p) { pakete(p); malen(); };
  setInterval(malen, 1000);
  setInterval(function () { if (spielt() && !blattArt && !einheit() && !feld && gesendet != game_info.turn) { var w = wartend(); if (w.length && !malen.auto) { malen.auto = game_info.turn; waehle(w[0]); } } if (game_info && malen.auto != game_info.turn) malen.auto = 0; }, 700);

  // Kurze Hilfe beim allerersten Spiel
  var hilfe = setInterval(function () {
    if (!spielt() || blattArt || !wartend().length) return; clearInterval(hilfe);
    if (game_info.turn > 1) return; try { if (localStorage.getItem("n_hilfe")) return; localStorage.setItem("n_hilfe", "1"); } catch (e) {}
    blatt("start");
  }, 800);

  // Start ohne Namensdialog. Einstellungen kommen von der Startseite.
  var intro = init_common_intro_dialog;
  init_common_intro_dialog = function () {
    var a = $.getUrlVar("action"); if (a == "hack") return intro();
    var n = "spieler"; try { n = localStorage.getItem("n_name") || n; } catch (e) {} username = n; if (!/^[a-z][a-z0-9]{2,30}$/.test(username)) username = "spieler";
    var stand = $.getUrlVar("stand"); autostart = !stand; network_init();
    if (stand) { game_loaded = true; wait_for_text("You are logged in as", function () { send_message("/load " + decodeURIComponent(stand)); }); wait_for_text("Load complete", function () { setTimeout(function () {
      // A save played under another user name leaves us without a nation: take over the human player's one.
      var human = !client.conn.playing && Object.values(players).find(function (p) { return p.is_alive && p.username && p.username.toLowerCase() != "unassigned"; });
      // The server accepts a single word here and completes it to the full player name.
      if (human) send_message("/take " + human.name.split(" ")[0]);
      setTimeout(pregame_start_game, human ? 600 : 0);
    }, 600); }); }
  };
  var los = pregame_start_game;
  /* Auswahl der Startseite an den Spielserver geben, erst dann beginnen. */
  function waehleVolk(name) {
    var n = Object.values(nations).find(function (x) { return x.rule_name == name; }), nr = client.conn.player_num; if (!n || nr == null) return false;
    var chef = (n.leader_name || [])[(n.leader_is_male || []).findIndex(Boolean)] || (n.leader_name || [])[0] || username;
    send_request(JSON.stringify({ pid: packet_nation_select_req, player_no: nr, nation_no: n.id, is_male: true, name: chef, style: n.style })); return true;
  }
  pregame_start_game = function () {
    if ($.getUrlVar("action") != "new" || pregame_start_game.fertig) return los();
    pregame_start_game.fertig = true;
    var g = parseInt($.getUrlVar("gegner")), k = parseInt($.getUrlVar("karte")), s = $.getUrlVar("stufe"), l = $.getUrlVar("land"), v = decodeURIComponent(($.getUrlVar("volk") || "").replace(/\+/g, " ").replace(/#.*$/, ""));
    if (g > 0 && g < 12) send_message("/set aifill " + (g + 1));
    if (k > 0 && k < 13) send_message("/set size " + k);
    if (l == "inseln") { send_message("/set generator ISLAND"); send_message("/set landm 30"); } else if (l == "kontinent") { send_message("/set generator FRACTAL"); send_message("/set landm 60"); }
    if (["novice", "easy", "normal", "hard"].indexOf(s) >= 0) send_message("/" + s);
    var versuch = 0; (function weiter() { if (v && !waehleVolk(v) && versuch++ < 20) return setTimeout(weiter, 250); setTimeout(los, 600); })();
  };
  load_game_check = function () {};
})();
