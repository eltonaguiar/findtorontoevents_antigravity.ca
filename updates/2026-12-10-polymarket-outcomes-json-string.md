# Polymarket signals shipped questions like `Will [ beat G2?`

**Date:** 2026-12-10 (follow-up to #1918, which made the API call work at all)

## Symptom

Once the sync could reach the API, every generated question was malformed:

```
Will [ beat G2?
Will [ beat Minnesota Vikings?
Will [ beat Gukesh?
```

The `[` is the giveaway: the code indexed a **string**.

## Root cause

Gamma returns array fields **JSON-encoded as strings**:

```
market["outcomes"]  ==  '["G2", "NIP"]'      # a str, not a list
```

`outcomes = market.get("outcomes", [])` therefore kept the string, and `outcomes[0]` was
`'['`. `favoured` was `'['` for every signal, so every question read `Will [ beat <team>?`, and
the emitted `outcomes` field carried the raw string.

Two further defects surfaced once the first was fixed:

1. `outcomes ["Vikings","Patriots"]` vs `teams ("Minnesota Vikings","New England Patriots")` —
   the exact-match test failed, producing `Will Vikings beat Minnesota Vikings?` (same team twice).
2. `outcomes ["Yes","No"]` on a winner market produced `Will Yes beat Gukesh?`.

## Change

- new `_as_list()` helper: `json.loads` when the field is a string, then require a list
- `_build_signal()` only synthesises the head-to-head phrasing when the favoured outcome actually
  names one of the two teams (substring match both ways); otherwise it uses the market's own
  question. A `Yes`/`No` market now keeps its real question instead of inventing one.

## Verification — the real functions, live API

```
Will G2 beat NIP?
Will Vikings beat New England Patriots?
Will FUT Esports beat Natus Vincere?
Will Javokhir Sindarov win on 2026-12-11 at FIDE World Chess Championship 2026?
Will Pacers beat Wizards?

signals: 45   |   questions containing '[': 0   |   questions repeating a team: 0
```

`py_compile` clean.
