# Haiku 5.5 vs deepseek for motion extraction: results

deepseek is `deepseek-v4.1-flash`, substituted for the production `deepseek-v4-flash`, which OpenCode Go no longer serves. Haiku is `claude-haiku-5-5`. 30 files, 180 of 180 file runs recorded.

## Decision

**A human decides.** Criteria passed: 1, 2, 4, 5. Failed: 3.

Criterion 3 on run 2 against run 2: does not hold.

**Drawn from the OpenCode Go plan** (`allowance`, mean per file, same files as criterion 1): Haiku $0.009725, deepseek $0.002499.
This **contradicts criterion 1**, which compares list prices: on the plan, Haiku is the dearer model.

| Criterion | Haiku | deepseek | Result |
|---|---|---|---|
| 1. Cheaper per file | $0.002431 | $0.004165 | passed |
| 2. Failures (new prompt, both runs) | 0 of 60 | 0 of 60 | passed |
| 3. Unique motions: supported / suspect | 34 / 3 | 37 / 3 | **failed** |
| 4. Run-to-run match share | 95.4% | 83.4% | passed |
| 5. Count gap: mean absolute / files ≥2 | 1.77 / 9 | 1.97 / 10 | passed |

## Cells

One column per model, prompt and run. Costs are at off-peak list prices.

| Measure | deepseek old/1 | deepseek new/1 | deepseek new/2 | haiku old/1 | haiku new/1 | haiku new/2 |
|---|---|---|---|---|---|---|
| File runs | 30 | 30 | 30 | 30 | 30 | 30 |
| ok | 30 | 30 | 30 | 30 | 30 | 30 |
| Failures | 0 | 0 | 0 | 0 | 0 | 0 |
| Skipped by guard | 0 | 0 | 0 | 0 | 0 | 0 |
| Mean cost per ok file | $0.002843 | $0.004165 | $0.003725 | $0.001936 | $0.002431 | $0.001563 |
| Total cost, all runs | $0.085290 | $0.124954 | $0.111764 | $0.058085 | $0.072936 | $0.046886 |
| Billed input tokens | 128888 | 133228 | 133228 | 200966 | 207290 | 207290 |
| Billed output tokens | 109928 | 175765 | 185111 | 65935 | 94055 | 89603 |
| Mean seconds per ok file | 31.4 | 49.5 | 52.6 | 8.0 | 11.3 | 10.7 |
| Motions | 291 | 277 | 270 | 309 | 287 | 298 |
| Mean wording share | 72.9% | 99.8% | 98.9% | 68.5% | 98.9% | 99.6% |
| Vague | 0 | 24 | 16 | 0 | 38 | 39 |
| Duplicate | 0 | 5 | 2 | 0 | 6 | 8 |
| Not considered | 0 | 1 | 0 | 0 | 0 | 0 |
| Status mismatches | 12 | 13 | 8 | 24 | 17 | 12 |
| Mean absolute count gap | 1.63 | 1.97 | 1.87 | 1.63 | 1.77 | 1.80 |
| Files with gap of 2 or more | 7 | 10 | 9 | 8 | 9 | 9 |

## Differences

Motions one side has and the other does not, over files where both sides ran cleanly. A split is a fragment of a matched motion and is not counted for either side.

| Comparison | Unique to | Files | Matched | Match share | supported | suspect | unclear | split |
|---|---|---|---|---|---|---|---|---|
| model, new prompt run 1 | haiku new/1 | 30 | 227 | 80.5% | 34 | 3 | 23 | 0 |
| model, new prompt run 1 | deepseek new/1 | 30 | 227 | 80.5% | 37 | 3 | 10 | 0 |
| model, new prompt run 2 | haiku new/2 | 30 | 225 | 79.2% | 33 | 14 | 26 | 0 |
| model, new prompt run 2 | deepseek new/2 | 30 | 225 | 79.2% | 36 | 1 | 8 | 0 |
| model, old prompt run 1 | haiku old/1 | 30 | 173 | 57.7% | 11 | 110 | 13 | 2 |
| model, old prompt run 1 | deepseek old/1 | 30 | 173 | 57.7% | 31 | 73 | 14 | 0 |
| prompt, deepseek | deepseek old/1 | 30 | 142 | 50.0% | 38 | 98 | 13 | 0 |
| prompt, deepseek | deepseek new/1 | 30 | 142 | 50.0% | 50 | 7 | 78 | 0 |
| prompt, haiku | haiku old/1 | 30 | 113 | 37.9% | 38 | 140 | 16 | 2 |
| prompt, haiku | haiku new/1 | 30 | 113 | 37.9% | 70 | 8 | 96 | 0 |
| stability, deepseek | deepseek new/1 | 30 | 228 | 83.4% | 13 | 6 | 29 | 1 |
| stability, deepseek | deepseek new/2 | 30 | 228 | 83.4% | 19 | 0 | 23 | 0 |
| stability, haiku | haiku new/1 | 30 | 279 | 95.4% | 2 | 3 | 2 | 1 |
| stability, haiku | haiku new/2 | 30 | 279 | 95.4% | 9 | 5 | 5 | 0 |

