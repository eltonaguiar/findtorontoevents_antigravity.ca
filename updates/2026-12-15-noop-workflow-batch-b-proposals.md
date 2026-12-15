# Batch B proposals: producer writes into gitignored paths (#2313, #2304, #2302)

Date: 2026-12-15

These are **proposals only** - no code was changed, because every fix touches an
"un-ignore or stop committing" decision that belongs to the owner. Each section
has the exact file:line, the mechanism, and a diff sketch.

---

## #2313 `parquet-ingest`

**Mechanism**
- `.github/workflows/parquet-ingest.yml:42` - `git add data/parquet/ || true`
- The path is ignored twice: `.gitignore:377` (`*.parquet`) and `.gitignore:384`
  (`data/parquet/`).
- `git ls-files data/parquet` returns 0 files, so the add fails, `|| true` hides
  it, `git diff --cached --quiet` sees nothing, no commit is made, and
  `safe_push.sh` has nothing to push. The run is green every 4 hours.
- Writer: `data_pipeline/live_ingest.py:30` (`PARQUET_DIR`) and `:91`
  (`combined.to_parquet(path, ...)`).
- No workflow or main-tree script consumes `data/parquet/`;
  `feature_store/build_features.py:21` reads `data_lake/raw/market_data`.

**Proposal (owner chooses)**
1. If the data is not meant to be committed (most likely): delete the fake
   commit step and persist the data as a short-retention artifact or cache for
   the consumers.
2. If the data IS meant to be committed: un-ignore a curated path (e.g.
   `!data/parquet/curated/`) and add it exactly.

```diff
       - name: Commit new data
+        if: false   # remove this step
         run: |
           ...
-          git add data/parquet/ || true
+          git add data/parquet/ || true   # never stages anything: see .gitignore:377,384
```

Recommended instead of committing:

```yaml
      - name: Upload ingested parquet
        uses: actions/upload-artifact@v6
        with:
          name: parquet_ingest_${{ github.run_id }}
          path: data/parquet/
          retention-days: 7

      - name: Fail on empty ingest
        run: |
          n=$(find data/parquet -name '*.parquet' | wc -l)
          [ "$n" -gt 0 ] || { echo "::error::ingest produced no parquet files"; exit 1; }
```

Effort: S.

---

## #2304 `ml-forward-test`

**Mechanism**
- `.github/workflows/ml-forward-test.yml:47-51` - `MODEL_COUNT=$(ls
  ml_crypto_predictor/enhanced_models/models/*.joblib)`; `.gitignore:258` ignores
  those files, so on a fresh runner `MODEL_COUNT=0` and the step sets
  `skip=true` with only a `::warning::`.
- Both work steps are gated on `steps.check.outputs.skip != 'true'`
  (`:58`, `:68`), so zero predictions are made.
- Output `ml_crypto_predictor/enhanced_models/live_picks/` is also ignored
  (`.gitignore:514`), so `git add ... || true` at `:73` is a no-op too.
- `ml-feedback-retrain.yml:109-111` adds `outcome_feedback_model.joblib` (ignored
  by `.gitignore:258`) with `|| true`.
- `ml-feedback-loop.yml:60-62` dispatches `ml-retrain-triggered`, and no
  workflow in `.github/workflows/` listens for that event type.

**Proposal (owner chooses where models live)**
1. Models: restore them from an artifact/model store (or Git LFS) in a setup
   step, or train them in-job. Then the count check means something.
2. Turn the skip into a failure so the job stops lying:

```diff
       - name: Verify models exist
         run: |
           MODEL_COUNT=$(ls ml_crypto_predictor/enhanced_models/models/*.joblib 2>/dev/null | wc -l)
           echo "Found $MODEL_COUNT model files"
           if [ "$MODEL_COUNT" -lt 10 ]; then
-            echo "::warning::Too few models ($MODEL_COUNT). Skipping forward test."
-            echo "skip=true" >> $GITHUB_OUTPUT
+            echo "::error::Too few models ($MODEL_COUNT) - models are gitignored (.gitignore:258) and no restore step ran"
+            exit 1
           else
             echo "skip=false" >> $GITHUB_OUTPUT
           fi
         id: check
```

3. Output: either un-ignore a tracked summary file or upload `live_picks/` as an
   artifact instead of committing it:

```diff
-          git add ml_crypto_predictor/enhanced_models/live_picks/ || true
+      - name: Upload forward-test output
+        uses: actions/upload-artifact@v6
+        with:
+          name: ml_forward_test_${{ github.run_id }}
+          path: ml_crypto_predictor/enhanced_models/live_picks/
```

4. Add the missing listener:

```diff
 on:
+  repository_dispatch:
+    types: [ml-retrain-triggered]
   schedule:
     - cron: '14 */12 * * *'
```

Effort: M (depends where the models are stored).

---

## #2302 `incubator-pipeline`

**Mechanism**
- `.github/workflows/incubator-pipeline.yml:47-52` exports `MYSQL_HOST`,
  `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_DB`.
- `alpha_engine/incubator/seed_extractor.py:20-22` defines only
  `ENGINE_DIR`, `DATA_DIR`, `ALPHA_DB = DATA_DIR / "alpha.db"`; it never reads
  MySQL. `alpha_engine/.gitignore:12` ignores `data/alpha.db`, and `:37-39`
  prints a warning and returns an empty DataFrame when the file is missing.
- The module docstring (`:4-5`) claims it queries MySQL, but there is no
  fallback code.
- `run_incubator.py:67-69` prints `Found 0 seed strategies` and continues.

**Proposal**

```diff
+import os
+import pymysql
+
 def extract_seeds(
     top_n: int = 30,
     min_closed_picks: int = 5,
     db_path: Path = ALPHA_DB,
 ) -> pd.DataFrame:
-    if not db_path.exists():
-        print(f"[seed_extractor] WARNING: {db_path} not found, returning empty")
-        return pd.DataFrame()
+    if not db_path.exists():
+        print(f"[seed_extractor] {db_path} not found - falling back to MySQL audit DB")
+        rows = _load_from_mysql(min_closed_picks)
+        if not rows:
+            print("[seed_extractor] ::error:: no seeds from alpha.db or MySQL")
+            return pd.DataFrame()
+        df = _add_composite_score(pd.DataFrame(rows))
+        return df.sort_values("composite_score", ascending=False).head(top_n).reset_index(drop=True)
```

with

```python
def _load_from_mysql(min_closed_picks: int) -> list[dict]:
    host = os.environ.get("MYSQL_HOST")
    if not host:
        return []
    conn = pymysql.connect(
        host=host,
        user=os.environ.get("MYSQL_USER"),
        password=os.environ.get("MYSQL_PASSWORD"),
        database=os.environ.get("MYSQL_DB"),
    )
    # ...SELECT strategy, win_rate, pnl FROM closed picks... (same columns
    # the sqlite _compute_from_picks path produces)
```

Alternative if the DB should stay local: commit a seed snapshot to a tracked
path (e.g. `alpha_engine/data/incubator_seeds.json`) and have the extractor read
it first.

Effort: M.

---

## Owner decisions needed

1. #2313: is `data/parquet/` meant to be committed at all? (Recommend: no -
   artifact.)
2. #2304: where do the 1,746 `.joblib` models live (artifact, LFS, retrain
   in-job)?
3. #2302: should seeds come from MySQL or from a committed snapshot?
