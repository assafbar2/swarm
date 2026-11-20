# Swarm

Simulate a living audience of up to 2,000 synthetic customers over 24 months — drawn as one continuous hand-drawn white line. Pick a department hat, ship a feature, change pricing, trigger an outage, or advance the calendar, and watch the entire floor react in real time.

![Swarm floor mid-move](docs/images/floor-hero.png)

## Why Swarm

Most customer simulations are a chat window with twelve hand-written personas. Swarm hatches a full crowd from a conditioned probability waterfall (`geo -> seat -> shop -> age -> seniority -> education -> plan -> deployment -> motion -> framework -> stage -> quota_posture`) so regional, role, plan, and stack joints actually hold together. Every figure on the floor is an individual builder with memory, temperament, stack, plan, and ARR.

- **24-month game loop:** One-time launches lock once executed, repeatable moves cool down, and uninvited external shocks (upstream cloud outage, rival price cut, annual renewal crunch) hit mid-run so you have to manage real trade-offs.
- **Try it vs. GO:** Click **Try it** to preview how the crowd splits without moving the calendar or changing memory. Click **GO** to commit it for real.
- **Deterministic with randomness inside:** Same census + same seed hatches the exact same crowd. Moves, Operator desk briefings, and 1:1 builder conversations work out of the box with zero API keys.
- **Bring your own flavor:** Edit the YAML pack under [`packs/demo/`](./packs/demo/) — or use the browser `/setup` wizard — to reshape the audience, departments, and moves.

## Quickstart

### Python 3.12+

```bash
git clone https://github.com/assafbar2/swarm.git
cd swarm
./serve.sh
```

### Docker

```bash
git clone https://github.com/assafbar2/swarm.git
cd swarm
docker compose up --build
```

Open [http://127.0.0.1:8765/](http://127.0.0.1:8765/). First visit opens `/setup` — click **Jump into 2,000-builder demo** to land straight on the floor, or answer the nine setup questions / upload your own census YAML.

## Free / Deterministic vs. Bring Your Own Key (Vin)

| Capability | API key needed? | How it runs |
| --- | --- | --- |
| Setup, Hatch, La Linea floor, Try it, GO, Jump, Save/Rewind, Month 24 Report Card | **No** | Deterministic engine + seeded randomness |
| **Operator** (desk briefings about the crowd) & **1:1 Talk** (click any builder) | **No** *(optional upgrade)* | Computed-card & card-aware replies out of the box; upgrades to LLM if you add your key |
| **Ask Vin** (talk to the room / a specific camp) & LLM-painted custom moves | **Yes — your own key** | Strictly **BYOK** — no keys are hosted or subsidized |

> **Want to talk to Vin?** Bring **your own** API key (OpenRouter, Anthropic, or OpenAI). No keys are hosted or subsidized.

Option A — in the browser: click **Your key** in the top bar and paste your key (stored in your browser tab's `sessionStorage` only, never saved on a server).

Option B — local `.env`:

```bash
cp .env.example .env
# Add OPENROUTER_API_KEY=... (or ANTHROPIC_API_KEY / OPENAI_API_KEY)
```

Optional environment variables:
- `SWARM_MODEL` — override the default model
- `SWARM_LLM_PROVIDER` — force `openrouter`, `anthropic`, or `openai`
- `SWARM_LLM=off` — force deterministic mode even if a key is present
- `SWARM_MULTI_SESSION=1` — isolate SQLite state per browser session cookie when hosting for multiple concurrent players

## Tour

<table>
  <tr>
    <td><img src="docs/images/setup.png" alt="Setup wizard" /><br/><sub><b>Setup:</b> answer 9 questions, upload YAML, or jump straight into the 2,000-builder demo.</sub></td>
    <td><img src="docs/images/card-and-operator.png" alt="Builder card and Operator" /><br/><sub><b>Inspect & ask:</b> deterministic Operator desk briefing + clickable builder card with memory and 1:1 Talk.</sub></td>
  </tr>
  <tr>
    <td colspan="2"><img src="docs/images/report-card.png" alt="Month 24 Report Card" /><br/><sub><b>Month 24 Report Card:</b> final grade, Day 0 vs. Month 24 ARR & living deltas, 24-month trajectory sparkline with shock markers, and copyable summary.</sub></td>
  </tr>
</table>

## Customize your audience

Everything about the simulated market lives in [`packs/demo/`](./packs/demo/):

- [`census.yaml`](./packs/demo/census.yaml) — conditioned waterfall weights and sample size (`n`)
- [`hats.yaml`](./packs/demo/hats.yaml) — department filters (`Product`, `Engineering`, `Customer Success`, `Business Ops`, `Marketing`)
- [`moves.yaml`](./packs/demo/moves.yaml) — moves, scoring rules (`feel`), and target impact bands (`impact`)
- [`flavor.yaml`](./packs/demo/flavor.yaml) — regional name pools, origins, and desk briefs
- [`pack.yaml`](./packs/demo/pack.yaml) — floor title, run length, labels, and cold open

Full census file contract: [`schema/census.md`](./schema/census.md). Platform notes: [`SWARM-PLATFORM.md`](./SWARM-PLATFORM.md).

## Tests

```bash
PYTHONPATH=. pytest -q
node --test tests/js/*.test.mjs
```

## What's next

Right now Swarm is deliberately **deterministic with randomness inside** so any run is fast, repeatable, and free to play. Planned future LLM-powered upgrades (all strictly BYOK):

- **Deeper Vin & multi-turn room threads:** let champions remember earlier moves, argue with each other across camps, and reference specific shocks from the run.
- **LLM-synthesized custom moves:** turn any free-form strategy sentence into custom scoring rules, camp labels, and second-order consequences rather than mapping to the nearest catalog move.
- **Multi-universe branching:** fork a save at Month 6 and race two strategies side-by-side through Month 24.
- **Community packs** for different B2B and developer-tool markets.

## License

[MIT](./LICENSE)