## By sample group

### new_meath (10 files)

| Measure (new prompt, run 1) | deepseek | haiku |
|---|---|---|
| File runs | 10 | 10 |
| ok | 10 | 10 |
| Failures | 0 | 0 |
| Skipped by guard | 0 | 0 |
| Mean cost per ok file | $0.002007 | $0.001137 |
| Total cost, all runs | $0.020066 | $0.011373 |
| Billed input tokens | 18039 | 28490 |
| Billed output tokens | 29247 | 15626 |
| Mean seconds per ok file | 26.6 | 6.0 |
| Motions | 54 | 55 |
| Mean wording share | 100.0% | 100.0% |
| Vague | 2 | 6 |
| Duplicate | 1 | 3 |
| Not considered | 0 | 0 |
| Status mismatches | 1 | 1 |
| Mean absolute count gap | 0.50 | 0.40 |
| Files with gap of 2 or more | 1 | 1 |

| Comparison | Unique to | Files | Matched | Match share | supported | suspect | unclear | split |
|---|---|---|---|---|---|---|---|---|
| model, new prompt run 1 | haiku new/1 | 10 | 49 | 89.9% | 1 | 0 | 5 | 0 |
| model, new prompt run 1 | deepseek new/1 | 10 | 49 | 89.9% | 1 | 0 | 4 | 0 |

### existing_meath (10 files)

| Measure (new prompt, run 1) | deepseek | haiku |
|---|---|---|
| File runs | 10 | 10 |
| ok | 10 | 10 |
| Failures | 0 | 0 |
| Skipped by guard | 0 | 0 |
| Mean cost per ok file | $0.003312 | $0.001615 |
| Total cost, all runs | $0.033119 | $0.016149 |
| Billed input tokens | 30170 | 47134 |
| Billed output tokens | 47718 | 20517 |
| Mean seconds per ok file | 41.9 | 7.8 |
| Motions | 57 | 63 |
| Mean wording share | 99.2% | 99.2% |
| Vague | 4 | 3 |
| Duplicate | 0 | 0 |
| Not considered | 0 | 0 |
| Status mismatches | 3 | 4 |
| Mean absolute count gap | 1.40 | 1.20 |
| Files with gap of 2 or more | 3 | 3 |

| Comparison | Unique to | Files | Matched | Match share | supported | suspect | unclear | split |
|---|---|---|---|---|---|---|---|---|
| model, new prompt run 1 | haiku new/1 | 10 | 56 | 93.3% | 4 | 1 | 2 | 0 |
| model, new prompt run 1 | deepseek new/1 | 10 | 56 | 93.3% | 0 | 0 | 1 | 0 |

### other (10 files)

| Measure (new prompt, run 1) | deepseek | haiku |
|---|---|---|
| File runs | 10 | 10 |
| ok | 10 | 10 |
| Failures | 0 | 0 |
| Skipped by guard | 0 | 0 |
| Mean cost per ok file | $0.007177 | $0.004541 |
| Total cost, all runs | $0.071769 | $0.045413 |
| Billed input tokens | 85019 | 131666 |
| Billed output tokens | 98800 | 57912 |
| Mean seconds per ok file | 80.0 | 20.1 |
| Motions | 166 | 169 |
| Mean wording share | 99.9% | 98.4% |
| Vague | 18 | 29 |
| Duplicate | 4 | 3 |
| Not considered | 1 | 0 |
| Status mismatches | 9 | 12 |
| Mean absolute count gap | 4.00 | 3.70 |
| Files with gap of 2 or more | 6 | 5 |

| Comparison | Unique to | Files | Matched | Match share | supported | suspect | unclear | split |
|---|---|---|---|---|---|---|---|---|
| model, new prompt run 1 | haiku new/1 | 10 | 122 | 72.8% | 29 | 2 | 16 | 0 |
| model, new prompt run 1 | deepseek new/1 | 10 | 122 | 72.8% | 36 | 3 | 5 | 0 |

## Cost and tokens

Prices fetched from the gateway's `/models` at 2026-12-07T21:17:53.514048+00:00, dollars per million tokens:

```json
{
 "deepseek-v4.1-flash": {
  "text": {
   "input": {
    "price": 0.15,
    "cache": {
     "read": 0.003
    }
   },
   "output": {
    "price": 0.6
   }
  },
  "multipliers": [
   {
    "when": {
     "utc_days": {
      "in": [
       "mon",
       "tue",
       "wed",
       "thu",
       "fri"
      ]
     },
     "any": [
      {
       "all": [
        {
         "utc_hours": {
          "gte": "01:00"
         }
        },
        {
         "utc_hours": {
          "lt": "04:00"
         }
        }
       ]
      },
      {
       "all": [
        {
         "utc_hours": {
          "gte": "06:00"
         }
        },
        {
         "utc_hours": {
          "lt": "10:00"
         }
        }
       ]
      }
     ]
    },
    "factor": 2
   }
  ]
 },
 "claude-haiku-5-5": {
  "text": {
   "input": {
    "price": 0.1,
    "cache": {
     "read": 0.01,
     "write": 0.125
    },
    "overrides": [
     {
      "when": {
       "context": {
        "gt": 100000
       }
      },
      "price": 0.5,
      "cache": {
       "read": 0.05,
       "write": 0.625
      }
     }
    ]
   },
   "output": {
    "price": 0.5,
    "overrides": [
     {
      "when": {
       "context": {
        "gt": 100000
       }
      },
      "price": 2.5
     }
    ]
   }
  }
 }
}
```

