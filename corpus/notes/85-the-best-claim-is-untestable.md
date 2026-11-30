# 85. The project's best claim cannot be settled by any data it will ever have

2026-09-08 ~21:00 CT, working unattended. Audit of research/20-optional-stopping-ceiling.md s20.4 — "LONG
after consecutive down days" — which that note called *"the first thing in the
project to survive a properly specified benchmark."* It had never been tested
out of sample. It has now.

## 85.1 Out of sample: the sign holds, the power does not exist

```
EXPLORE <=2024   998 sessions   all-long mean $+4.86/session
  LONG after >=2 down days  n=210  mean $ +54.58  excess $+49.72  t +1.96  p 0.051
  LONG after >=3 down days  n= 85  mean $+101.36  excess $+96.50  t +2.43  p 0.017

VALIDATE 2025    247 sessions   all-long mean $+0.97/session
  LONG after >=2 down days  n= 45  mean $ +27.48  excess $+26.50  t +0.35  p 0.731
  LONG after >=3 down days  n= 20  mean $ +43.73  excess $+42.75  t +0.34  p 0.739
```

**Same sign, roughly half the effect, no significance.** My first instinct was
to write "significance collapses". That is wrong, and the power calculation
says why:

```
  validate n = 20   sd = $566   effect to detect = $96.50/session
  t you would EXPECT if the effect were EXACTLY REAL:  +0.76
  observed:                                            +0.34
  sessions needed for t = 2.0:  138
  sessions needed for t = 3.0:  310
```

**Validate could never have confirmed this claim even if it were perfectly
true.** A real effect would have produced t=+0.76 there. The test was
uninformative, not negative — a distinction this project has repeatedly failed
to make and which changes the verdict entirely. This is unlike the 15m
breakout in research/82-the-15m-lean.md, which *flipped sign* on the same tranche.

## 85.2 The sealed holdout cannot settle it either

```
sealed holdout 2026: 23,552 bars, 53 dates, 43 full RTH sessions
  span 2026-06-29 .. 2026-08-28
  qualifying rate ('>=3 down days') on explore: 8.5%
  expected qualifying sessions in the holdout:  ~4
  required for t = 2.0:                          138
```

Counting sessions is metadata and does not spend the tranche; no price was
read and no strategy evaluated. The result is that **opening the sealed
holdout for this claim would buy 4 observations against the 138 required.**

Spending a one-shot, irreversible tranche to gain 3% of the needed sample is
strictly worse than not spending it. **The holdout stays sealed, and this is
the first time in the project there is a quantitative reason rather than a
procedural one.**

## 85.3 What would actually settle it

```
  138 qualifying sessions at an 8.5% rate = 1,620 trading days = 6.4 YEARS
```

Not 6.4 years of *waiting* — 6.4 years of *additional* data beyond the 998
explore sessions already used. The claim is therefore **permanently
undecidable within this project**, and would remain so if the user traded it
daily for the rest of the decade.

## 85.4 Why this is the important finding

Every prior null here was "we looked and found nothing". This one is
different: **we found something, it survived the strongest benchmark the
project could build, it did not reverse out of sample, and it still cannot be
established — because the evidence required does not exist.**

That is the detection floor of research/48-long-horizon.md in its final form. The honest
statement about "LONG after 3 down days" is not *"it works"* and not *"it
doesn't"*. It is: **the question is not answerable, and no amount of further
work by this project will answer it.**

Which retires it. Not as a failure — as out of scope, permanently.

## 85.5 Correction to research/84-corpus-audit.md

research/84-corpus-audit.md s84.5 concluded the corpus's failure mode is "notes that were true
when written and never revisited". A wider scan found that is unfair to the
corpus: research/12-getting-started.md, 19, 20, 23 and 27 all carry inline RETRACTED or SUPERSEDED
banners, and research/20-optional-stopping-ceiling.md s20.4 openly says "I got this wrong twice". **Individual
notes self-correct well. It was specifically research/00-executive-summary.md, the executive summary,
that was never updated** — which is worse in its own way, because the summary
is what gets read first. Both pointers are now in place.
