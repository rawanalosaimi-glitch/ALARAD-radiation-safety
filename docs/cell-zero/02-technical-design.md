# 02. Technical Design

## 1. AI architecture

### What is and isn't AI

This table goes into the README almost unchanged. The organizer requires every tool and model used, and what it did, to be named there.

| System | Real technique | May we call it a trained or generative model? |
|---|---|---|
| Enemy behavior | State machines, weighted choices | **No.** Game AI |
| AI Director | Rule-based controller | **No.** Adaptive rules |
| Tumor compiler | Seeded procedural generation | **No.** Procedural |
| Solvability bot | Scripted player running the real simulation | **No.** Automated search |
| Tumor Architect | LLM producing a constrained design | **Yes**, generative AI |
| NOVA debrief and coach | LLM text | **Yes**, generative AI |
| Voices | ElevenLabs | **Yes**, generative AI |
| Machine learning trained by us | None planned | We have no player data to train on. Claiming otherwise would be false |

### Evolution Protocol: the flagship

```
mission ends
  → sim produces a telemetry summary (≈40 numbers, no personal data)
  → server asks the LLM: "design a tumor that counters this player"
  → LLM returns TumorSpec JSON, constrained by a schema
  → server validates: schema, value limits, gene budget
  → tumor compiler + seed → concrete level
  → bot plays it headlessly: is it winnable in reasonable time?
  → pass: play it.  Fail: repair rules, then a hand-written counter
  → NOVA says what the tumor learned, and why
```

The LLM never places cells or writes code. It picks from a menu of **genes** within a point budget:

```jsonc
{
  "name": "The Patient Wall",
  "genes": [                       // total cost ≤ budget for this generation
    { "id": "hypoxic_core", "level": 2 },
    { "id": "critical_shield", "level": 1, "facing": "player_favored" }
  ],
  "layout": "ring",                // from an approved list
  "counterReason": "photon_overuse",
  "novaLine": "It has seen your photon lance. The core has stopped breathing oxygen."
}
```

**Why an LLM and not just rules?** A lookup table can pick one counter. The LLM combines several signals into a themed design and explains it in words that match what the player did. The fallback *is* a lookup table, so we can compare both honestly. **If playtesters can't tell the difference by 20 January, the LLM's role should shrink to narration**, and we should say so.

**Text safety:** `novaLine` is length-limited, filtered and checked against the actual genes before it's spoken, so NOVA can't describe armor that isn't there. No player-typed text reaches the prompt.

### AI Director (campaign only)

- **Inputs:** recent hull loss, accuracy, integrity, time since last kill. Sampled each second.
- **Outputs:** spawn interval, group size, aggression, lull timing. Bounded to ±25% of the level's baseline.
- **Rules:** never punishes a good streak instantly, never changes enemy health mid-fight, and gives a lull after intense moments.
- It runs inside the simulation from simulation state only, so runs stay replayable.

### Daily tumors

The LLM drafts scenarios **offline**. Each goes through the same compiler and bot, a person approves it, and it's frozen in a table by date. Everyone gets the same level, and the leaderboard has no runtime AI dependency. We prepare 45 days ahead so judging is covered.

### Choosing the LLM

| | Claude Opus 5.6 (default) | Claude Haiku 5.5 (budget option) |
|---|---|---|
| Price per million tokens, in / out | $4 / $20 | $0.10 / $0.50 |
| Estimated cost per debrief + evolution call* | ~$0.03 | ~$0.001 |
| 2,000 calls | ~$70 | ~$2 |

*Assumes ~3,500 input and ~1,000 output tokens, without caching. Not measured.*

The model name is server configuration, so switching is a one-line change. I recommend starting on Opus 5.6 at low effort, then comparing both on 30 recorded telemetry samples. Opus 5.6 requires 30-day data retention by the provider, which is one more reason to send only anonymous numbers.

### Latency, cost and failure

| Concern | Approach |
|---|---|
| Real-time loop | AI is **never** called or awaited during combat |
| Waiting | The request starts at the boss's death. The score animation (~6 s) hides it |
| Hard timeout | 8 s for LLM, 3 s for first audio, then fallback |
| LLM fails, refuses or returns bad JSON | Rule-based counter + template text |
| Voice fails | Subtitle plus a pre-recorded generic line |
| Cost | Per-player and global daily caps, a kill switch, and output token limits |
| Caching | Audio stored by hash of voice + text + model. Prompt caching for the fixed system prompt, if it's long enough to qualify |

With every AI service down, the game remains fully playable. This will be an automated test.

## 2. ElevenLabs integration

