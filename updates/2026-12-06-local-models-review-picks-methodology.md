# Local models vs the picks methodology — three-way review (2026-12-06)

Target: `https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_merged.html`
(`best-picks.html` + `overview.html` are the pages that actually carry the methodology).

Reviewers: the two fastest reachable models on the gx10 box, measured today —

| Model | Decode TPS on gx10 | 21-task smartness | Note |
|---|---:|---|---|
| `qwen3-coder:30b` | 88.6 | 14/21 | fastest Ollama model on Linux |
| `qwen3.5:35b-a3b` | 77.6 | 14/21 | MoE, 3B active, 262k ctx |

Strata `lin_strata_iq3s_128k` (91.8 TPS, 19/21) is not reachable over the Ollama API on
`:11434`, so it was excluded from the panel rather than scored on a different transport.

Prompt design: identical brief, five fixed questions (sound controls / biggest hole /
is consensus a pick method / one change and its predicted effect / is "0 forward validated"
failure or honesty), temp 0.2, 1,400-token budget, retried once on empty output. Then each
model was shown the other's review and asked to attack it.

---

## 1. What both models got right

Both independently rejected "most agent agreement" as a proxy for edge, and both used the
page's own numbers to do it: SPY (11 agents) is index beta, BTCUSD (8 agents) has PF 0.917
and a 35.8 % intrabar win rate, AAPL (3 agents) scores DSR 0.318 against a 0.95 gate. That
is the single most useful observation available on the page, and it is also the page's own
disclaimer — so the models read the evidence rather than the framing.

Both also endorsed the hub's refusal to rank Options and Futures without a data layer, and
the EURUSD call (dead feed since 2026-02-09, 0/35 FX cells passing CI + permutation at 5 bp).

## 2. Where both models were wrong

**Both misread "62 kill conditions TRIGGERED" as a control that is working.** It is the
opposite: 62 of 296 published claims failed their own falsifier. `qwen3-coder:30b` called it
"real risk management being applied" and later "the elimination of 146 flawed strategies
cleanly removes survivorship bias". `qwen3.5:35b-a3b` made the same move — "prevents
survivorship bias from inflating the dataset". Elimination of failed *strategies* is not the
same thing as correcting a survivorship-biased *universe*; only the latter threatens the DSR.

Other specific errors:

- `qwen3-coder:30b`: "23 unmeasurable FX picks" — the 23 is rows with a missing buy-and-hold
  comparator, not FX. FX is the separate 0/35 line.
- `qwen3-coder:30b`: proposed k-fold cross-validation on forward tests. `qwen3.5:35b-a3b`
  caught this correctly — forward tests are sequential by construction; folding them
  destroys the temporal integrity that makes them forward tests.
- `qwen3-coder:30b`: "79,440 trades imply sufficient data for statistical inference" —
  volume across 296 strategies says nothing about independent validation epochs.
- `qwen3.5:35b-a3b`: claimed walk-forward analysis "would almost certainly remove BTCUSD" —
  BTCUSD is already KILL. It would remove nothing that the current pipeline has not removed.
- `qwen3-coder:30b` attacking the other review: claimed "no data supports" the ta_momentum
  -1.35 %/18 % figure. That figure is printed on the page (method audit, 126 closed paper
  picks), so this critique is itself wrong.

## 3. What neither model found (the two real holes)

**(a) A third of the falsifiers were never run.** Kill-condition accounting: 123 evaluated
and did not fire, 62 TRIGGERED, **52 "unparsable prose"**, 23 not evaluable for a missing
benchmark. The 52 are published hypotheses whose kill condition is prose the page cannot
parse — so the hub cannot falsify 17.6 % of its own inventory, and those rows still sit in
CANDIDATE / ACCUMULATING. Neither model noticed that bucket exists.

**(b) The DSR gate has no visible trial count.** DSR is only meaningful as a *deflated*
statistic: the deflation depends on how many attempts were scored. The page shows
"DSR 0.318 against a 0.95 gate" for the best attempt of a vote-selected nominee in a class,
with 19 agent entries × 10 classes of possible attempts upstream. Without the trial count,
0.318 cannot be reproduced or compared across classes — it is a number, not a gate. This is
also why "consensus is not evidence" is only half the fix: the pick is selected by votes and
*then* tested, and the test is reported without its multiplicity correction.

## 4. My own answer to Q4 and Q5

**One change:** publish `n_trials` next to every DSR and rank classes by gated DSR, not by
vote count; and convert the 52 prose kill conditions into machine-evaluable predicates or
move those rows to BLOCKED_ON_DATA. Predicted effect: AAPL-style 0.318 falls further once
the trial count is honest, CANDIDATE (79) shrinks, BLOCKED_ON_DATA rises from 34 toward ~86,
and the "best attempted pick" table shrinks to the classes that can actually be scored.

**On "0 forward validated":** the number is honest but the denominator is wrong. Seven
pre-registered tests against 296 strategies is not a hurdle, it is a queue that cannot drain:
at 7 concurrent slots and a multi-month horizon the funnel needs years to touch the
inventory, so "0 validated" is guaranteed by throughput regardless of edge. The correct
statement is not "the strategies failed" or "the hurdle is right" — it is "the validation
capacity is two orders of magnitude below the hypothesis count". Fix the throughput, not
the hurdle.

