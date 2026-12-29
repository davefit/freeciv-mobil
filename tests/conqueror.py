"""CivConqueror: an aggressive variant of CivPlayerOne that wants to rule the world.

Grow first, raise an army, then take one neighbour after the other. Everybody else is kept quiet
with treaties until it is their turn (betrayal), and the enemies of the current victim get
embassies, technology and alliance offers (playing them off against each other).
Fair play: it only knows what the server shows to every player. Land wars only, no ships yet.
Usage and environment as in mitspieler.py, plus KARTE=kontinent for maps with large land masses.
"""
import asyncio, collections, os, sys
import mitspieler as base

ATTACKERS = ["Howitzer", "Artillery", "Armor", "Cannon", "Cavalry", "Catapult", "Dragoons", "Knights",
             "Elephants", "Legion", "Swordsmen", "Chariot", "Archers", "Horsemen"]     # best first
ATTACK, CONQUER = 45, 51
WAR_FROM = int(os.environ.get("WAR_FROM", "90"))    # raise the army from this turn on; earlier wars cost too many settlers
GROUP = int(os.environ.get("GROUP", "8"))           # start a campaign with this many attackers
base.PARAMS.update(city_target=int(os.environ.get("CITIES", "26")), guards=1, second_guard_turn=150, third_guard_turn=300, wonders_from=300)
base.GOVERNMENTS[:] = ["Communism", "Monarchy"]     # no war weariness, no senate
base.FORSCHUNG[:] = ["Bronze Working", "Alphabet", "Iron Working", "Ceremonial Burial", "Monarchy", "Currency",
                     "Mathematics", "Trade", "Feudalism", "Chivalry", "Philosophy", "Invention", "Gunpowder",
                     "Leadership", "Metallurgy", "Sanitation", "Railroad", "Industrialization", "Communism",
                     "Conscription", "Tactics", "Machine Tools", "Automobile", "Mobile Warfare", "Robotics"]


