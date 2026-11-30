# 36. What volume actually predicts, and a pre-registered news filter

2026-09-01. Prompted by two questions: can the rule extend to other
instruments, and could the NEWS feed act as a noise filter?

## 36.1 The rule does not transfer — five instruments, one works

Same rule, same 51 sessions, each instrument's own tick value, $1.22 fees:

```
sym    trades   mean $      t    win%    total $
MNQ        63   +29.20   1.79   55.6%    +1,840
MES       145    -3.31  -0.53   53.1%      -479
MYM       148    -2.48  -0.55   54.1%      -367
M2K       198    -3.00  -1.25   46.0%      -594
```

Positive on MNQ, **negative on all three other equity-index micros**. And
MNQ's t=1.79 is below the 1.89 crude ceiling for taking the best of six —
before counting the ~3,440 trials already spent (research/28-search-exhausted.md).

If "volume expansion → continuation" were a genuine microstructure effect it
should appear at least weakly in correlated instruments. It appears in none.
The honest reading is that the rule is fitted to MNQ.

(MGC and MCL were deliberately excluded: their fee schedule is unverified,
and a guessed cost is how you manufacture an edge that is not there.)

## 36.2 Volume predicts SIZE, not SIDE — cleanly

Explore tranche, bucketing every bar by volume ratio and measuring the next
60 minutes:

```
ratio        n       mean |move|    signed move    t(dir)
<1.0    39,180          $86.52         -0.42       -0.68
1.0-1.5 11,554          $90.00         +1.82       +1.53
1.5-2.0  1,918          $96.64        +11.17       +3.41
2.0-3.0    643         $122.42         -0.39       -0.05
>3.0       198         $186.13         +7.73       +0.41
```

**Magnitude is monotonic and unambiguous.** More volume, bigger move —
$86 → $186 across the range. That is the branch research/03-modeling-approaches.md §3.2 called
supported, and it replicates here without effort.

**Direction is not.** The effect exists only in the 1.5–2.0 band and is gone
at 2.0–3.0 (t=-0.05) and >3.0 (t=+0.41). A real continuation mechanism should
strengthen with signal strength, not vanish above it. **That
non-monotonicity is the single strongest piece of evidence yet that the
directional rule is overfit** — and our threshold (>1.5) sits exactly on the
one band that works.

### What this implies for design

The literature said it and the data agrees: **use volume to size and to
gate, not to choose a side.** A rule of the form "trade less when volume is
low, size down when the expected move is small" is supported. "Follow the
bar" is not.

## 36.3 The news filter — supported, and PRE-REGISTERED

Splitting signals by proximity (±5 min) to the clock times of scheduled US
macro releases (08:30, 09:45, 10:00, 14:00 ET):

```
NEWS-window signals   n=  388   mean -$2.15   t=-0.20   win 47.4%
organic signals       n=2,371   mean +$8.51   t=+2.58   win 50.7%
ALL                   n=2,759   mean +$7.01   t=+2.18   win 50.2%
```

Dropping 14% of trades lifts the mean from $7.01 to $8.51. And **96 of the
198 extreme (>3x) spikes fall in news windows** — which explains a good part
of why that bucket carries no direction.

The mechanism is plausible rather than fitted-sounding: a scheduled release
produces a volume spike that is an *event*, unrelated to whatever organic
order flow the rule is trying to detect. Topstep separately restricts size
into scheduled news, so filtering has a compliance benefit too.

**But this is a post-hoc filter that improved the number, which is the exact
shape of every overfit result in this project.** t=2.58 remains below the
~3.4 ceiling. And the proxy is crude: fixed clock times, not a calendar of
which releases actually occurred.

> **H2.** Signals within ±5 minutes of a scheduled US macro release have a
> lower mean net P&L than signals outside those windows.
>
> **Test.** Two-sample t, one-sided, on MNQ RTH signals occurring AFTER
> 2026-09-01, using a real economic calendar rather than fixed clock times.
> **Decision:** p < 0.01 AND n ≥ 60 news-window signals.
> **Stop rule:** if n ≥ 60 is not reached by 2027-01-01, report underpowered.
>
> **Not adopted into the live rule until it passes.** The frozen spec stays
> frozen; this is a hypothesis, not a change.

## 36.4 What I would actually build next

Not another entry filter. The two things worth doing:

1. **A real economic calendar feed**, so H2 can be tested properly and so
   "news" stops meaning "a clock time I picked".
2. **Volatility-scaled sizing**, per §36.2 — the one relationship here that
   is monotonic, replicated, and supported by the literature. It changes the
   risk allocation rather than adding another directional trial.

Both are additive to the measurement already running. Neither touches the
frozen entry rule, which is the only thing keeping the live slippage number
interpretable.
