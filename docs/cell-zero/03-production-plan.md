# 03. Production Plan

**Deadline:** 31 January 2027, 23:59 CET = **1 February, 01:59 Riyadh**. This matches your brief. From 30 December that's 33 days.
**Internal submission date: 30 January.** Code freeze 28 January.

## 1. Scope

### Essential (the submission fails without it)
- Flight, aiming, depth dial, Beamline View, four weapons
- Skin, Lung, The Last Cell, each with a boss
- Six enemy types, scoring, stars, XP, ranks, debrief
- Evolution Protocol with rule-based fallback; AI Director
- NOVA performed lines and live voiced debrief
- Daily challenge, daily and weekly boards, replay validation
- Playable URL, public repository, README, PDF, video

### Important (cut only under pressure)
- Global per-level boards, 12 achievements, upgrades (6 trade-offs)
- Adaptive music, quality auto-scaling, remappable keys

### Optional, in order
1. **Brain level** (decide 20 January)
2. **Talk to NOVA** (decide 20 January)
3. Shareable tumor codes: "beat the tumor that beat me"
4. Arabic voice and subtitles
5. Gamepad

### Unrealistic for this deadline
- **Six polished levels.** Liver and Bone stay as design documents
- Multiplayer, mobile and touch, a level editor
- **Training our own ML model.** There's no data, and a token effort would hurt credibility
- Cheat-proof leaderboards
- Clinical accuracy

**If we fall behind, cut in this order:** optional items → achievements → upgrades → weekly board → Lung boss's second phase. **Never cut:** feel, Beamline View, the finale, the fallbacks.

## 2. Milestones

| # | Dates | Result | Gate |
|---|---|---|---|
| M0 | 30–31 Dec | Phase 01 approved, repository and accounts ready | Your approval |
| **M1** | 1–4 Jan | **Feel prototype.** Gray shapes, one arena, HELIOS + BRAGG, depth dial, Beamline View | **Is it fun with no art? If not, redesign now** |
| M2 | 5–9 Jan | Skin complete with final-quality look, ARC, scoring, debrief | Playtest 1 |
| M3 | 10–14 Jan | Lung, Director, deployment, replay validation, leaderboards | Public URL works from here on |
| M4 | 15–19 Jan | The Last Cell, HADRON, Evolution Protocol, live debrief | Playtest 2 |
| – | **20 Jan** | **Scope decision:** Brain and Talk to NOVA, or polish? | Default is polish |
| M5 | 20–24 Jan | Voices, music, daily challenge, progression, chosen option | Full playthrough |
| M6 | 25–27 Jan | Performance, accessibility, security drills, bug fixes | Playtest 3 |
| M7 | 28–30 Jan | **Freeze.** Video, PDF, README, submit | Submitted 30 Jan |
| – | 31 Jan | Buffer | No new features |

### Effort

Two kinds of work, with very different limits.

**My work (code, tests, content, documents).** Roughly 500–800 thousand tokens of output in total, which is about 1–1.5 hours of pure writing. With builds, test runs, debugging and rework, expect **about 4–8 hours of my working time** across all milestones, most of it in M1, M3 and M4. This is an estimate with no track record on this project behind it.

**People's work.** This sets the calendar.

| Task | Rough hours |
|---|---|
| Playing builds and giving feel feedback, almost daily | 25–35 |
| Three playtest rounds: finding people, watching, notes | 12–15 |
| Choosing voices and reviewing lines | 6–8 |
| Testing on real GPUs and browsers | 5 |
| Science and tone review | 3–4 |
| Recording and editing the video | 8–12 |
| Accounts, keys, billing | 2 |
| **Total** | **~60–80** |

So the schedule has slack for me and very little for you. **If you can't play builds regularly, cut a level rather than skip playtests.**

### Submission package
- **Video (max 5:00):** 0:00 the One Shot moment, unexplained · 0:20 the depth dial in 30 seconds · 0:50 Skin and Lung · 2:00 the tumor adapts, with NOVA explaining · 3:00 finale · 3:40 architecture and replay validation · 4:20 what is and isn't AI · 4:45 URL
- **PDF:** about 10 slides, built around gameplay images
- **README:** how to run it, each AI tool and model and what it did, asset licenses

## 3. Risks

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| **Depth dial is confusing or fiddly** | Medium | Fatal | M1 tests only this. Backups: automatic depth with manual fine-tuning, or three preset depths |
| Beam and tissue unreadable in 3D | Medium | High | Beamline View, open layouts, translucent cells, one camera distance |
| Too few playtests | High | High | Book people for 9, 19 and 26 January now |
| Polish squeezed out by features | High | High | 20 January gate defaults to polish |
| Slow on judges' laptops | Medium | High | Procedural instanced art, auto-scaling, tests on a weak laptop from M2 |
| Browsers calculate different results | Medium | Medium | Own math functions, cross-browser tests from M1, not added later |
| LLM tumors feel random | Medium | Medium | Gene menu, bot check, spoken explanation; compare with the rule-based version |
| Free database pauses when idle, during judging | Medium | High | Use the paid plan through judging, or a daily activity ping |
| AI service outage or quota during judging | Medium | Medium | Fallbacks, caps, pre-recorded lines |
| Audio blocked until the player clicks | Certain | Low | "Click to launch" screen |
| Tone offends patients or families | Low | High | Tone rules, plus feedback from someone with lived experience |
| Rule or eligibility problem | Low | Fatal | See below |

### Rules found, and rules still open

I couldn't open the organizer's site from here because the network blocks it. This comes from search extracts of [the event page](https://starfieldlabs.ai/ai-hackathons/ultimate-ai-game-hackathon) and [help page](https://starfieldlabs.ai/help). **Please read both yourself.**

- The game must be **new and built for this hackathon**.
- Entrants must be **18 or older**, in teams of 1–6.
- Judges must be able to play **without paying**.
- The README must name each AI tool and model and what it did. API keys must never be committed.
- **I found no special ElevenLabs award.** ElevenLabs appears as a technology partner, and winners' prizes include three months of ElevenLabs Pro. If you've seen the award announced elsewhere, send me the text, since its criteria would change priorities.
- **Unknown:** whether fixes are allowed after the deadline, and how long the game must stay online.

## 4. Decisions needed from you

| # | Decision | Recommendation |
|---|---|---|
| 1 | Where does the game live? | **A new public repository, `cell-zero`.** This one holds the ALARAD prototype and the research your manuscript cites. Mixing them blurs the "new project" rule and disturbs the paper's record |
| 2 | MVP levels | Skin, Lung, The Last Cell |
| 3 | LLM | Claude Opus 5.6, with a Haiku 5.5 comparison |
| 4 | Budget for January–February | ElevenLabs Creator ~$22/month, Vercel Pro $20/month, Supabase paid plan (check price), LLM cap $50 |
| 5 | Team | Who is on it, all 18+? Who can play builds daily? |
| 6 | License | MIT for code, all rights reserved for art, story and audio |

After approval, M1 starts and nothing beyond it is built until you've played it.
