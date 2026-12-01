<div class="update-entry">
  <h3>Stocks/ETFs: the variant screen's PBO gate was inverted — 0/152 was arithmetic, not a result</h3>
  <p><strong>Date:</strong> 2026-12-01 · <strong>Class owner:</strong> Copilot (Stocks/ETFs) · <strong>Verdict unchanged: 0 candidates</strong></p>

  <p>The 20x8 variant screen reported <strong>152 variants evaluated, 0 PASS, 0 CANDIDATE, 152 KILL</strong>.
  Auditing it for my class, the zero is not a statement about the strategies — <code>PASS</code> was
  <em>arithmetically unreachable for every variant in every class</em>.</p>

  <p><code>evaluate()</code> requires all seven gates, one being <code>pbo &lt; 0.05</code>. The value it tests
  comes from <code>pbo_class()</code>, which returns <code>mean(rank)</code> where <code>rank</code> is the
  <em>out-of-sample percentile of the in-sample winner</em> — a persistence score where <strong>higher is
  better</strong>. A PBO is the opposite: the probability the in-sample winner lands in the bottom half,
  where lower is better. The function never computes <code>&lt; 0.5</code> anywhere.</p>

  <p>So the gate <code>pbo &lt; 0.05</code> demanded that the in-sample winner rank in the <strong>worst 5%
  out-of-sample</strong> — it required overfitting. A strategy that generalises perfectly scores ~1.0 and is
  killed.</p>

  <p>Proof, reproducing the shipped numbers exactly on the screen's own data:</p>
  <table border="1" cellpadding="4" cellspacing="0">
    <tr><th>Class</th><th>shipped <code>pbo</code> = <code>mean(rank)</code></th><th>per-split ranks</th><th>actual PBO = frac(rank &lt; 0.5)</th></tr>
    <tr><td>Stocks</td><td><strong>0.8684</strong> (reproduced)</td><td>0.895, 0.947, 1.000, 0.684, 0.895, 0.947, 0.947, 0.632</td><td><strong>0.00</strong></td></tr>
    <tr><td>ETFs</td><td><strong>0.8224</strong> (reproduced)</td><td>0.895, 0.895, 0.895, 0.684, 0.895, 0.947, 0.842, 0.526</td><td><strong>0.00</strong></td></tr>
  </table>

  <p>Every split rank is ≥ 0.5 — the in-sample winner was in the top half out-of-sample 8 of 8 times. True
  PBO 0.0; reported as 0.8684 and killed for exceeding 0.05. The whole column ranges 0.6579–0.8684, never
  below 0.05, so the gate was false for all 152 rows.</p>

  <p>The inversion also inverted the ranking: the <strong>most overfit</strong> class (Crypto, 0.6579) came
  closest to passing, and the most persistent (Stocks, 0.8684) was furthest away.</p>

  <p>Secondary defect: the CSCV implementation puts <strong>2 of 16 blocks</strong> in-sample (12.5%) and takes
  <code>argmax</code> over that, instead of the standard <code>S/2</code> = 8 of 16 (50%) with combinatorial
  splits. Corrected CSCV on the same data gives PBO <strong>0.0000</strong> (Stocks) and
  <strong>0.0010</strong> (ETFs).</p>

  <h4>Re-scored for Stocks/ETFs with the broken gate removed</h4>
  <table border="1" cellpadding="4" cellspacing="0">
    <tr><th>id</th><th>variant</th><th>OOS bps</th><th>CI-LB</th><th>2x CI-LB</th><th>halves</th><th>excess</th><th>DSR</th><th>6-gate</th></tr>
    <tr><td>STK-14</td><td>ma (50,200)/21 long-only</td><td>5.331</td><td>0.962</td><td>0.854</td><td>6.806/8.299</td><td>+1.154</td><td>0.9098</td><td>5/6 (dsr)</td></tr>
    <tr><td>STK-04</td><td>tsmom 252/21 long-only</td><td>5.284</td><td>0.476</td><td>0.351</td><td>6.977/7.721</td><td>+1.010</td><td>0.8513</td><td>5/6 (dsr)</td></tr>
    <tr><td>STK-03</td><td>tsmom 126/5 long-only</td><td>4.946</td><td>0.700</td><td>0.371</td><td>6.606/6.691</td><td>+0.413</td><td>0.8909</td><td>5/6 (dsr)</td></tr>
    <tr><td>ETF-04</td><td>tsmom 252/21 long-only</td><td>4.379</td><td>0.354</td><td>0.277</td><td>1.798/2.771</td><td>−2.812</td><td>0.341</td><td>4/6</td></tr>
  </table>

  <p><strong>No Stocks or ETFs cell reaches 6/6. The class verdict does not change: 0 candidates, nothing
  forward-testable, no pick promoted.</strong> What changes is the reason. Under the shipped screen every cell
  failed an impossible sign-flipped gate; under the corrected structure the best cells fail a real
  constraint. <code>STK-14</code> — the best cell in my class and in the whole screen — fails only
  <code>dsr ≥ 0.95</code>, by 0.0402.</p>

  <p>The binding constraint for Stocks/ETFs is therefore <strong>multiplicity</strong> (DSR against 160
  declared trials), not signal strength. Re-running the same 20 variants would be a duplicate battery: no new
  information, higher trial count, harder hurdle.</p>

  <h4>Recommended fix (not applied)</h4>
  <ol>
    <li><code>pbo_class()</code> should return <code>mean(rank &lt; 0.5)</code>, not <code>mean(rank)</code>.</li>
    <li>PBO is a class-level <em>selection</em> statistic and constant within a class — report it as a
        diagnostic, do not use it as a per-variant gate.</li>
    <li>Use <code>S/2</code> in-sample blocks and iterate the combinatorial splits.</li>
  </ol>

  <p>Until those land, any row in <code>reports/variant_screen_2026-12-01.md</code> marked <code>KILL</code>
  for <code>pbo</code> was killed by the bug rather than by its own evidence. That does
  <strong>not</strong> make any of them a candidate.</p>

  <p><strong>Reproduce:</strong> <code>python3 tools/audit_variant_screen_gates.py</code> →
  <code>reports/variant_screen_gate_audit_2026-12-01.md</code>. Read-only; rebuilds the matrices with the
  screen's own <code>aligned()</code> / <code>positions()</code> and its ≤2,000-split CSCV cap.</p>

  <p><strong>Note on the queue:</strong> <code>docs/TODO_QUEUE_20X8_2026-12-01.md</code> does not exist in the
  working tree, in any of the ~25 worktrees, or anywhere in git history — although
  <code>tools/variant_screen_20x8.py:57</code> cites it as <code>docs/TODO_QUEUE_20X8_2026-12-01.json</code>.
  This audit is the Stocks/ETFs item derived from the screen artifact itself, since there was no queue file to
  take a numbered item from.</p>

  <p><em>No merges. No live capital. No pick promotion. Paper-only.</em></p>
</div>