| Layer | Use | When generated | Tier |
|---|---|---|---|
| **1. Performed lines** | ~250 campaign lines and combat barks, three voices | Build time, reviewed by ear, shipped as files | Essential |
| **2. Live debrief** | NOVA voices the LLM's analysis of *your* run | Streamed through our server, cached | Essential |
| **3. Sound effects and music layers** | Weapons, ambience, boss stems | Build time, then edited | Important |
| **4. Talk to NOVA** | Hold V: *"NOVA, mark the hypoxic cells."* | Live voice agent | Optional |

**Layer 4 is the strongest showcase**, because speech becomes a game control. The agent gets four tools: `scan`, `mark(type)`, `shield` and `status`. They trigger abilities that also exist on keys, with the same cooldowns, so voice is never an unfair advantage. They enter the simulation as ordinary inputs, so replays still work. It's off in ranked modes, needs an explicit microphone prompt, and is capped at 3 minutes per player per day.

It's optional because it depends on microphone permission, network and quota, and it can't rescue a game that isn't fun.

**Voice direction:** record a small set first and audition it in the game. NOVA needs at least three takes for frequent barks, because repetition is what makes game voices annoying.

**Plan and cost** (from search extracts of ElevenLabs pages; confirm before buying)
- The free tier has **no commercial license and requires attribution**, so use a paid plan.
- Creator, about $22/month with roughly 100–121k credits, should cover 250 lines × 70 characters × ~3 takes ≈ 53k characters, plus effects. Starter (~$6, 30k) wouldn't.
- Live voice agents: about $0.08/minute.
- Live debrief: about 300 characters. At a third-party quoted $0.05 per 1,000 characters, that's roughly $0.015 each.
- **Not verified:** license terms for shipping generated *music* and *sound effects* in a game. Check before Layer 3.
- Arabic is supported by the relevant models, which makes an Arabic NOVA possible later.

## 3. Stack decisions

| Proposed | Decision | Reason |
|---|---|---|
| TypeScript, Vite | **Accept** | Strict mode, fast builds |
| React | **Menus and overlays only** | Never re-renders during combat |
| React Three Fiber | **Reject; use Three.js directly** | The game has one large instanced scene driven by a separate simulation. R3F's component model adds a layer without helping, and mixes game state into the UI tree |
| Rapier | **Reject** | We need spheres, capsules and ray-through-many-cells queries. A spatial grid does that in a few hundred lines, with a smaller download and easier determinism |
| Supabase | **Accept** for Postgres and anonymous sign-in | Players must be able to post a score without an account |
| Supabase Edge Functions | **Reject** for validation | Replay checks are CPU-heavy, and edge runtimes limit CPU time |
| Hosting | **Vercel**: static site + Node functions in one place | One deploy, one origin. Its free Hobby plan is for personal, non-commercial use, so a prize contest is a gray area. Pro ($20/month) removes the doubt |
| Rendering | **WebGL2** | Widest support. WebGPU isn't worth the compatibility risk in a month |
| UI state / validation | Zustand / Zod | Small, standard |
| Tests | Vitest, Playwright | Unit, replay and browser |

## 4. Architecture

```
┌──────────────── Browser ────────────────┐      ┌───────── Server (Node functions) ────────┐
│ app (React: menus, debrief, settings)   │      │ /api/run/start    seed + run token       │
│   │                                     │      │ /api/run/submit   inputs → re-simulate   │
│ game (loop, input, camera, audio)       │ ───► │ /api/evolve       LLM → validate → bot   │
│   │            ▲ events                 │      │ /api/voice        TTS proxy + cache      │
│ render (Three.js, reads snapshots only) │      │ /api/leaderboard  read, cached           │
│   │                                     │      └──────┬───────────────┬───────────────────┘
│ ┌─▼──────── @cz/sim (pure TS) ────────┐ │             │ same package  │ keys stay here
│ │ fixed 60 Hz · seeded · no DOM/Three │◄┼─────────────┘               ▼
│ └─────────────────────────────────────┘ │      Supabase Postgres · Claude · ElevenLabs
└─────────────────────────────────────────┘
```

**The central rule:** `sim` imports nothing from any other layer. State + inputs → next state + events. The renderer reads snapshots and can't change the outcome. That gives us unit tests, replays, the solvability bot, server validation and headless balancing from one codebase.

### Determinism

Server validation only works if the browser and server calculate identical results.

- Fixed 60 Hz steps, with rendering interpolated between them.
- One seeded random generator with separate streams (spawns, AI, layout). `Math.random` and `Date` are banned in `sim` by a lint rule.
- **`Math.sin`, `Math.exp` and similar can give slightly different results in different browsers**, because the JavaScript standard allows approximation. `sim` will use its own lookup tables or polynomials built from basic arithmetic and `Math.sqrt`, which are exact.
- Mouse aim is rounded to a fixed grid before entering the simulation.
- CI will compare state hashes of recorded runs across Chromium, Firefox, WebKit and Node.

### Repository

