-- Chronik: schreibt Ereignisse und Werte aller Voelker ins Protokoll des Spielservers.
-- server.py laedt diese Datei bei Spielbeginn ("lua file"), chronik.py wertet die Zeilen aus.
-- Zeile: @C|Art|Runde|Felder...   Sonderzeichen stehen als %XX.
if not chronik then
  -- Nur Tabellen: einfache Werte wuerden im Spielstand landen und dort das Neuladen verhindern
  chronik = { regierung = {}, tot = {}, kampf = {}, wunder = {}, bekannt = {},
              gebaut = {}, verloren = {}, angriffe = {}, bereit = {} }

  function chronik_zeile(art, ...)
    local t = { "@C", art, string.format("%d", game.current_turn()) }
    for _, x in ipairs({...}) do
      if type(x) == "number" then x = string.format("%d", math.floor(x)) end
      t[#t + 1] = (tostring(x):gsub("[^%w _.-]", function(c) return string.format("%%%02X", c:byte()) end))
    end
    -- Stufe Warnung: "--debug 2" in server.py zeigt sie, normale Meldungen nicht
    log.warn("%s", table.concat(t, "|"))
  end

  function chronik_fremd(p)
    local n = p.nation:rule_name()
    return n:find("Barbarian") or n:find("Pirate") or n:find("Animal")
  end

  function chronik_plus(tabelle, p)
    chronik[tabelle][p.id] = (chronik[tabelle][p.id] or 0) + 1
  end

  -- Werte aller Voelker, einmal je Runde
  function chronik_stand()
    local wunder, i = {}, 0
    while true do
      local g = find.building_type(i)
      if not g then break end
      if g:is_great_wonder() then wunder[#wunder + 1] = g end
      i = i + 1
    end
    chronik_zeile("Y", game.current_year())
    for p in players_iterate() do
      if not chronik.bekannt[p.id] then
        chronik.bekannt[p.id] = true
        chronik_zeile("P", p.id, p.name, p.nation:rule_name(), p:is_human() and 1 or 0,
                      chronik_fremd(p) and 1 or 0, chronik.bereit[1] and 1 or 0)
      end
      if not chronik_fremd(p) then
        local buerger, unruhig, techs, n, eigene = 0, 0, 0, 1, {}
        for c in p:cities_iterate() do
          buerger = buerger + c.size
          if c:is_unhappy() then unruhig = unruhig + 1 end
        end
        while true do
          local t = find.tech_type(n)
          if not t then break end
          if p:knows_tech(t) then techs = techs + 1 end
          n = n + 1
        end
        for _, g in ipairs(wunder) do
          if p:has_wonder(g) then eigene[#eigene + 1] = g:rule_name() end
        end
        local liste = table.concat(eigene, "_-_")
        if liste ~= (chronik.wunder[p.id] or "") then
          chronik.wunder[p.id] = liste
          chronik_zeile("O", p.id, liste)
        end
        local ok, f = pcall(function()
          local t = p:researching()
          return type(t) == "string" and t or t:rule_name()
        end)
        local reg = p.government and p.government:rule_name() or ""
        chronik_zeile("S", p.id, p.is_alive and 1 or 0, p:civilization_score(), buerger, p:num_cities(),
                      techs, p:num_future_techs(), #eigene, p:gold(), p:num_units(), p:culture(), unruhig,
                      chronik.gebaut[p.id] or 0, chronik.verloren[p.id] or 0, chronik.angriffe[p.id] or 0,
                      ok and f or "", reg)
        if chronik.regierung[p.id] and chronik.regierung[p.id] ~= reg and p.is_alive then
          chronik_zeile("E", "R", p.id, reg)
        end
        chronik.regierung[p.id] = reg
        if not p.is_alive and not chronik.tot[p.id] then chronik_zeile("E", "X", p.id) end
        chronik.tot[p.id] = not p.is_alive
      end
    end
    chronik.bereit[1] = true
  end

  -- Weltkarte (0 = Wasser, 1 = Land) und schon vorhandene Staedte, einmal zu Beginn
  function chronik_karte()
    local zeilen, breite = {}, 0
    for f in whole_map_iterate() do
      zeilen[f.y] = zeilen[f.y] or {}
      zeilen[f.y][f.x] = f.terrain:class_name() == "Oceanic" and "0" or "1"
      breite = math.max(breite, f.x)
    end
    for y, z in pairs(zeilen) do
      local t = {}
      for x = 0, breite do t[#t + 1] = z[x] or "0" end
      chronik_zeile("M", y, table.concat(t))
    end
    for p in players_iterate() do
      for c in p:cities_iterate() do chronik_zeile("E", "H", p.id, c.name, c.tile.x, c.tile.y) end
    end
  end

  function chronik_runde() chronik_stand() end
  function chronik_stadt(c) chronik_zeile("E", "G", c.owner.id, c.name, c.tile.x, c.tile.y) end
  function chronik_gebaeude(g, c)
    if g:is_great_wonder() then chronik_zeile("E", "W", c.owner.id, g:rule_name(), c.name) end
  end
  function chronik_verlust(c, g, grund)
    if g:is_great_wonder() then chronik_zeile("E", "L", c.owner.id, g:rule_name(), c.name) end
  end
  function chronik_technik(t, p, quelle)
    if not t or chronik_fremd(p) then return end
    local erster = 1
    for q in players_iterate() do
      if q.id ~= p.id and q:knows_tech(t) then erster = 0 end
    end
    chronik_zeile("E", "T", p.id, t:rule_name(), quelle or "", erster)
  end
  function chronik_wechsel(c, alt, neu, grund) chronik_zeile("E", "C", neu.id, c.name, alt.id, grund or "", c.tile.x, c.tile.y) end
  function chronik_zerstoert(c, alt, feind) chronik_zeile("E", "D", alt.id, c.name, feind and feind.id or "", c.tile.x, c.tile.y) end
  function chronik_einheit(u) chronik_plus("gebaut", u.owner) end
  function chronik_gefallen(u, p, grund) if grund == "killed" then chronik_plus("verloren", p) end end
  function chronik_angriff(a, u, feld)
    local n = a:rule_name()
    if not (n:find("Attack") or n:find("Bombard")) then return end
    local gegner
    for v in feld:units_iterate() do gegner = v.owner break end
    if not gegner or gegner.id == u.owner.id then return end
    chronik_plus("angriffe", u.owner)
    if u.owner.nation:rule_name():find("Animal") or gegner.nation:rule_name():find("Animal") then return end
    -- Einen Kampf zwischen zwei Voelkern nur melden, wenn 15 Runden Ruhe war
    local paar, r = math.min(u.owner.id, gegner.id) .. "/" .. math.max(u.owner.id, gegner.id), game.current_turn()
    if not chronik.kampf[paar] or r - chronik.kampf[paar] > 15 then
      chronik_zeile("E", "K", u.owner.id, gegner.id)
    end
    chronik.kampf[paar] = r
  end
  function chronik_unglueck(d, c) chronik_zeile("E", "U", c.owner.id, d:rule_name(), c.name) end
  function chronik_bombe(feld, p) chronik_zeile("E", "N", p.id) end

  signal.connect("turn_begin", "chronik_runde")
  signal.connect("city_built", "chronik_stadt")
  signal.connect("building_built", "chronik_gebaeude")
  signal.connect("building_lost", "chronik_verlust")
  signal.connect("tech_researched", "chronik_technik")
  signal.connect("city_transferred", "chronik_wechsel")
  signal.connect("city_destroyed", "chronik_zerstoert")
  signal.connect("unit_built", "chronik_einheit")
  signal.connect("unit_lost", "chronik_gefallen")
  signal.connect("action_started_unit_units", "chronik_angriff")
  signal.connect("disaster_occurred", "chronik_unglueck")
  signal.connect("nuke_exploded", "chronik_bombe")
  chronik_stand()
  chronik_karte()
end
