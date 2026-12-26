/* Anpassungen fuer das Handy. Dateien in mods/ werden nach dem Original-Client
   geladen und koennen dessen Funktionen ueberschreiben. */

/* Bildschirmsperre oder Funkloch: Partie merken und automatisch zurueckkehren. */
(function () {
  var original_init = websocket_init;
  var leaving = false;
  window.addEventListener("pagehide", function () { leaving = true; });

  function rejoin_url() {
    return "/webclient/?action=hack&type=singleplayer&civserverport=" + civserverport
         + "&username=" + encodeURIComponent(username);
  }

  function try_rejoin() {
    if (leaving) return;
    fetch("/alive/" + civserverport).then(function (r) { return r.json(); }).then(function (s) {
      $(window).unbind("beforeunload");
      window.location.href = s.alive ? rejoin_url() : "/";
    }).catch(function () { setTimeout(try_rejoin, 2000); });
  }

  websocket_init = function () {
    original_init();
    try {
      localStorage.setItem("fcm_game", JSON.stringify({ port: civserverport, user: username }));
    } catch (e) {}
    ws.onclose = function () {
      clearInterval(ping_timer);
      if (leaving) return;
      $.blockUI({ message: "<h2>Verbindung unterbrochen, ich verbinde neu …</h2>" });
      setTimeout(try_rejoin, 1200);
    };
    ws.onerror = function () { console.error("WebSocket-Fehler"); };
  };
})();

/* Benutzerkonten gibt es in dieser schlanken Fassung nicht. */
(function () {
  var original_dialog = show_intro_dialog;
  show_intro_dialog = function (title, message) {
    original_dialog(title, message);
    $(".ui-dialog-buttonset button").filter(function () {
      return $(this).text().indexOf("New user account") >= 0;
    }).remove();
  };
})();

/* Wiedereinstieg ohne Namensdialog. Das Original zeigt ihn auf kleinen
   Bildschirmen immer zuerst. */
(function () {
  var original_dialog = init_common_intro_dialog;
  init_common_intro_dialog = function () {
    if ($.getUrlVar("action") == "hack" && $.getUrlVar("civserverport") && $.getUrlVar("username")) {
      game_loaded = true;   // zentriert die Karte nach dem Beitritt
      network_init_manual_hack($.getUrlVar("civserverport"), $.getUrlVar("username"), null);
    } else {
      original_dialog();
    }
  };
})();

/* Befehlsleiste auch auf kleinen Bildschirmen. Das Original entfernt sie bei
   jeder Groessenanpassung, deshalb wird sie so lange zur Seite gelegt. */
(function () {
  var original_setup = setup_window_size;
  setup_window_size = function () {
    var bar = $("#game_unit_orders_default").detach();
    original_setup();
    if (bar.length) bar.appendTo("#mapview_canvas_div");
  };
})();