```
cell-zero/                      (new repository, see 03 §4)
├── packages/
│   ├── sim/                    weapons, tissue, enemies, director, scoring, bot
│   ├── content/                levels, genes, waves, dialogue, dailies (data, not code)
│   └── protocol/               shared schemas: replay, TumorSpec, API
├── apps/web/
│   ├── src/{app,game,render,audio,services}
│   └── api/                    server functions
├── tools/                      voice generation, daily builder, balance runner
├── supabase/migrations/
├── tests/{replays,e2e}
├── ASSETS.md  README.md  LICENSE
```

### Data

| Table | Key fields |
|---|---|
| `profiles` | id, callsign, xp, rank |
| `runs` | id, profile, mode, seed, sim version, status (issued / verified / rejected), score, breakdown, replay |
| `dailies` | date, spec, seed, sim version |
| `unlocks` | profile, item |
| `ai_usage` | day, profile, kind, tokens or characters, cost |

Leaderboards are views over verified runs. Row-level security lets clients read public rows and **write nothing**: all writes go through the server.

Each score is tied to a `sim version`. Changing balance starts a new board, so the simulation must freeze before public dailies begin.

## 5. Security and anti-cheat

| Threat | Defense | Tier |
|---|---|---|
| Fake scores | Client sends **inputs, not scores**. Server replays them and calculates the score | Essential |
| Replaying someone's run | Single-use run token bound to player, seed and mode, with expiry | Essential |
| Impossible inputs | Limits on turn rate, fire rate and tick count, and wall-clock time vs run length | Essential |
| Stolen API keys | Keys only on the server, secret scanning in CI, `.env` ignored | Essential |
| AI bill abuse | Voice endpoint accepts a **run ID, never free text**. Rate limits and spend caps | Essential |
| Mass fake accounts | Supabase allows 30 anonymous sign-ins per hour per IP by default. Add a CAPTCHA if abused | Important |
| Offensive callsigns | Word filter and length limit; generated names by default | Important |
| Aim-bots, slowed time | **Not fully preventable in a browser.** Flag statistical outliers and review the top 10 by hand | Accept |

**Validation cost:** a 5-minute run is 18,000 steps. At a target of 0.1 ms per step headless, that's about 2 s of CPU. If the real figure is higher, only runs that would enter the top 100 get a full replay, and others are marked unverified and hidden from the board.

**Shared-IP caution:** if judges sit behind one network, the anonymous sign-in limit could block them. Raise it before judging. Playing must never require sign-in.

**Privacy:** no email needed, no health questions, microphone only while V is held.

## 6. Performance targets

These are targets. Nothing has been measured.

| Metric | Target |
|---|---|
| Frame rate, recent integrated GPU, 1080p, Medium | 60 fps average, 1% lows ≥ 45 |
| Frame rate, mid-range dedicated GPU, High | 60 fps locked, up to 144 |
| Simulation step | ≤ 2 ms browser, ≤ 0.1 ms average headless |
| Draw calls / triangles | ≤ 150 / ≤ 1 M |
| Cells | 2,500 drawn (instanced), 400 active |
| First download | ≤ 8 MB, playable in ≤ 5 s at 50 Mbps |
| JavaScript | ≤ 600 KB gzipped at start |
| Memory | ≤ 500 MB, no growth over 30 minutes |
| Garbage-collection pauses | None above 4 ms in combat; pooled objects |

Quality adjusts itself: resolution scale first, then particles, then bloom. **Low must stay readable**, because we don't know what the judges will use.

My cloud environment has no real GPU, so **I can't measure real frame rates**. You and your testers will need to, using a built-in `?perf` overlay.

## 7. Testing and validation

| Layer | What | Gate |
|---|---|---|
| Unit | Curves, tolerance, scoring, genes, XP | Every commit |
| Property | Score never exceeds 12,000; more healthy damage never raises score; no weapon has negative damage | Every commit |
| Golden replays | Recorded runs give identical state hashes | Every commit |
| Cross-browser determinism | Same replay on three browser engines and Node | Every merge |
| Bot sweeps | Several bot styles × 200 seeds per level: win rate, time, weapon use | Nightly |
| LLM contract | 30 saved telemetry samples: valid JSON, within budget, NOVA text matches genes | Prompt or model change |
| Failure drills | AI down, voice down, database down, offline, slow network | Before each milestone |
| Browser smoke | Load → play → kill → debrief → submit | Every merge |
| Security | Forged score, reused token, oversized replay, direct database write | Before launch |
| **Human playtests** | At least 5 new players per round, 3 rounds | 9, 19 and 26 January |

**Playtest questions that matter**
1. Did they use the depth dial without being told twice? (Target: 4 of 5 within 90 s.)
2. Did they press Retry on their own?
3. Can they say what the tumor learned about them?
4. Which weapon did they ignore?

Bots find broken numbers. Only people find boring ones.