## 5. Cross-critique verdicts

Each model graded the other *worse than itself*. That is a known self-preference bias and
should be discounted; the useful signal is which specific objections survived.

| Objection | Raised by | Survives? |
|---|---|---|
| Consensus ≠ alpha | both | yes — and it is the page's own point |
| 62 TRIGGERED = good pruning | both | **no** — 62 failed claims |
| k-fold on forward tests | coder proposed, 3.5 killed | 3.5 is right |
| WFA would remove BTCUSD | 3.5 | no — already KILL |
| "79,440 trades = enough data" | coder | no — 3.5 is right |
| Data-snooping at generation time | coder (in critique) | yes, and it is the root cause of (b) |
| Post-hoc pruning biases the survivor set | 3.5 (in critique) | partly — that is (a) restated |

## 6. Did this produce useful insight?

Partly. Both models found the consensus flaw and both argued about validation honestly;
neither found the unparsable-kill-condition bucket or the missing DSR trial count, and both
misread the triggered count the same way - a *shared* blind spot, which is the failure mode
that makes a same-family panel (both Qwen, both 14/21) less useful than a diverse one.

Verdict on capability: 88 TPS local models can produce a critique a human would have to
edit, not accept. They are usable as a first pass that surfaces the obvious objection, and
they are not yet a substitute for one reviewer who knows what "deflated" means.

Raw model output: `/tmp/picks_review/reviews.json` (regenerate with
`/tmp/picks_review_runner.py 1` then `... 2`).

---

## 7. Efficiency re-ranking (after the clarification "most efficient, not fastest")

Useful throughput = (smartness ÷ 21) × decode TPS. Re-ranked on that basis:

| Model | Smart | TPS | Useful | Reachable? |
|---|---:|---:|---:|---|
| `lin_strata_iq3s_128k` | 19/21 | 91.8 | **83.1** | no — Strata is `generate --pack` only, no chat API |
| `lin_strata_qwen4_mtp` | 19/21 | 81.7 | 73.9 | no — same |
| `qwen3-coder:30b` | 14/21 | 88.6 | **59.1** | yes |
| `qwen3.5:35b-a3b` | 14/21 | 77.6 | **51.7** | yes |
| `gpt-oss:20b` | 16/21 | 58.1 | 44.3 | yes |
| `inkling-2-mini` | 16/21 | 52.6 | 40.1 | yes (separate daemon) |

So the panel used was already the top two by efficiency among models that can actually be
queried. The #1 by this metric, Strata, is a token-in/token-out engine (`strata generate
--pack ... --tokens`), not an HTTP chat endpoint, and launching it would take ~83 GB and
evict the ~49 GB of other agents' models currently resident on the box. Excluded on those
grounds, not because it scored badly.

### Does the efficiency ordering pick a good panel? Partly — a diversity test

The two efficiency winners are both Qwen and both 14/21, and they shared a blind spot
(section 2). A third reviewer from a different family, `gpt-oss:20b` (44.3 useful), was run
on the same brief:

- It **explicitly surfaced the "52 unparsable prose" bucket** — the hole both Qwen models
  missed — though it misjudged it as a *good* control ("actively filters out untestable
  strategies") rather than 17.6 % of hypotheses the hub cannot falsify.
- It invented a number: claimed the comparator fix would "raise the evaluated count from 123
  to 146". 123 + 23 = 146, but those 23 sit outside the 296-row kill-condition audit; the
  arithmetic is neat and the premise is wrong.
- Its critique-of-both-reviews task returned **0 chars at budgets 400, 700 and 1,600** — the
  documented empty-output defect, here at task level. Per the retry rule, three empty
  attempts is a capability failure on that task, recorded rather than retried forever.

Conclusion: rank the panel by useful throughput, but **force at least one cross-family
member**. Efficiency alone selected two siblings, which is what produced the shared blind
spot; the 15-point efficiency gap to `gpt-oss:20b` bought the only reviewer that saw the
unfalsifiable bucket at all.

---

## 8. Depth ladder closed (2026-12-06 21:10Z)

The two slots left open on the fleet page are now measured. Single needle at 50 %,
plus a two-needle 10 % / 90 % pass at the model's own maximum context.

| Model | Max ctx | 32k | 131k | 258k | Two-needle at max | Prefill @max |
|---|---|---:|---:|---:|---|---:|
| `qwen3.5:35b-a3b` | 262,144 | pass | pass | pass (258,258 tok) | both recovered | 1,615 tok/s |
| `qwen3-coder:30b` | 262,144 | pass | pass | pass (258,254 tok) | not run (single-needle only) | 567 tok/s |
| `gpt-oss:20b` | 131,072 | pass | pass (129,191 tok) | n/a | both recovered | 2,680 tok/s |

Prefill decay across depth for qwen3.5: 2,992 → 2,204 → 1,615 tok/s (46 % retained at 262k).
The earlier qwen3-coder 262k "failure" was the 600 s foreground tool bound, not the model:
the same slot passes in 464 s when run in the background, which is what the fleet page now says.

Consequence for the earlier verdict: depth is not a differentiator between these three — all
three retrieve at their ceiling. The differentiator remains the 21-task smoking score
(19 strata / 16 gpt-oss+inkling / 14 coder+qwen3.5) and prefill throughput.