class Conqueror(base.Partie):
    builder = False                                 # the road network and caravans belong to CivPlayerOne

    def __init__(self):
        super().__init__()
        self.hidden = set()                         # army units, invisible for the inherited routines
        self.victim = None                          # player we want to conquer
        self.at_war = False
        self.relations = {}                         # (a, b) -> DS_*, as far as our embassies tell

    # ------------------------------------------------------------ connection
    async def send(self, pid, **k):
        if pid == 4:
            k["username"] = "civconqueror"
        elif pid == 10:
            k["name"] = "CivConqueror"
        await super().send(pid, **k)

    async def chat(self, text):
        await super().chat(text)
        if text.startswith("/set endturn") and os.environ.get("KARTE") == "kontinent":
            await super().chat("/set generator FRACTAL")
            await super().chat("/set landm 60")

    async def paket(self, p):
        n = p.get("pid")
        if n == 59:
            self.relations[p["plr1"], p["plr2"]] = self.relations[p["plr2"], p["plr1"]] = p["type"]
        elif n == 104 and self.at_war and p["counterpart"] == self.victim and p.get("other_accepted"):
            return await self.send(97, counterpart=p["counterpart"])       # no peace for the victim
        elif n in (25, 28, 27):
            text = p.get("message", "")
            if "Your attacking" in text:            # the server confirms every real attack
                self.zaehler["Attacks won" if "succeeded" in text else "Attacks lost"] += 1
            for word in ("You conquer", "You capture", "You destroy", "Your nation is thrust into civil"):
                if word in text:
                    self.zaehler[word] += 1
                    self.sag("WAR:", text[:140])
        await super().paket(p)

    def meine(self, was):
        return [x for x in super().meine(was) if was is not self.einheiten or x["id"] not in self.hidden]

    # ------------------------------------------------------------ what we know
    def army(self):
        return [e for e in base.Partie.meine(self, self.einheiten) if self.ist(e, *ATTACKERS)]

    def continent(self, tile):
        return self.felder.get(tile, {}).get("continent", 0)

    def foreign_cities(self):
        """Known foreign cities that can be reached by land from one of our cities."""
        land = {self.continent(s["tile"]) for s in self.meine(self.staedte)} - {0}
        return [s for s in list(self.staedte.values()) if "tile" in s and s.get("owner") not in (self.ich, None)
                and self.continent(s["tile"]) in land]

    def distance_home(self, tile):
        return min((self.abstand(tile, s["tile"]) for s in self.meine(self.staedte)), default=99)

    def choose_victim(self):
        """The closest and weakest neighbour; stay with the current one while it has cities in reach."""
        cities = collections.defaultdict(list)
        for s in self.foreign_cities():
            cities[s["owner"]].append(s)
        if self.victim in cities:
            return self.victim
        cost = {o: min(self.distance_home(s["tile"]) for s in l) + 2 * len(l) for o, l in cities.items()}
        return min(cost, key=cost.get, default=None)

    def target_city(self):
        own = [s for s in self.foreign_cities() if s["owner"] == self.victim]
        return min(own, default=None, key=lambda s: self.distance_home(s["tile"]) + s.get("size", 1) / 2
                   - (0 if s.get("occupied", True) else 6))

    # ------------------------------------------------------------ diplomacy
    async def propose(self, nr, *clauses):
        await self.send(95, counterpart=nr)
        for giver, kind, value in clauses:
            await self.send(99, counterpart=nr, giver=giver, type=kind, value=value)
        await self.send(103, counterpart=nr)
        await asyncio.sleep(0.08)
        await self.send(97, counterpart=nr)

    async def verhandeln(self):
        """Keep everybody quiet except the victim, and help the enemies of the victim."""
        if self.runde % 6:
            return
        war, ds, clause = base.DS["WAR"], base.DS, base.CLAUSE
        known = self.technik()
        for nr, state in list(self.beziehung.items()):
            if nr == self.victim or state == ds["NO_CONTACT"] or not self.spieler.get(nr, {}).get("is_alive"):
                continue
            await self.propose(nr, (self.ich, clause["EMBASSY"], 0), (nr, clause["EMBASSY"], 0))
            if state in (war, ds["CEASEFIRE"]):
                # Peace throws our troops out of their land and may disband them, so leave first
                inside = any(self.felder.get(e["tile"], {}).get("owner") == nr for e in self.army())
                if state == war or not inside:
                    await self.propose(nr, (self.ich, clause["CEASEFIRE" if state == war else "PEACE"], 0))
            elif self.victim is not None and self.relations.get((nr, self.victim)) == war and state == ds["PEACE"]:
                await self.propose(nr, (self.ich, clause["ALLIANCE"], 0))
                theirs = self.forschung.get(nr, {}).get("inventions", [])
                gift = next((i for i in self.techs if i < len(theirs) and int(theirs[i]) == 1
                             and known.get(self.name(self.techs, i)) == 2), None)
                if gift is not None:
                    self.zaehler["Technology for the victim's enemies"] += 1
                    await self.propose(nr, (self.ich, clause["ADVANCE"], gift))

    def trade_partner(self, nr):
        return nr != self.victim and super().trade_partner(nr)

    async def declare_war(self):
        state = self.beziehung.get(self.victim)
        if state == base.DS["WAR"]:
            if not self.at_war:
                self.sag("WAR against", self.spieler.get(self.victim, {}).get("name"))
            self.at_war = True
            return True
        self.at_war = False
        if state in (base.DS["CEASEFIRE"], base.DS["PEACE"], base.DS["ALLIANCE"], base.DS["ARMISTICE"]) and self.runde % 2 == 0:
            self.zaehler["Treaties broken"] += 1
            self.sag("Breaking the treaty with", self.spieler.get(self.victim, {}).get("name"), "state", state)
            await self.send(105, other_player_id=self.victim, clause=base.DS["CEASEFIRE"])
        return False

    # ------------------------------------------------------------ war
    async def march(self, e, tile):
        """Go next to a tile, without stepping on it."""
        f = asyncio.get_running_loop().create_future()
        self.wege[e["id"]] = f
        await self.send(287, unit_id=e["id"], goal=tile)
        try:
            way = await asyncio.wait_for(f, 0.5)
        except asyncio.TimeoutError:
            self.wege.pop(e["id"], None)
            return False
        steps = way["dir"][:max(0, way.get("length", 0) - 1)]
        if not steps:
            return False
        orders = [{"order": 2 if d == -1 else 0, "activity": 16, "target": 0, "sub_target": 0,
                   "action": base.ACTION_COUNT, "dir": d} for d in steps]
        x, y = self.xy(tile)
        await self.send(73, unit_id=e["id"], src_tile=e["tile"], length=len(orders), repeat=False, vigilant=False,
                        orders=orders, dest_tile=way.get("dest", tile))
        return True

    async def strike(self, e, city):
        """Attack the city, or walk in when nobody defends it."""
        key = ("strike", e["id"], city["id"], self.runde)
        self.schlecht[key] += 1
        if self.schlecht[key] == 2 and self.einheiten.get(e["id"], {}).get("movesleft") == e.get("movesleft"):
            # Our order was ignored: note the situation once, then try to walk in
            self.zaehler["Ignored strikes"] += 1
            if self.zaehler["Ignored strikes"] <= 12:
                there = [(self.name(self.utypen, o["type"]), o.get("owner")) for o in list(self.einheiten.values())
                         if o.get("tile") == city["tile"]]
                self.sag("IGNORED", self.name(self.utypen, e["type"]), "on", self.art(e["tile"]), "moves", e.get("movesleft"),
                         "carried", e.get("transported"), "city", city.get("name"), "of", city["owner"], "war",
                         self.beziehung.get(city["owner"]), "occupied", city.get("occupied"), "units", there)
            await self.send(84, action_type=CONQUER, actor_id=e["id"], target_id=city["id"], sub_tgt_id=0, name="")
        elif city.get("occupied", True) or any(o.get("tile") == city["tile"] for o in list(self.einheiten.values())):
            await self.send(84, action_type=ATTACK, actor_id=e["id"], target_id=city["tile"], sub_tgt_id=0, name="")
            self.zaehler["Attacks"] += 1
        else:
            await self.send(84, action_type=CONQUER, actor_id=e["id"], target_id=city["id"], sub_tgt_id=0, name="")
        await asyncio.sleep(0.06)

    def front(self, units):
        """The city this group should take next: any enemy we are at war with, on the same land mass."""
        land = self.continent(units[0]["tile"])
        enemies = [s for s in self.foreign_cities() if self.continent(s["tile"]) == land
                   and self.beziehung.get(s["owner"]) == base.DS["WAR"] and self.schlecht["front", s["id"]] < 4]

        def cost(s):
            way = sum(self.abstand(e["tile"], s["tile"]) for e in units) / len(units)
            # A city of size 1 is destroyed instead of conquered, so prefer bigger ones
            return (way + (6 if s.get("size", 1) < 2 else 0) - (0 if s.get("occupied", True) else 5)
                    - (3 if s["owner"] == self.victim else 0))
        return min(enemies, key=cost, default=None)

    async def fight(self, units):
        """One land mass: close in together, then attack with the strongest unit first."""
        city = self.front(units)
        if not city:
            return False
        power = lambda e: self.utypen[e["type"]].get("attack_strength", 0) * e.get("hp", 10)
        near = [e for e in units if self.abstand(e["tile"], city["tile"]) <= 3]
        ready = len(near) >= min(3, len(units)) or not city.get("occupied", True)
        moved = False
        for attempt in range(3):
            for e in sorted(units, key=power, reverse=True):
                e = self.einheiten.get(e["id"])
                now = self.staedte.get(city["id"])
                if not now or now["owner"] == self.ich:
                    return True
                if not e or not e.get("movesleft"):
                    continue
                away = self.abstand(e["tile"], city["tile"])
                if e.get("hp", 10) < 0.4 * self.utypen[e["type"]].get("hp", 10) and away > 1:
                    continue                        # recover first
                if away <= 1:
                    if ready:
                        await self.strike(e, now)
                    moved = True
                elif (tile := self.blocker(e)) is not None:
                    self.zaehler["Attacks"] += 1    # clear the way first
                    self.schlecht["hit", e["id"], tile] += 1
                    self.zaehler["Way blocked by " + next((self.name(self.utypen, o["type"]) for o in list(
                        self.einheiten.values()) if o.get("tile") == tile), "?")] += 1
                    await self.send(84, action_type=ATTACK, actor_id=e["id"], target_id=tile, sub_tgt_id=0, name="")
                    moved = True
                elif attempt == 0:
                    moved = await self.march(e, city["tile"]) or moved
            await asyncio.sleep(0.12)
        if not moved and any(e.get("movesleft") for e in units):
            self.schlecht["front", city["id"]] += 1 # no way there, try another city next turn
        return True

    def blocker(self, e):
        """An enemy unit in the open right next to us that we can probably beat."""
        cities = {s.get("tile") for s in list(self.staedte.values())}
        mine = self.utypen[e["type"]].get("attack_strength", 0) * e.get("hp", 10)
        stacks = collections.defaultdict(int)
        for o in list(self.einheiten.values()):
            # Land units cannot hit ships; an order the server ignored twice will not work the third time
            if o.get("tile") is None or self.art(o["tile"]) in ("Ocean", "Deep Ocean", "Lake", None) \
                    or self.schlecht["hit", e["id"], o["tile"]] > 1:
                continue
            if (o.get("tile") is not None and o.get("owner") != self.ich and o["tile"] not in cities
                    and self.beziehung.get(o.get("owner")) == base.DS["WAR"] and self.abstand(e["tile"], o["tile"]) == 1):
                strength = self.utypen[o["type"]].get("defense_strength", 0) * o.get("hp", 10) * 1.5
                stacks[o["tile"]] = max(stacks[o["tile"]], strength)
        tile = min(stacks, key=stacks.get, default=None)
        return tile if tile is not None and stacks[tile] <= mine else None

    async def campaign(self):
        army = self.army()
        self.victim = self.choose_victim()
        if self.victim is not None and len(army) >= (2 if self.at_war else GROUP):
            await self.declare_war()
        if self.runde % 25 == 0:                    # blocked fronts may be open again
            for key in [k for k in self.schlecht if k[0] == "front"]:
                del self.schlecht[key]
        groups = collections.defaultdict(list)
        for e in army:
            groups[self.continent(e["tile"])].append(e)
        idle = []
        for units in groups.values():
            if len(units) < 2 or not await self.fight(units):
                idle += units
        await self.gather(idle)

    async def gather(self, army):
        """Collect the army in the own city closest to the victim."""
        goal = self.target_city() if self.victim is not None else None
        own = self.meine(self.staedte)
        if not own or not goal:
            return
        camp = min(own, key=lambda s: self.abstand(s["tile"], goal["tile"]))
        for e in army:
            if e.get("movesleft") and e["tile"] != camp["tile"] and self.continent(e["tile"]) == self.continent(camp["tile"]):
                await self.gehe(e, camp["tile"])

    async def ziehen(self):
        self.hidden = {e["id"] for e in self.army()}
        await super().ziehen()
        await self.campaign()

    async def bauen(self):
        self.hidden = {e["id"] for e in self.army()}
        self.planned = 0
        await super().bauen()

    def waehle_bau(self, s, wachen, siedler, arbeiter):
        if self.unruhe(s) and wachen:               # a city in disorder produces nothing, calm it first
            owned = {self.name(self.bauten, i) for i in self.bauten if base.bit(s.get("improvements"), i)}
            calm = {self.name(self.bauten, i): i for i in self.bauten if base.bit(s.get("can_build_improvement"), i)}
            for n in ("Temple", "Marketplace", "Colosseum", "Cathedral"):
                if n in calm and n not in owned:
                    return base.GEBAEUDE, calm[n]
        plan = super().waehle_bau(s, wachen, siedler, arbeiter)
        if self.runde < WAR_FROM or not self.foreign_cities() or wachen < self.soll_wachen(s["tile"]) or self.unruhe(s):
            return plan
        if plan and plan[0] == base.EINHEIT and self.runde < 2 * WAR_FROM and self.planned > 1:
            return plan                             # keep some settlers and workers coming early on
        if len(self.hidden) + self.planned >= 2 * len(self.meine(self.staedte)) + 2:
            return plan
        can = {self.name(self.utypen, i): i for i in self.utypen if base.bit(s.get("can_build_unit"), i)}
        kind = next((can[n] for n in ATTACKERS if n in can), None)
        if kind is None:
            return plan
        self.planned += 1
        return base.EINHEIT, kind

    async def zug(self):
        await super().zug()
        if self.runde % 20 == 0:
            self.sag(f"Army {len(self.army())}, victim {self.spieler.get(self.victim, {}).get('name')}, war {self.at_war}, "
                     f"cities in reach {len(self.foreign_cities())}, attacks won {self.zaehler['Attacks won']}, "
                     f"lost {self.zaehler['Attacks lost']}, ordered {self.zaehler['Attacks']}")


if __name__ == "__main__":
    base.AUS.mkdir(parents=True, exist_ok=True)
    base.konstanten()
    sys.exit(0 if asyncio.run(Conqueror().spielen()) else 1)
