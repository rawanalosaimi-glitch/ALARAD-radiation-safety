# 01. Game Design Document

All numbers are **starting values for tuning**. They are fictional game units, not Gy, and are not clinically meaningful.

## 1. Vision

**Genre:** 3D arena shooter with a spatial-puzzle core. **Session:** 4–6 minute missions. **Platform:** desktop browser, keyboard and mouse.

**Player fantasy:** you are the most precise weapon ever built, operating where a careless shot does as much harm as the enemy.

**Pillars.** A feature that serves none of these gets cut.

1. **Depth is the skill.** Aiming in most shooters is 2D. Here it's direction *and* depth.
2. **Restraint feels powerful.** A perfect shot gets the biggest visual and audio payoff in the game. Spraying feels cheap.
3. **The enemy learns.** The tumor visibly responds to how you play.

**Tone.** Many players will have been affected by cancer. The patient is never the joke, never dies on screen and is never blamed. Failure reads "Treatment paused", not "Patient lost". Damage is shown as light and dissolution, with no gore. A permanent credits line says the game is fiction and not medical information.

### Story

The *Lumen* is a microscopic guide vessel. It doesn't carry a reactor: it **steers external beams** from inside the body, which is why its shots pass through tissue and why every shot has a cost to the patient.

Dr. Layan Haddad runs the mission from outside. NOVA flies with you. Early missions look routine, but the tumors share a signature: each one already knows how the last one was beaten. All of them descend from a single dormant cell, **Cell Zero**, which has been learning from every treatment. The final mission is a hunt for that one cell among hundreds of healthy ones.

This story explains the AI feature: the tumor adapts to you because the plot says it does.

## 2. Core gameplay loop

**Second to second (3–8 s):** spot a cluster → move to a clean angle → pick a weapon shape → dial the depth → fire → dodge the response.

**Minute to minute:** clear a colony → its behavior changes (it divides, flees, disguises itself or cuts its oxygen) → reposition → use Pulse or Scan → next colony → boss.

**Mission to mission:** debrief → score, stars, XP → NOVA explains what the tumor learned → choose an upgrade → face the evolved tumor, or play today's challenge.

**Resources**

| Resource | Behavior |
|---|---|
| **Flux** | Weapon energy. Recharges in about 6 s when not firing. Sets combat rhythm. |
| **Dose budget** | Total flux allowed for the mission. Going over drains score and Stability, but weapons keep working. |
| **Tissue integrity** | Percentage of healthy cells alive. Each cell shrugs off damage below a tolerance and recovers over ~8 s. |
| **Patient stability** | The lose condition. Falls with tissue loss, critical-structure hits, ship loss and tumor growth. |
| **Hull** | Ship health. At zero you respawn after 3 s and lose 15 Stability. |

**Why angles matter.** One cell can absorb 40 damage and recover, but 100 kills it. Firing six photon shots down one path kills the tissue in front. Splitting them over four paths barely harms it. In the balance model, tissue loss for a deep single target drops from 9.9 cells down one line to 1.3 across four angles. The shapes differ slightly, but the effect is clear, and it comes from the simulation with no scripted bonus. It mirrors why real radiotherapy uses multiple beam angles.

## 3. Controls

| Input | Action |
|---|---|
| Mouse | Aim (pointer lock) |
| W A S D | Fly forward, back and sideways |
| Space / Ctrl or C | Up / down |
| **Mouse wheel**, or Q / E | **Dial beam depth** |
| Left mouse | Fire (hold for photon and electron, charge and release for proton and carbon) |
| **Right mouse (hold)** | **Beamline View** |
| 1 2 3 4 | Weapon |
| Shift | Dash (brief invulnerability, 2.5 s cooldown) |
| F | Scan pulse: reveals density, disguises and critical structures |
| R | Pulse: area burst earned by clean kills |
| V (hold) | Talk to NOVA (optional feature) |
| Esc | Pause and settings |

Ctrl+W closes a browser tab and can't be blocked reliably, so **C is the default for down** and Ctrl is opt-in.

**Flight model:** strafing flight with strong damping, no roll. Full six-degrees-of-freedom flight looks impressive and makes new players sick. The target is full speed in 0.15 s and a stop in 0.2 s.

**Beamline View** is the signature interface. The ship slows, and the beam's path appears as a glowing line through the tissue. Every cell on it is tinted by the damage the shot *would* do: red for tumor, amber for healthy cells in danger, white for critical structures. The energy curve is drawn along the beam. Physics becomes something you read at a glance.

**Aim assistance:** the depth dial snaps lightly to a cell under the reticle and rings when it's right. It snaps to *geometric* distance, so in lung or bone, where density shifts the true depth, the player has to correct. Assistance strength is a setting, and is fixed in ranked modes.

