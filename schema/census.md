# Census file — the mix contract

Hatch does not invent an audience. It reads **one YAML file** of this shape. Setup either writes this file from answers, or you upload one you already have.

Wrong shape → hatch refuses. There is no “paste a spreadsheet” and no “describe your ICP to a model.”

**Load this:** [`packs/demo/census.yaml`](../packs/demo/census.yaml) — the sample. Download it from `/setup`, edit it, upload it back.

## Required top level

| Key | Type | Meaning |
| --- | --- | --- |
| `schema_version` | integer | Must be `4` in v0. |
| `n` | integer | How many people to **mint** — the sim size, not your CRM count. 200 for a tight regional mix, 2,000 for a huge worldwide book. If you have 10,000 customers, `n` is still the sample (about 1,600), not 10,000. |
| `waterfall` | list | Ordered steps. **Do not shuffle.** Each person is rolled top to bottom. |
| `note` | string | Optional. Shows on the globe. Say where the mix came from. |

## Required waterfall fields, in this order

`geo` → `seat` → `shop` → `age` → `seniority` → `education` → `plan` → `deployment` → `motion` → `framework` → `stage` → `quota_posture`

Each step:

```yaml
- field: seat
  given: [geo]          # parents already rolled. Omit on geo.
  p:
    us: { founder: 60, coder: 30, boss: 10 }
    _default: { founder: 40, coder: 50, boss: 10 }
```

`p` keys: exact `"parent|parent"` first, then wildcards (`*|coder`, `us|*`), then `_default`. Weights are relative; they do **not** have to sum to 100. Hatch normalizes.

Independent margins are a lie. Do not replace the waterfall with five unrelated percentages. That is how you get a 23-year-old staff founder on Enterprise self-hosted Unity.

## Allowed values (v0)

| Field | Values |
| --- | --- |
| `geo` | `us` `europe` `india` `latam` `east_asia` |
| `seat` | `founder` `coder` `boss` |
| `shop` | `hobby` `startup` `corporate` `agency` |
| `age` | `23` `30` `40` `55` |
| `seniority` | `junior` `mid` `senior` `staff` |
| `education` | `bootcamp` `self_taught` `cs_degree` `other` |
| `plan` | `developer` `team` `business` `enterprise` |
| `deployment` | `saas` `self_hosted` |
| `motion` | `self_serve` `sales_assisted` |
| `framework` | `react` `next` `vue` `django` `fastapi` `flask` `rails` `laravel` `spring` `express` `flutter` `unity` |
| `stage` | `trying` `in` `pissed` `gone` |
| `quota_posture` | `headroom` `near_limit` `spiked_recently` |

New geos or plans need flavor names and floor labels too. Do not add them only in the census.

## Recommended text in the file

Keep the comments that are in the sample. They tell the next person **why** a joint exists (US founder-heavy, India IC + corporate, Europe self-hosts more). Ops should be able to argue with the file. Delete the comments and the mix becomes vibes again.

## What this file is not

Not a customer export. Not PII. Not a prompt. Names are minted later from `flavor.yaml`. The census is quotas and joints only.
