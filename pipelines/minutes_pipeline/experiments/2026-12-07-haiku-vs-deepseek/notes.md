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