**Accessibility (MVP):** remappable keys, subtitles, reduced flashing and shake, and shape-coded cells so that red/green is never the only signal.

## 4. Weapons

Each beam is defined by a depth–damage curve. `d` is depth weighted by tissue density, and `R` is the depth the player dialed.

| | **HELIOS** (photon) | **ARC** (electron) | **BRAGG** (proton) | **HADRON** (carbon) |
|---|---|---|---|---|
| Feel | Rapid lance | Wide, short crackling cone | Charged shot that detonates at depth | Slow, huge, terrifying |
| Shape | Builds up, then fades through everything | Flat, then stops at ~9 units | Low entry, sharp peak at `R`, **nothing beyond** | Lowest entry, sharpest peak, **small tail beyond** |
| Peak damage | 26 | 56 | 80 | 210 |
| Flux per shot | 2 | 1.5 | 6 | 18 |
| Time per shot | 0.20 s | 0.25 s | 0.55 s | 1.40 s |
| Damage to hypoxic cells | 40% | 40% | 45% | 90% |
| Best at | Long tumor columns, crossfire | Surface sheets | Targets in front of critical tissue | Hypoxic cores |
| Bad at | Anything with tissue behind it | Anything deep | Wide or hypoxic masses | Many small targets, critical tissue just behind |
| Unlock | Skin | Skin | Lung (Brain in the full campaign) | The Last Cell |

### Is any weapon dominant?

Tested with [`balance/balance-model.mjs`](balance/balance-model.mjs), which fires each weapon down six simplified tissue lines and combines time, flux and harm into one cost (lower is better):

| Situation | Photon | Electron | Proton | Carbon |
|---|---|---|---|---|
| Shallow patch, 3 wide | 99.5 | **18.7** | 36.6 | 55.5 |
| Deep, critical structure behind | 58.8 | – | **8.9** | 9.8 |
| Long tumor column | **11.8** | – | 36.8 | 48.9 |
| Deep, four open angles | 9.6 | – | **4.1** | 6.2 |
| Deep hypoxic core | 45.8 | – | 44.3 | **22.3** |
| Hypoxic, critical behind | 67.8 | – | 40.3 | **37.4** |

Every weapon still wins somewhere when any one weapon's damage changes by ±15%.

The first draft **failed** this test. Carbon beat proton at proton's own specialty, and electrons won nothing. Two fixes followed: critical structures now barely recover (tolerance 10 instead of 40), which makes carbon's tail matter, and electrons became stronger and shorter. The last row is deliberately almost a tie, because it's meant to be a hard choice.

This is a one-dimensional paper model with cost weights I chose. It shows the numbers are a sane start, **not** that combat is fun or balanced in 3D.

### Scientific assumptions

| Game idea | Real basis | What is simplified or invented |
|---|---|---|
| Photon builds up, then fades | 6 MV beams peak at about 1.5 cm, which spares skin [1] | Rates are tuned for play |
| Electrons stop early | Clinical electrons treat roughly 1–6 cm deep, with rapid falloff and little surface sparing [2] | Cone shape, range |
| Proton Bragg peak, nothing beyond | Protons deposit most energy near the end of their range [3] | Neutrons and range uncertainty are ignored |
| Carbon peak plus tail | Nuclear fragments travel past the peak, and biological effectiveness is higher near the end of range [4] | Effect folded into one damage number |
| Hypoxic armor, carbon resists it | Low oxygen raises resistance to photons, less so for carbon. **The size of the benefit varies between studies** [5] | 90% vs 40% exaggerates the difference |
| Density shifts depth | Range depends on the density along the path | One density value per region |
| Healthy cells recover | Normal tissue repairs sublethal damage; the reason for fractionation | Real repair takes hours, not 8 seconds |
| Critical structures | Some organs fail if a small part is overdosed | A single low tolerance |
| Ship, enemies, voices, evolving tumor "intelligence" | None | Pure fiction |

**Deliberate fudge:** beam depth is a centimeter-scale effect, and the ship is microscopic. The two scales don't fit together. The game treats depth as abstract "units" and never shows centimeters.

As a radiation professional, you should review this table before release. I haven't had it checked by a medical physicist.

