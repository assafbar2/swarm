# Swarm Platform & Architecture

Swarm is a deterministic customer-base simulation for teams that build developer tools, infrastructure, and B2B software. Instead of chatting with a dozen synthetic personas, you hatch a full audience — sized to your customer mix — and watch how all of them react over 24 months.

## How it works

1. **Setup & Hatch (no LLM):** You answer nine questions, upload a conditioned census YAML, or load the included sample. Swarm draws synthetic builders from a conditioned probability waterfall (`geo -> seat -> shop -> age -> seniority -> education -> plan -> deployment -> motion -> framework -> stage -> quota_posture`) with hard realism constraints. Same census + same seed always hatches the exact same crowd.
2. **The Floor:** Every builder sits in one of four life stages (`trying -> in -> pissed -> gone`), rendered as one continuous white line with doorway signs and posture poses. You pick a department job, choose a move — or type a custom one — and hit **Try it** or **GO**.
3. **24-Month Game Loop:**
   - One-time launches and takes lock once executed so you cannot spam them; repeatable moves cool down.
   - **Try it** lets you preview how the crowd splits without moving the calendar or changing memory.
   - Uninvited external shocks (an upstream cloud outage, a rival price cut, an annual renewal crunch) fire across the 24 months so you have to manage real trade-offs.
   - Month 24 ends with a full **Report Card**: grade, verdict, Day 0 vs. Month 24 ARR & customer deltas, a 24-month trajectory sparkline, and a copyable summary.

## Deterministic out of the box · BYOK for Vin

- **No API key required:** Setup, Hatch, the La Linea floor, all catalog moves, Try it, Grouping/Coloring, Jump, Save/Rewind, **Operator** (computed-card desk briefings), **1:1 Talk** (card-aware replies), and the Month 24 report card all run locally and deterministically with randomized variation.
- **Bring Your Own Key (never subsidized):** **Ask Vin** (asking the room / a specific camp) and LLM-painted custom moves require **your own** OpenRouter, Anthropic, or OpenAI API key — either in `.env` locally or pasted into the browser's **Your key** drawer (`sessionStorage` only, never stored on a server).

## Bring your own flavor

Everything about the audience lives in editable YAML files under `packs/demo/`:

- `census.yaml` — conditioned waterfall weights and population size (`n`)
- `hats.yaml` — department filters on the floor
- `moves.yaml` — actions, scoring rules (`feel`), and target impact bands (`impact`)
- `flavor.yaml` — regional name pools, origin lines, and desk briefs
- `pack.yaml` — title, run length, labels, and cold-open copy

## What's next

- **Richer LLM-powered Vin & room dialogue:** Multi-turn room threads where champions remember prior moves, debate each other, and react in long-form voice when a user supplies their own LLM key.
- **LLM-assisted dynamic events:** Let free-form typed moves generate bespoke scoring rules, camp labels, and follow-on consequences from an LLM rather than mapping to the nearest catalog rule.
- **Multi-universe branching:** Fork a run at Month 6 to compare two pricing or launch strategies side-by-side over the remaining 18 months.
- **Community packs** for additional developer-tool and B2B markets.