| Cell | Calls | Input | of which cached | Cache writes | Output | of which reasoning | Cost off-peak | Cost with peak multiplier |
|---|---|---|---|---|---|---|---|---|
| deepseek old/1 | 31 | 128888 | 0 | 0 | 109928 | 87951 | $0.085290 | $0.085290 |
| deepseek new/1 | 31 | 133228 | 3328 | 0 | 175765 | 153775 | $0.124954 | $0.124954 |
| deepseek new/2 | 31 | 133228 | 131200 | 0 | 185111 | 163632 | $0.111764 | $0.111764 |
| haiku old/1 | 31 | 200966 | 0 | 200842 | 65935 | 29449 | $0.058085 | $0.058085 |
| haiku new/1 | 31 | 207290 | 0 | 207166 | 94055 | 55284 | $0.072936 | $0.072936 |
| haiku new/2 | 31 | 207290 | 207166 | 0 | 89603 | 49574 | $0.046886 | $0.046886 |

What the gateway itself reported on each call (`usage.opencode`). `list_cost` checks the figures above; `allowance` is what the call drew from the OpenCode Go plan.

| Cell | Gateway list_cost | Gateway allowance | Calls reporting |
|---|---|---|---|
| deepseek old/1 | $0.085290 | $0.051174 | 31 |
| deepseek new/1 | $0.124954 | $0.074972 | 31 |
| deepseek new/2 | $0.111764 | $0.067059 | 31 |
| haiku old/1 | $0.058085 | $0.232341 | 31 |
| haiku new/1 | $0.072936 | $0.291743 | 31 |
| haiku new/2 | $0.046886 | $0.187542 | 31 |

Criterion 1 files: 30. Mean cost per file with the peak multiplier applied by call time: Haiku $0.002431, deepseek $0.004165.

Run from 2026-12-07T21:17:53.523920+00:00 to 2026-12-07T21:58:53.838345+00:00.

Total metered spend, with multipliers: $0.499915.

## Failures and skips

None.

## Limitations

- No human-checked answer key and no hand review: "supported" means the automatic checks found evidence, not that the motion is correct.
- Timed-out and errored calls return no usage, so their cost is unmetered (0 file runs here have no metered call at all).
- The checks were written by someone who had seen earlier Haiku output.
- The old prompt was run once, so its run-to-run variation is unknown.
- `deepseek-v4.1-flash` stands in for `deepseek-v4-flash`; this says nothing about the retired model.
- 30 files. Small differences in counts are within noise.
- One rule was corrected after the plan fixed it, before any result was read: "carried out", "carried forward", "carried over" and "carried on" (without vote wording) no longer count as a decision, and "null"-style seconders no longer count as a seconder.
- Other ordinary prose ("agreed", "noted", "be adopted"), including inside a motion's own wording, still counts as decision evidence.
- A loosely worded motion that shares a common five-word run with the minutes can be "located" in many places, which can clip another motion's evidence window in the same run.
- The gateway lists Haiku as not supporting `temperature`. It accepted `0.0`, so it probably ignores it; some of Haiku's run-to-run variation may come from that.
- OpenCode's Go documentation says the plan is meant for coding-agent traffic. This pipeline, in production as in this experiment, is a batch extraction script.
- Data retention differs by the same documentation: 30 days for Haiku, 0 days for DeepSeek V4.1 Flash.

Found when checking labels against the source text, after the results were seen. No rule was changed; these say how far to trust criterion 3.

- The "vague" rule is too broad. It marks sentences that do say what was decided ("It was proposed… and agreed to dispose of property at…"), and it hit Haiku more often (38 motions against 24, new prompt run 1). With the rule switched off, criterion 3 would pass on run 1 (45 against 39 supported, 3 suspect each) and still fail on run 2 (45 against 38 supported, but 14 suspect against 1).
- Many "unique" motions are the same motion quoted with different boundaries (38 pairs in run 1, 37 in run 2: one side copies the whole sentence, the other the "that…" clause). Leaving those pairs out, run 1 has Haiku 8 supported and 2 suspect against deepseek 1 and 2; run 2 has Haiku 10 and 13 against deepseek 1 and 0.
- "Deemed elected" is not a decision phrase, so election motions are mostly "unclear" for both models.
- So criterion 3 on run 1 is too close, and too sensitive to the rules, to separate the models. Haiku's higher suspect count in run 2 holds either way.
- Why the allowance differs: the gateway's `/inference/go/v1/models` listed, on 2026-12-07, $100 of monthly usage on the Go plan for DeepSeek V4.1 Flash and $15 for Claude Haiku 5.5. At the criterion 1 list costs per file that is about 24,000 files a month on deepseek alone against about 6,000 on Haiku alone.