**Sources.** I worked from search extracts and abstracts, not full papers.
[1] The 1.5 cm figure appeared in several PubMed Central search extracts. I haven't pinned it to one paper, so it needs a proper citation from you.
[2] IAEA *Radiation Oncology Physics* handbook slides, chapter 8, and [Electron therapy](https://en.wikipedia.org/wiki/Electron_therapy).
[3] Newhauser & Zhang 2015, [The physics of proton therapy](https://pubmed.ncbi.nlm.nih.gov/25803097/).
[4] [Physics and biomedical challenges of cancer therapy with accelerated heavy ions](https://pmc.ncbi.nlm.nih.gov/articles/PMC7612063/), [PMC5483885](https://pmc.ncbi.nlm.nih.gov/articles/PMC5483885).
[5] [PMC4240637](https://pmc.ncbi.nlm.nih.gov/articles/PMC4240637/) and [PMC7603235](https://pmc.ncbi.nlm.nih.gov/articles/PMC7603235/), which give different estimates.

## 5. Enemies

| Enemy | Behavior | What it asks of the player |
|---|---|---|
| **Drifter** | Clusters, swarms when shot | Basic aim |
| **Divider** | Swells for 6 s, then splits in two | Prioritize |
| **Spiker** | Fires at the ship, keeps its distance | Move while dialing depth |
| **Hypoxic core** | Armored center of a mass | Switch weapon |
| **Feeder** | Grows a vessel that speeds up nearby cells | Cut the supply first |
| **Mimic** | Looks healthy until scanned; its pulse is slightly out of rhythm | Scan, observe |
| **Seeder** | Runs for the arena edge to start a new colony | Intercept |

The MVP needs all except Seeder. Each enemy is a small state machine with weighted choices. This is ordinary game AI and will be described that way.

Healthy tissue is also active: it pulses, leans away from danger, and brightens when you clear the tumor beside it. Players protect things that respond to them.

## 6. Levels

### MVP

**1. First Contact: Skin.** *Mechanic: surface and depth.*
Broad layered sheets, with bright shallow tumors above and roots below. Teaches movement, then ARC on surface patches, then HELIOS on the roots, then angles.
- First tumor kill within 45 seconds of pressing Play.
- **Boss: MARGIN.** A spreading sheet whose true edge is invisible. Destroying the visible part isn't enough: scan, find the edge and clear it all in one push, or it regrows. (Real idea: treating a margin beyond the visible tumor.)

**2. Breathless: Lung.** *Mechanic: everything moves, and density lies.*
The whole arena inhales and exhales on a 5 s cycle, with music locked to it. Air pockets make beams travel **deeper** than dialed. Tumors drift out of alignment as the lung expands, so good players learn to fire at the still point of the exhale.
- Unlocks BRAGG. Introduces Feeders.
- **Boss: TIDE.** Attaches to the airway and holds the breath at the wrong moment, breaking the rhythm the player has learned.
- This is the best level for the video.

**3. The Last Cell: finale.** *Mechanic: it knows you.*
- Unlocks HADRON. Introduces hypoxic cores and Mimics.
- **Phase 1, Memory:** adaptations are picked from your campaign record. If you relied on photons, it grows hypoxic armor. If you always attacked from one side, it shields that side. (The ranked version uses one fixed set of adaptations for everyone.)
- **Phase 2, Collapse:** the arena closes in and healthy tissue is caught inside the boss.
- **Phase 3, One Shot:** silence. Cell Zero hides among about 200 identical healthy cells. The pulse is wrong in just one. You have a single HADRON charge.
- Missing doesn't fail the mission. It costs score and the cell hides again.

### Next in line

**4. Neural War: Brain.** *Mechanic: structures you must not touch.* Glowing nerve tracts thread through every shot line. Clipping one scrambles your HUD and controls for 3 s. Signals travel along the tracts and briefly open safe firing windows. **Boss: LATTICE**, which grows along the tracts and uses them as cover.

### Design only

**5. Deep Core: Liver.** *Mechanic: volume, not perfection.* Healthy tissue regrows quickly, so losses are affordable as long as enough total volume survives. The tumor regrows too. Blood currents push the ship and carry Seeders. **Boss: REGENT**, which can only be beaten by outpacing its regrowth.

**6. Bone Fortress.** *Mechanic: walls that eat range.* Dense struts pull the beam **shorter** than dialed, the reverse of Lung. Enemies tunnel new gaps, opening and closing sight lines. **Boss: WARDEN**, which rebuilds its armor from the walls it breaks.

### Modes

| Mode | Rules | Leaderboard |
|---|---|---|
| Campaign | Adaptive Director on | Stars and XP only |
| **Daily Challenge** | One fixed scenario for everyone, standard loadout, no Director, unlimited attempts, best counts | Daily, weekly |
| Weekly | Sum of your best 5 dailies of 7 | Weekly |
| **Evolution Protocol** | Endless run against tumors designed to counter you | Generations survived, personal best only |
| Global | Fixed-seed ranked version of each level, standard loadout | Per level, all-time |

**For judges:** Daily is open from the first screen, and level select offers "unlock everything". Someone with ten minutes must not have to earn access to the best parts.

## 7. Scoring and progression

### Formula (maximum 12,000)

```
support = 2500·Healthy + 1500·Precision + 1000·Modality
        + 1000·Efficiency + 500·Tempo + 2000·CleanStreak
score   = 2500·T + 1000·Boss + support·T² − 400·criticalHits(max 5) − overexposure
```

| Term | Meaning |
|---|---|
| T | Share of the tumor destroyed |
| Healthy | Tissue integrity, scaled so 60% = 0 and 100% = 1 |
| Precision | Damage landed on tumor ÷ all damage deposited |
| Modality | How close each kill came to the best weapon for that exact shot, calculated from the four curves |
| Efficiency | Full at or below par flux, zero at 3× par |
| CleanStreak | Longest run of kills without killing a healthy cell, against the mission par |
| Overexposure | 1000 per 1× par above 1.5× par |

**T² is the anti-exploit.** Without it, refusing to fire keeps tissue perfect and earns thousands of points.

| Assumed profile | Score | Stars |
|---|---|---|
| Never fires | 0 | 0 |
| Quits halfway | 2,634 | 0 |
| Sprays photons | 3,025 | 1 |
| New player, first clear | 6,089 | 1 |
| Fast but careless | 8,538 | 2 |
| Competent | 8,650 | 2 |
| Slow perfectionist | 10,513 | 3 |
| Expert | 11,008 | 3 |

Speed is intentionally worth less than care. The profile inputs are my assumptions, so the thresholds need real playtest data.

**Stars:** ★ clear the boss · ★★ 6,500 and 80% integrity · ★★★ 9,000 and 92% integrity.
**Ties:** higher integrity, then less flux, then earlier submission.

### Progression

- **XP** = score ÷ 10 + 150 per star + 500 for a first clear. Failed runs earn XP for the damage done.
- **Ranks (10):** Cadet, Operator, Specialist, Navigator, Precisionist, Beam Master, Vanguard, Sentinel, Luminary, Zero. In the model, an improving player reaches rank 5 on mission 6 and rank 9 on mission 24. That's quick because judges play briefly.
- **Upgrades are trade-offs, not raw power.** Examples: *Long Charge* (BRAGG +25% damage, slower), *Tight Cone* (ARC reaches further, narrower), *Ghost Dash* (longer dash, weaker hull). Two slots.
- **Ranked modes ignore upgrades**, so progression never buys leaderboard position.
- **Achievements (12 in the MVP):** including *One Shot*, *Do No Harm* (100% integrity), *Crossfire* (kill from four angles) and *Exhale* (10 kills at the still point).

## 8. Visual and audio direction

**Concept: "a cathedral made of light".** Not a wet, realistic body interior. Tissue is translucent glass lit from within, against deep black. Light *is* the damage model, so the prettiest thing on screen is also the most informative.

| Element | Color | Shape and motion |
|---|---|---|
| Void | `#03060F` → `#0A1430` | Slow drifting particles |
| Ship and HUD | Cyan `#35E0FF`, blue `#2F6BFF` | Thin precise lines |
| Healthy | Teal `#1FD6A8` | Smooth spheres, calm shared pulse |
| Tumor | Crimson `#FF2E4D` | Spiked, irregular, jittering pulse |
| Hypoxic | Near-black violet, red rim | Absorbs light |
| Critical | Warm white `#FFF1D0` | Flowing strands |

**Per level:** Skin is amber light through layered sheets. Lung is a vast pale-blue space that expands and contracts. The Last Cell drains to monochrome, until one red point remains.

**HUD:** no panels or dashboards. Depth is an arc beside the reticle, flux is a ring around it, and Stability is a heartbeat line at the screen edge that you also hear. Score appears only when it changes.

**Impact feedback:** a perfect BRAGG shot gives 60 ms of hit-stop, a bloom at the peak, a low thump and a glassy ring. A shot that kills healthy cells is dull and quiet. Players learn the scoring by ear.

**Audio**
- **Adaptive music in layers** (calm, combat, boss), quantized to the level's biological pulse: heartbeat for Skin, breath for Lung, near silence for the finale.
- **Voices:** NOVA (precise, dry, warmer as the campaign goes on), Dr. Haddad (human, tired, kind), Cell Zero (a whisper assembled from phrases, heard only in the finale).
- NOVA speaks at most once every 6 s in combat, and critical warnings interrupt.

**Assets:** cells, tissue and effects are procedural geometry and shaders, which keeps them original, small to download and safe on licensing. The ship is a custom model. Every external asset is logged in `ASSETS.md` with source and license. The organizer says characters, art, maps, music or code from games you don't hold rights to lead to disqualification.
