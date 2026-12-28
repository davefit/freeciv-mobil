/* Statistik, Verlauf, Chronik und Ruhmeshalle. Laeuft im Spiel und auf der Startseite,
   abgeschirmt im Shadow-DOM. Daten: /statistik/<Port oder Partie> und /ruhmeshalle (chronik.py). */
var Statistik = (function () {
  "use strict";
  // Reihenfolge fest: Farbe gehoert zum Volk, nicht zum Rang
  var FARBEN = ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"], GRAU = "#8fa9aa";
  var HERRSCHER = [["Salomo der Weise", 134], ["Kaiser Augustus", 121], ["Karl der Große", 109], ["Thomas Jefferson", 97], ["Shogun Tokugawa", 86], ["Franklin Roosevelt", 76], ["Süleyman der Prächtige", 66], ["Winston Churchill", 57], ["Kleopatra", 49], ["Charles de Gaulle", 41], ["Wladimir Lenin", 34], ["Simón Bolívar", 28], ["Otto von Bismarck", 22], ["Erik der Rote", 17], ["Kaiser Wilhelm", 13], ["Ludwig XVI.", 9], ["Neville Chamberlain", 6], ["Ferdinand Marcos", 4], ["Kaiser Nero", 2], ["Dan Quayle", 1]];
  var STUFEN = ["", "Anfänger", "Leicht", "Normal", "Schwer", "Unfair"];
  var KURVEN = [["punkte", "Punkte"], ["buerger", "Bürger"], ["staedte", "Städte"], ["technik", "Technologien"], ["wunder", "Wunder"], ["einheiten", "Einheiten"], ["gold", "Gold"], ["kultur", "Kultur"]];
  var ARTEN = [["", "Alles"], ["G", "Städte"], ["W", "Wunder"], ["T", "Forschung"], ["K", "Krieg"], ["R", "Politik"]];
  var GRUPPE = { G: "G", W: "W", L: "W", T: "T", K: "K", C: "K", D: "K", N: "K", R: "R", X: "R", B: "R", U: "G" };
  var CSS = ":host{all:initial}*{box-sizing:border-box}.w{position:fixed;inset:0;z-index:100000;background:#0f2b31;color:#f3f7f2;font:16px/1.4 -apple-system,system-ui,'Segoe UI',Roboto,sans-serif;overflow-y:auto;overscroll-behavior:contain;-webkit-tap-highlight-color:transparent}" +
    ".i{max-width:760px;margin:auto;padding:0 16px 40px}header{position:sticky;top:0;z-index:3;background:#0f2b31;margin:0 -16px;padding:max(10px,env(safe-area-inset-top)) 16px 8px}.k{display:flex;align-items:center;justify-content:space-between}h1{font-size:22px;margin:0}h2{font-size:17px;margin:26px 0 8px}p{margin:6px 0}.l{color:#a9c4c4;font-size:14px}" +
    "button{font:inherit;color:inherit;border:0;background:#1a4149;border-radius:12px;min-height:44px;padding:8px 14px;cursor:pointer}button:focus-visible,select:focus-visible,summary:focus-visible{outline:3px solid #ffd05c;outline-offset:1px}button[aria-pressed=true]{background:#f3f7f2;color:#10282e;font-weight:700}.zu{font-size:24px;line-height:1;width:44px;padding:0}" +
    ".r{display:flex;gap:6px;overflow-x:auto;padding:3px;margin:6px -3px;scrollbar-width:none}.r button{white-space:nowrap;flex:none}select{font:inherit;color:inherit;background:#1a4149;border:0;border-radius:12px;min-height:44px;padding:8px 12px;width:100%;margin:4px 0 8px}" +
    ".held{background:#1a4149;border-radius:16px;padding:16px;margin-top:10px}.held b{font-size:44px;line-height:1.05;display:block}.legende{display:flex;flex-wrap:wrap;gap:4px 14px;font-size:14px;margin:8px 0}.legende i,.t i{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:6px}" +
    ".bz{display:flex;justify-content:space-between;font-size:15px;margin-top:12px}.bz.ich{font-weight:700}.b{display:flex;gap:2px;height:18px;margin-top:4px}.b span{min-width:0;height:100%}.b span:last-child{border-radius:0 4px 4px 0}" +
    ".x{overflow-x:auto;margin:0 -16px;padding:0 16px}table{border-collapse:collapse;font-size:14px;min-width:100%}th,td{padding:8px 10px;text-align:right;border-bottom:1px solid #28565f;white-space:nowrap;font-variant-numeric:tabular-nums}th{color:#a9c4c4;font-weight:400}th:first-child,td:first-child{text-align:left;position:sticky;left:0;background:#0f2b31}td.a{text-align:left}tr.ich td{font-weight:700}" +
    ".d{position:relative;touch-action:pan-y}svg{display:block;width:100%;height:auto}svg text{fill:#a9c4c4;font-size:12px}.t{position:absolute;top:0;background:#1a4149;border-radius:10px;padding:8px 10px;font-size:13px;pointer-events:none;white-space:nowrap;box-shadow:0 2px 10px #0008;font-variant-numeric:tabular-nums}details{margin-top:12px}summary{cursor:pointer;min-height:44px;padding:10px 0}" +
    ".e{display:flex;gap:10px;padding:8px 0;border-bottom:1px solid #28565f}.e small{color:#a9c4c4;flex:none;width:72px;font-size:13px;padding-top:2px}.e i{flex:none;width:10px;height:10px;border-radius:3px;margin-top:7px}.h{display:flex;gap:12px;align-items:center;width:100%;text-align:left;margin-bottom:6px;padding:12px 14px}.h strong{font-size:20px;width:58px;flex:none}.h small{display:block;color:#a9c4c4}canvas{display:block;width:100%;border-radius:12px;background:#0a1f24}.st{display:flex;gap:10px;align-items:center;margin:10px 0}.st input{flex:1;min-width:0;accent-color:#ffd05c;height:44px}.st b{width:84px;flex:none;font-variant-numeric:tabular-nums}.ticker{height:112px;overflow:hidden}.ticker .e{padding:4px 0;border:0;font-size:14px}.sb{background:#1a4149;border-radius:14px;padding:12px 14px;margin-bottom:8px}.sb ul{margin:6px 0 0;padding-left:18px}.breit{width:100%;margin-top:12px}";
  var huelle, wurzel, daten, quelle, ende, tab, kurve = "punkte", art = "", wer = "", mehr = 150, uhr, namen = {}, geladen;

  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return "&#" + c.charCodeAt(0) + ";"; }); }
  function de(s) { s = String(s || "").replace(/^\?[^:]*:/, ""); return typeof DE_NAMEN != "undefined" && Object.prototype.hasOwnProperty.call(DE_NAMEN, s) ? DE_NAMEN[s] : s; }
  function zahl(n) { return Number(n || 0).toLocaleString("de-DE"); }
  function volkName(r) { return namen[r] || de(r); }
  function volk(p) { var s = daten.spieler[p]; return s ? s.fremd ? "Barbaren" : volkName(s.volk) : "Unbekannte"; }
  function jahr(j) { return j == null ? "" : Math.abs(j) + (j < 0 ? " v. Chr." : " n. Chr."); }
  function voelker() { return Object.keys(daten.spieler).filter(function (p) { return !daten.spieler[p].fremd; }).sort(function (a, b) { return a - b; }); }
  function ich() { return voelker().find(function (p) { return daten.spieler[p].mensch; }); }
  function farbe(p) { var i = voelker().indexOf(p), m = voelker().indexOf(ich()); if (i < 0) return GRAU; if (m > 0) i = i == m ? 0 : i < m ? i + 1 : i; return FARBEN[i] || GRAU; }
  function runden() { return Object.keys(daten.runden).map(Number).sort(function (a, b) { return a - b; }); }
  function wert(r, p, k) { var w = (daten.runden[r] || {})[p]; return w ? w[daten.werte.indexOf(k)] : null; }
  /* Letzter Stand; wer untergegangen ist, zaehlt mit 0 Buergern und den Punkten der letzten lebenden Runde. */
  function stand(p) { var l = runden().filter(function (r) { return wert(r, p, "lebt"); }).pop(), o = { p: p, runde: l, lebt: !!wert(runden().slice(-1)[0], p, "lebt") }; daten.werte.forEach(function (k) { if (k != "lebt") o[k] = wert(l, p, k) || 0; }); if (o.lebt && ende && ende[p] != null) o.punkte = ende[p]; return o; }
  function wertung(punkte, stufe) { return Math.floor(punkte * stufe / 50); }
  function herrscher(w) { return HERRSCHER.find(function (h) { return w >= h[1]; }); }

  function hole(u) { return fetch(u).then(function (r) { if (!r.ok) throw Error(r.status); return r.json(); }); }
  function vorbereiten() {
    return geladen = geladen || Promise.all([
      hole("/app/voelker.json").then(function (l) { l.forEach(function (v) { namen[v.r] = v.n; }); }).catch(function () {}),
      typeof DE_NAMEN != "undefined" ? 0 : new Promise(function (ok) { var s = document.createElement("script"); s.src = "/javascript/de-namen.js"; s.onload = s.onerror = ok; document.head.append(s); })]);
  }

  function uebersicht() {
    var l = voelker().map(stand).sort(function (a, b) { return b.lebt - a.lebt || b.punkte - a.punkte; }), m = l.find(function (s) { return s.p == ich(); }), max = Math.max.apply(null, l.map(function (s) { return s.punkte; }).concat(1)), h = "";
    var POSTEN = [["Bürger", FARBEN[0]], ["Technik", FARBEN[1]], ["Wunder", FARBEN[2]], ["Kampf, Kultur und Sonstiges", FARBEN[3]]];
    var teile = function (s) { var t = [s.buerger, (s.technik + Math.floor(s.zukunft * 5 / 2)) * 2, s.wunder * 5]; t.push(Math.max(0, s.punkte - t[0] - t[1] - t[2])); return t; };
    if (m) { var w = wertung(m.punkte, daten.stufe), v = herrscher(w), n = HERRSCHER[(v ? HERRSCHER.indexOf(v) : 20) - 1]; h += '<div class="held"><span class="l">' + esc(volk(m.p)) + ", Platz " + (l.indexOf(m) + 1) + " von " + l.length + ", Stufe " + STUFEN[daten.stufe] + (m.lebt ? "" : ", besiegt nach Runde " + m.runde) + "</span><b>" + w + " %</b>" + (v ? "Dein Ruhm gleicht " + esc(v[0]) + "." : "Noch kein Vergleich mit großen Herrschern.") + (n ? '<p class="l">Ab ' + n[1] + " %: " + esc(n[0]) + "</p>" : "") + '<p class="l">Punkte × Stufe ÷ 50, wie im alten Civilization</p></div>'; }
    h += '<h2>Punkte nach Posten</h2><div class="legende">' + POSTEN.map(function (p) { return '<span><i style="background:' + p[1] + '"></i>' + p[0] + "</span>"; }).join("") + "</div>";
    h += l.map(function (s) { var t = teile(s), summe = t[0] + t[1] + t[2] + t[3] || 1; return '<div class="bz' + (s == m ? " ich" : "") + '"><span>' + esc(volk(s.p)) + (s.lebt ? "" : " †") + "</span><span>" + zahl(s.punkte) + '</span></div><div class="b" style="width:' + Math.max(1, s.punkte / max * 100) + '%" title="' + POSTEN.map(function (p, i) { return p[0] + ": " + t[i]; }).join(", ") + '">' + t.map(function (x, i) { return x ? '<span style="flex:' + x / summe + ";background:" + POSTEN[i][1] + '"></span>' : ""; }).join("") + "</div>"; }).join("");
    h += '<h2>Punkte im Einzelnen</h2><div class="x"><table><tr><th>Volk</th><th>Bürger</th><th>Technik</th><th>Wunder</th><th>Sonstiges</th><th>Punkte</th></tr>' + l.map(function (s) { return zeile(s, m, teile(s).concat(s.punkte)); }).join("") + "</table></div>";
    var erste = {}; daten.ereignisse.forEach(function (e) { if (e[1] == "T" && e[5] == "1") erste[e[2]] = (erste[e[2]] || 0) + 1; });
    h += '<h2>Reiche im Vergleich</h2><div class="x"><table><tr><th>Volk</th><th>Städte</th><th>Unruhig</th><th>Gold</th><th>Kultur</th><th>Regierung</th></tr>' + l.map(function (s) { return zeile(s, m, [s.staedte, s.unruhig, s.gold, s.kultur], [de((daten.jetzt[s.p] || {}).regierung)]); }).join("") + "</table></div>";
    h += '<h2>Forschung</h2><div class="x"><table><tr><th>Volk</th><th>Technologien</th><th>Zuerst entdeckt</th><th>Forscht an</th></tr>' + l.map(function (s) { return zeile(s, m, [s.technik + s.zukunft, erste[s.p] || 0], [s.lebt ? de((daten.jetzt[s.p] || {}).forscht) : ""]); }).join("") + "</table></div>";
    h += '<h2>Militär</h2><div class="x"><table><tr><th>Volk</th><th>Einheiten</th><th>Gebaut</th><th>Verloren</th><th>Angriffe</th></tr>' + l.map(function (s) { return zeile(s, m, [s.einheiten, s.gebaut, s.verloren, s.angriffe]); }).join("") + "</table></div>";
    var wu = []; l.forEach(function (s) { (daten.wunder[s.p] || []).forEach(function (x) { var e = daten.ereignisse.filter(function (e) { return e[1] == "W" && e[3] == x; }).pop(); wu.push([x, s.p, e]); }); });
    wu.sort(function (a, b) { return (a[2] ? a[2][0] : 0) - (b[2] ? b[2][0] : 0); });
    h += "<h2>Weltwunder</h2>" + (wu.map(function (x) { return '<div class="e"><small>' + (x[2] ? "Runde " + x[2][0] : "") + '</small><i style="background:' + farbe(x[1]) + '"></i><span><b>' + esc(de(x[0])) + "</b><br>" + esc(volk(x[1])) + (x[2] && x[2][4] ? ", " + esc(x[2][4]) : "") + "</span></div>"; }).join("") || '<p class="l">Noch hat niemand eines gebaut.</p>');
    return h;
  }
  function zeile(s, m, z, t) { return '<tr class="' + (s == m ? "ich" : "") + '"><td>' + esc(volk(s.p)) + (s.lebt ? "" : " †") + "</td>" + z.map(function (x) { return "<td>" + zahl(x) + "</td>"; }).join("") + (t || []).map(function (x) { return '<td class="a">' + esc(x) + "</td>"; }).join("") + "</tr>"; }

  function verlauf() {
    var r = runden(), titel = KURVEN.find(function (k) { return k[0] == kurve; })[1], l = voelker(), s = r.filter(function (x) { return x == r[0] || x == r[r.length - 1] || x % (r.length > 100 ? 50 : 10) == 0; });
    return '<div class="r">' + KURVEN.map(function (k) { return '<button data-kurve="' + k[0] + '" aria-pressed="' + (k[0] == kurve) + '">' + k[1] + "</button>"; }).join("") + "</div><h2>" + titel + ' je Runde</h2><div class="legende">' + l.map(function (p) { return '<span><i style="background:' + farbe(p) + '"></i>' + esc(volk(p)) + "</span>"; }).join("") + '</div><div class="d"></div><p class="l">Tippe oder fahre über die Kurve, um die Werte einer Runde zu sehen.</p>' +
      '<details><summary>Als Tabelle</summary><div class="x"><table><tr><th>Runde</th>' + l.map(function (p) { return "<th>" + esc(volk(p)) + "</th>"; }).join("") + "</tr>" + s.map(function (x) { return "<tr><td>" + x + "</td>" + l.map(function (p) { return "<td>" + (wert(x, p, "lebt") ? zahl(wert(x, p, kurve)) : "–") + "</td>"; }).join("") + "</tr>"; }).join("") + "</table></div></details>";
  }
  function zeichne() {
    var d = wurzel.querySelector(".d"); if (!d) return;
    var r = runden(), l = voelker(), B = Math.max(300, d.clientWidth), H = 260, o = 10, u = 24, a = r[0], z = Math.max(r[r.length - 1], a + 1), max = 1;
    r.forEach(function (x) { l.forEach(function (p) { if (wert(x, p, "lebt")) max = Math.max(max, wert(x, p, kurve)); }); });
    var roh = max / 4, zehn = Math.pow(10, Math.floor(Math.log10(roh))), schritt = Math.max(1, [1, 2, 5, 10].map(function (f) { return f * zehn; }).find(function (f) { return f >= roh; }) || roh); max = Math.ceil(max / schritt) * schritt;
    var li = 14 + String(zahl(max)).length * 7, X = function (x) { return li + (x - a) / (z - a) * (B - li - 12); }, Y = function (y) { return o + (1 - Math.max(0, y) / max) * (H - o - u); }, h = "";
    for (var y = 0; y <= max; y += schritt) h += '<line x1="' + li + '" x2="' + (B - 12) + '" y1="' + Y(y) + '" y2="' + Y(y) + '" stroke="#28565f"/><text x="' + (li - 6) + '" y="' + (Y(y) + 4) + '" text-anchor="end">' + zahl(y) + "</text>";
    var xs = [1, 2, 5, 10, 20, 50, 100, 200].find(function (f) { return (z - a) / f <= 6; }) || 500; for (var x = Math.ceil(a / xs) * xs; x <= z; x += xs) h += '<text x="' + X(x) + '" y="' + (H - 6) + '" text-anchor="middle">' + x + "</text>";
    l.slice().reverse().forEach(function (p) { var w = r.filter(function (x) { return wert(x, p, "lebt"); }); if (!w.length) return; var e = w[w.length - 1]; h += '<path fill="none" stroke="' + farbe(p) + '" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" d="M' + w.map(function (x) { return X(x).toFixed(1) + " " + Y(wert(x, p, kurve)).toFixed(1); }).join("L") + '"/><circle r="4" cx="' + X(e) + '" cy="' + Y(wert(e, p, kurve)) + '" fill="' + farbe(p) + '" stroke="#0f2b31" stroke-width="2"/>'; });
    d.innerHTML = '<svg viewBox="0 0 ' + B + " " + H + '" role="img" aria-label="Verlauf je Volk, Werte stehen in der Tabelle darunter">' + h + '<line class="f" y1="' + o + '" y2="' + (H - u) + '" stroke="#a9c4c4" visibility="hidden"/></svg><div class="t" hidden></div>';
    var f = d.querySelector(".f"), t = d.querySelector(".t");
    d.onpointermove = d.onpointerdown = function (e) {
      var q = d.getBoundingClientRect(), soll = a + ((e.clientX - q.left) / q.width * B - li) / (B - li - 12) * (z - a), n = r.reduce(function (b, x) { return Math.abs(x - soll) < Math.abs(b - soll) ? x : b; }, r[0]), px = X(n) / B * q.width;
      f.setAttribute("x1", X(n)); f.setAttribute("x2", X(n)); f.setAttribute("visibility", "visible"); t.hidden = false;
      t.innerHTML = "<b>Runde " + n + "</b>, " + jahr(daten.jahre[n]) + l.filter(function (p) { return wert(n, p, "lebt"); }).sort(function (b, c) { return wert(n, c, kurve) - wert(n, b, kurve); }).map(function (p) { return '<br><i style="background:' + farbe(p) + '"></i>' + esc(volk(p)) + ": " + zahl(wert(n, p, kurve)); }).join("");
      t.style.left = Math.max(0, Math.min(q.width - t.offsetWidth, px > q.width / 2 ? px - t.offsetWidth - 10 : px + 10)) + "px";
    };
    d.onpointerleave = function () { t.hidden = true; f.setAttribute("visibility", "hidden"); };
  }

  function satz(e) {
    var v = "<b>" + esc(volk(e[2])) + "</b> ", x = esc(e[3]), t = "<b>" + esc(de(e[3])) + "</b>";
    switch (e[1]) {
      case "G": return v + "gründen <b>" + x + "</b>";
      case "W": return v + "vollenden " + t + (e[4] ? " in " + esc(e[4]) : "");
      case "L": return v + "verlieren " + t;
      case "T": return v + ({ traded: "erhalten durch Tausch ", stolen: "stehlen ", hut: "finden in einem Dorf ", researched: "erforschen " }[e[4]] || "erhalten ") + t + (e[5] == "1" ? ", als Erste der Welt" : "");
      case "C": return v + ({ conquest: "erobern", incited: "kaufen durch Aufstand", civil_war: "übernehmen im Bürgerkrieg" }[e[5]] || "übernehmen") + " <b>" + x + "</b> (vorher " + esc(volk(e[4])) + ")";
      case "D": return e[4] && e[4] != e[2] ? "<b>" + esc(volk(e[4])) + "</b> zerstören <b>" + x + "</b> (" + esc(volk(e[2])) + ")" : v + "verlieren <b>" + x + "</b>, die Stadt ist verschwunden";
      case "R": return v + "wechseln die Regierung: " + t;
      case "K": return v + "greifen <b>" + esc(volk(e[3])) + "</b> an";
      case "X": return v + "sind untergegangen";
      case "B": return v + "treten neu auf, abgespalten durch Bürgerkrieg";
      case "N": return v + "zünden eine Atombombe";
      case "U": return v + "erleiden ein Unglück in " + esc(e[4]) + ": " + esc(de(e[3]));
    }
    return "";
  }
  function betrifft(e, p) { return e[2] == p || (e[1] == "K" && e[3] == p) || ((e[1] == "C" || e[1] == "D") && e[4] == p); }
  function chronik() {
    var l = daten.ereignisse.filter(function (e) { return GRUPPE[e[1]] && (!art || GRUPPE[e[1]] == art) && (!wer || betrifft(e, wer)); }).reverse();
    return '<div class="r">' + ARTEN.map(function (a) { return '<button data-art="' + a[0] + '" aria-pressed="' + (a[0] == art) + '">' + a[1] + "</button>"; }).join("") + '</div><select aria-label="Volk"><option value="">Alle Völker</option>' + voelker().map(function (p) { return '<option value="' + p + '"' + (p == wer ? " selected" : "") + ">" + esc(volk(p)) + "</option>"; }).join("") + "</select>" +
      (l.slice(0, mehr).map(function (e) { return '<div class="e"><small>Runde ' + e[0] + "</small><i style=\"background:" + farbe(e[1] == "D" && e[4] ? e[4] : e[2]) + '"></i><span>' + satz(e) + "</span></div>"; }).join("") || '<p class="l">Dazu ist noch nichts passiert.</p>') + (l.length > mehr ? '<button class="breit" data-mehr="1">Ältere zeigen (' + zahl(l.length - mehr) + ")</button>" : "");
  }
  /* Kurzfassung: Weltkarte im Zeitraffer und ein Steckbrief je Volk */
  var laeuft = 0, zeige_runde = null;
  function anzahl(n, e, m) { return n + " " + (n == 1 ? e : m); }
  function steckbrief(s, l) {
    var E = daten.ereignisse, p = s.p, z = [], von = {}, an = {}, gr = E.filter(function (e) { return e[1] == "G" && e[2] == p; }), nimmt = E.filter(function (e) { return e[1] == "C" && e[2] == p && e[5] == "conquest"; }), verl = E.filter(function (e) { return e[1] == "C" && e[4] == p && e[2] != p; }), reg = E.filter(function (e) { return e[1] == "R" && e[2] == p && e[3] != "Anarchy"; });
    var erst = E.filter(function (e) { return e[1] == "T" && e[2] == p && e[5] == "1"; }).length, gest = E.filter(function (e) { return e[1] == "T" && e[2] == p && e[4] == "stolen"; }).length, tausch = E.filter(function (e) { return e[1] == "T" && e[2] == p && e[4] == "traded"; }).length, w = daten.wunder[p] || [];
    var beste = function (k) { return s[k] > 0 && l.every(function (o) { return o == s || o[k] < s[k]; }); };
    nimmt.forEach(function (e) { von[volk(e[4])] = (von[volk(e[4])] || 0) + 1; }); E.forEach(function (e) { if (e[1] == "K" && e[2] == p) an[volk(e[3])] = 1; });
    var stark = [["punkte", "meiste Punkte"], ["buerger", "größtes Volk"], ["technik", "führend in der Forschung"], ["wunder", "meiste Wunder"], ["einheiten", "größte Armee"], ["gold", "reichstes Volk"], ["kultur", "höchste Kultur"]].filter(function (k) { return s.lebt && beste(k[0]); }).map(function (k) { return k[1]; });
    if (stark.length) z.push("<b>Stärken:</b> " + stark.join(", "));
    z.push("<b>Ausbreitung:</b> " + (gr.length ? anzahl(gr.length, "Stadt", "Städte") + " gegründet, " : "") + "zuletzt " + anzahl(s.staedte, "Stadt", "Städte") + " mit " + zahl(s.buerger) + " Bürgern");
    z.push("<b>Forschung:</b> " + anzahl(s.technik + s.zukunft, "Technologie", "Technologien") + ", davon " + erst + " als Erste entdeckt" + (tausch ? ", " + tausch + " eingetauscht" : "") + (gest ? ", " + gest + " gestohlen" : ""));
    if (w.length) z.push("<b>Wunder:</b> " + w.map(function (x) { return esc(de(x)); }).join(", "));
    var krieg = []; if (nimmt.length) krieg.push(anzahl(nimmt.length, "Stadt", "Städte") + " erobert (" + Object.keys(von).map(function (k) { return esc(k) + " " + von[k]; }).join(", ") + ")"); if (verl.length) krieg.push(anzahl(verl.length, "Stadt", "Städte") + " verloren"); if (Object.keys(an).length) krieg.push("angegriffen: " + Object.keys(an).map(esc).join(", "));
    krieg.push(zahl(s.angriffe) + " Angriffe, " + zahl(s.verloren) + " Einheiten verloren"); z.push("<b>Krieg:</b> " + krieg.join("; "));
    if (reg.length) z.push("<b>Regierung:</b> " + reg.slice(-4).map(function (e) { return esc(de(e[3])) + " (Runde " + e[0] + ")"; }).join(", "));
    if (!s.lebt) z.push("<b>Untergegangen</b> nach Runde " + s.runde);
    return '<div class="sb"><span class="t2"><i style="display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:6px;background:' + farbe(p) + '"></i><b>' + esc(volk(p)) + "</b>" + (p == ich() ? " (du)" : "") + ", " + zahl(s.punkte) + " Punkte</span><ul><li>" + z.join("</li><li>") + "</li></ul></div>";
  }
  /* Auswertung eines einzelnen Volks, fuer Zuschauer */
  var einzeln = false;
  function einVolk() {
    var l = voelker().map(stand).sort(function (a, b) { return b.lebt - a.lebt || b.punkte - a.punkte; }), s = l.find(function (o) { return o.p == wer; }) || l[0], j = daten.jetzt[s.p] || {}, r = runden(), alt = r.filter(function (x) { return x <= s.runde - 20; }).pop();
    var W = [["Punkte", "punkte"], ["Städte", "staedte"], ["Bürger", "buerger"], ["Technologien", "technik"], ["Einheiten", "einheiten"], ["Gold", "gold"], ["Kultur", "kultur"], ["Wunder", "wunder"]]; wer = s.p;
    var e = daten.ereignisse.filter(function (x) { return GRUPPE[x[1]] && betrifft(x, s.p); }).slice(-20).reverse();
    return '<select aria-label="Volk">' + l.map(function (o) { return '<option value="' + o.p + '"' + (o == s ? " selected" : "") + ">" + esc(volk(o.p)) + "</option>"; }).join("") + '</select><p class="l">Platz ' + (l.indexOf(s) + 1) + " von " + l.length + (s.lebt ? ", Regierung: " + esc(de(j.regierung)) + ", forscht an: " + esc(de(j.forscht)) : "") + "</p>" +
      '<div class="x"><table><tr><th>Wert</th><th>Jetzt</th><th>Vor 20 Runden</th><th>Rang</th></tr>' + W.map(function (w) { var v = alt == null ? null : wert(alt, s.p, w[1]); return "<tr><td>" + w[0] + "</td><td>" + zahl(s[w[1]]) + "</td><td>" + (v == null ? "–" : zahl(v)) + "</td><td>" + (1 + l.filter(function (o) { return o[w[1]] > s[w[1]]; }).length) + "</td></tr>"; }).join("") + "</table></div>" +
      "<h2>Bisher geschafft</h2>" + steckbrief(s, l) + "<h2>Letzte Ereignisse</h2>" + (e.map(function (x) { return '<div class="e"><small>Runde ' + x[0] + '</small><i style="background:' + farbe(x[2]) + '"></i><span>' + satz(x) + "</span></div>"; }).join("") || '<p class="l">Noch nichts passiert.</p>');
  }
  function kurzfassung() {
    var r = runden(), l = voelker().map(stand).sort(function (a, b) { return b.lebt - a.lebt || b.punkte - a.punkte; });
    return (Object.keys(daten.karte || {}).length ? '<h2>Die Partie im Zeitraffer</h2><canvas></canvas><div class="st"><button data-film="los">Abspielen</button><input type="range" aria-label="Runde" min="' + r[0] + '" max="' + r[r.length - 1] + '" value="' + r[r.length - 1] + '"><b></b></div><div class="legende"></div><div class="ticker" aria-live="off"></div>' : "") + "<h2>Wer hat was geschafft?</h2>" + l.map(function (s) { return steckbrief(s, l); }).join("");
  }
  function film() {
    clearInterval(laeuft); laeuft = 0; zeige_runde = null;
    var c = wurzel.querySelector("canvas"); if (!c) return;
    var K = daten.karte, h = Object.keys(K).length, b = K[0].length, f = Math.max(4, Math.ceil(1400 / b)), x = c.getContext("2d"), s = wurzel.querySelector("input"), i, j; c.width = b * f; c.height = h * f;
    var grund = document.createElement("canvas"), g = grund.getContext("2d"); grund.width = c.width; grund.height = c.height; g.fillStyle = "#34585a"; for (j = 0; j < h; j++) for (i = 0; i < b; i++) if (K[j][i] == "1") g.fillRect(i * f, j * f, f, f);
    zeige_runde = function (n) {
      var st = {}, k; daten.ereignisse.forEach(function (e) { if (e[0] > n) return; if (e[1] == "G" || e[1] == "H") st[e[4] + "/" + e[5]] = e[2]; else if (e[1] == "C") st[e[6] + "/" + e[7]] = e[2]; else if (e[1] == "D") delete st[e[5] + "/" + e[6]]; });
      x.drawImage(grund, 0, 0); x.globalAlpha = .3; for (k in st) { x.fillStyle = farbe(st[k]); x.beginPath(); x.arc((+k.split("/")[0] + .5) * f, (+k.split("/")[1] + .5) * f, f * 2.4, 0, 7); x.fill(); }
      x.globalAlpha = 1; x.lineWidth = f * .25; x.strokeStyle = "#0f2b31"; for (k in st) { x.fillStyle = farbe(st[k]); x.beginPath(); x.arc((+k.split("/")[0] + .5) * f, (+k.split("/")[1] + .5) * f, f * .85, 0, 7); x.fill(); x.stroke(); }
      s.value = n; wurzel.querySelector(".st b").textContent = "Runde " + n;
      wurzel.querySelector(".legende").innerHTML = voelker().filter(function (p) { return wert(n, p, "lebt"); }).sort(function (a, b) { return wert(n, b, "punkte") - wert(n, a, "punkte"); }).map(function (p) { return '<span><i style="background:' + farbe(p) + '"></i>' + esc(volk(p)) + " " + zahl(wert(n, p, "punkte")) + "</span>"; }).join("");
      wurzel.querySelector(".ticker").innerHTML = daten.ereignisse.filter(function (e) { return e[0] <= n && ("WCDXBNR".indexOf(e[1]) >= 0 || (e[1] == "T" && e[5] == "1")); }).slice(-4).reverse().map(function (e) { return '<div class="e"><small>Runde ' + e[0] + "</small><span>" + satz(e) + "</span></div>"; }).join("");
    };
    s.oninput = function () { halt(); zeige_runde(+s.value); }; zeige_runde(+s.value);
  }
  function halt() { clearInterval(laeuft); laeuft = 0; var b = wurzel.querySelector("[data-film]"); if (b) b.textContent = "Abspielen"; }
  /* Ganze Partie in hoechstens 30 Sekunden */
  function spiele() {
    if (laeuft) return halt(); var s = wurzel.querySelector("input"), a = +s.min, z = +s.max, n = +s.value >= z ? a : +s.value, je = Math.max(1, Math.ceil((z - a) / 200));
    wurzel.querySelector("[data-film]").textContent = "Anhalten"; laeuft = setInterval(function () { n = Math.min(z, n + je); zeige_runde(n); if (n >= z) halt(); }, 150);
  }
  function halle(l) {
    return l.length ? '<p class="l">Beendete und verlorene Partien. Wertung = Punkte × Stufe ÷ 50.</p>' + l.map(function (e) { var h = herrscher(e.wertung); return '<button class="h" data-partie="' + esc(e.name) + '"><strong>' + e.wertung + " %</strong><span>" + esc(volkName(e.volk)) + ", " + zahl(e.punkte) + " Punkte<small>" + (h ? "wie " + esc(h[0]) + ", " : "") + STUFEN[e.stufe] + ", " + (e.besiegt ? "besiegt nach Runde " : "bis Runde ") + e.runde + (e.besiegt ? "" : ", Platz " + e.platz + " von " + e.voelker) + "</small></span></button>"; }).join("") : '<p class="l">Noch leer. Hier erscheint jede Partie, die du zu Ende spielst oder verlierst.</p>';
  }

  function male(inhalt) {
    var w = wurzel.querySelector(".w"), y = w ? w.scrollTop : 0, rx = w ? [].map.call(w.querySelectorAll(".r,.x"), function (e) { return e.scrollLeft; }) : [];
    var T = quelle ? (einzeln ? [["volk", "Volk"]] : []).concat([["uebersicht", "Übersicht"], ["kurz", "Kurzfassung"], ["verlauf", "Verlauf"], ["chronik", "Chronik"], ["halle", "Ruhmeshalle"]]) : [];
    wurzel.innerHTML = "<style>" + CSS + '</style><div class="w" role="dialog" aria-modal="true" aria-label="Statistik"><div class="i"><header><div class="k"><h1>' + (quelle ? "Statistik" : "Ruhmeshalle") + '</h1><button class="zu" aria-label="Schließen">×</button></div>' + (T.length ? '<div class="r">' + T.map(function (t) { return '<button data-tab="' + t[0] + '" aria-pressed="' + (t[0] == tab) + '">' + t[1] + "</button>"; }).join("") + "</div>" : "") + "</header>" + inhalt + "</div></div>";
    w = wurzel.querySelector(".w"); w.onclick = klick; w.scrollTop = male.tab == tab ? y : 0; if (male.tab == tab) w.querySelectorAll(".r,.x").forEach(function (e, i) { e.scrollLeft = rx[i] || 0; }); male.tab = tab;
    var s = w.querySelector("select"); if (s) s.onchange = function () { wer = s.value; mehr = 150; zeige(); };
    zeichne(); film();
  }
  function zeige() {
    if (tab == "halle") return hole("/ruhmeshalle").then(function (j) { male(halle(j.partien)); }).catch(fehler);
    if (!runden().length) return male('<p class="l">Noch keine Werte. Die Aufzeichnung beginnt mit der ersten Runde.</p>');
    male({ volk: einVolk, uebersicht: uebersicht, kurz: kurzfassung, verlauf: verlauf, chronik: chronik }[tab]());
  }
  function fehler() { male('<p class="l">Für diese Partie gibt es keine Statistik.</p>'); }
  function lade() { return hole("/statistik/" + quelle).then(function (j) { daten = j; if (huelle && tab != "halle") zeige(); }); }
  function klick(e) {
    var b = e.target.closest("button"); if (!b) return; var d = b.dataset;
    if (b.className == "zu") return zu();
    if (d.partie) { ende = null; einzeln = false; quelle = d.partie; tab = "uebersicht"; clearInterval(uhr); return lade().catch(fehler); }
    if (d.film) return d.film == "los" ? spiele() : 0;
    if (d.tab) tab = d.tab; if (d.kurve) kurve = d.kurve; if (d.art != null) { art = d.art; mehr = 150; } if (d.mehr) mehr += 300;
    zeige();
  }
  function taste(e) { if (e.key == "Escape") zu(); }
  function zu() { clearInterval(uhr); clearInterval(laeuft); laeuft = 0; if (huelle) huelle.remove(); huelle = null; document.removeEventListener("keydown", taste); }
  function oeffne() {
    zu(); huelle = document.createElement("div"); wurzel = huelle.attachShadow({ mode: "open" }); male.tab = null;
    ["touchstart", "touchmove", "touchend", "mousedown", "mouseup", "wheel", "contextmenu", "keydown"].forEach(function (n) { huelle.addEventListener(n, function (e) { if (e.key != "Escape") e.stopPropagation(); }, { passive: true }); });
    document.body.append(huelle); document.addEventListener("keydown", taste);
  }
  addEventListener("resize", function () { if (huelle) zeichne(); });

  return {
    /* partie: Port der laufenden oder Name einer frueheren Partie; endstand: {Spieler: Punkte} */
    zeige: function (partie, endstand, volk) {
      oeffne(); quelle = String(partie); ende = endstand; einzeln = volk != null; tab = einzeln ? "volk" : "uebersicht"; art = ""; wer = einzeln ? String(volk) : ""; male('<p class="l">Wird geladen …</p>');
      uhr = setInterval(function () { if (tab != "kurz" && !wurzel.querySelector(".t:not([hidden])") && !(wurzel.querySelector("details") || {}).open && wurzel.activeElement == null) lade().catch(function () {}); }, 10000);
      return vorbereiten().then(lade).catch(fehler);
    },
    volk: function (partie, volk) { return this.zeige(partie, null, volk); },
    halle: function () { oeffne(); quelle = null; tab = "halle"; return vorbereiten().then(zeige); }
  };
})();
