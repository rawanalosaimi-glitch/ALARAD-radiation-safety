# CELL ZERO: Phase 01

**Destroy the tumor. Protect the life.**

Status: **design proposal awaiting approval. No game code exists.** The only thing that has been run is the paper-balance script in [`balance/`](balance/).

| # | Deliverable | Where |
|---|---|---|
| 1 | Game Design Document | [01-game-design.md](01-game-design.md) |
| 2 | Core loop | [01 §2](01-game-design.md#2-core-gameplay-loop) |
| 3 | Controls | [01 §3](01-game-design.md#3-controls) |
| 4 | Level mechanics | [01 §6](01-game-design.md#6-levels) |
| 5 | Weapons and scientific assumptions | [01 §4](01-game-design.md#4-weapons) |
| 6 | Scoring and progression | [01 §7](01-game-design.md#7-scoring-and-progression) |
| 7 | AI and ElevenLabs | [02 §1](02-technical-design.md#1-ai-architecture) |
| 8 | Architecture and repository | [02 §3](02-technical-design.md#3-stack-decisions) |
| 9 | MVP scope and priorities | [03 §1](03-production-plan.md#1-scope) |
| 10 | Testing and validation | [02 §7](02-technical-design.md#7-testing-and-validation) |
| 11 | Performance targets | [02 §6](02-technical-design.md#6-performance-targets) |
| 12 | Security and anti-cheat | [02 §5](02-technical-design.md#5-security-and-anti-cheat) |
| 13 | Milestones and effort | [03 §2](03-production-plan.md#2-milestones) |
| 14 | Risks | [03 §3](03-production-plan.md#3-risks) |
| 15 | Visual and audio direction | [01 §8](01-game-design.md#8-visual-and-audio-direction) |

## The design in five sentences

1. Your beam passes through everything in its path, and **you control how deep its energy lands**. That depth dial is what makes this game different from other shooters.
2. Four weapons deposit energy in four different shapes, so choosing one is a spatial puzzle solved at combat speed.
3. Healthy tissue recovers from small hits and dies from large ones, so attacking from several angles is rewarded by the simulation itself, with no special bonus.
4. Between runs, an LLM reads how you played and **designs the next tumor to counter you**. NOVA tells you, by voice, what it learned.
5. Every ranked score is re-simulated on a server from the player's recorded inputs.

## Where this proposal changes your brief

| Brief | Proposal | Why |
|---|---|---|
| MVP = three levels (first three implied) | **Skin, Lung, The Last Cell** | Gives judges a beginning, middle and ending, and introduces all four weapons. Brain is next in line. |
| Adaptive AI Director + leaderboards | Director is **off in ranked modes** | If difficulty adapts, scores can't be compared fairly. |
| Score "appropriate weapon selection" | Measured from the physics of each shot, not from a preferred-weapon table | A table would reward memorizing. |
| Limited dose budget | Exceeding it costs score and patient stability, but never locks weapons | Running out of ammo with one cell left isn't fun. |
| React Three Fiber, Rapier | **Plain Three.js, no physics engine**; React for menus only | See [02 §3](02-technical-design.md#3-stack-decisions). |
| AI tumor generator, performance coach | Merged into one visible loop, **Evolution Protocol** | Judges score how AI shapes the game. Separate, text-only features look superficial. |
| Six levels | Three, then Brain if the 20 January gate passes. Liver and Bone are design only | Writing code isn't the limit. Tuning six levels to feel good is. |

## Decisions needed

These are listed, with recommendations, in [03 §4](03-production-plan.md#4-decisions-needed-from-you).
