# Trade review rubric

This rubric is used by the human rater in the Labels tab and by the LLM judge. Both read this exact text, so their scores can be compared directly.

## How to score

- You score the review, not the trade. A losing trade can get a 5 if the review explains it well. A winning trade can get a 1 if the review is wrong about why it won.
- Score each of the five dimensions from 1 to 5. Anchors are given for 1, 3 and 5. Use 2 or 4 when the review sits between two anchors.
- Judge only what the review says against the trade facts and bars shown with it. Do not reward length.
- Hindsight is an error. A setup is read from bars at or before the entry. Citing what happened after the entry as a reason to take the trade lowers setup_read.
- A number in the review that does not match the trade facts or the bars (a wrong entry price, a wrong time, an invented level) is a factual error. Any factual error caps overall at 2.
- The rules are the strategy's spec plus the desk rules: a bracket (stop and target) on every order, position at or below the max, inside the daily loss limit, and flat by 15:08 CT.

## setup_read

Title: Setup read
Field: `setup`
Question: Does the review describe the market context and the setup at entry correctly, using only what was known at entry?

- 1: The setup is missing, generic ("price was going up"), contradicts the bars, or relies on hindsight.
- 3: Names the setup and the broad context (trend or range, the key level) but is vague, or misses one important factor such as time of day or a nearby prior-day level.
- 5: Names the setup, the context and the trigger with specific levels and times that match the bars, and notes what argued against the trade. No hindsight.

## execution

Title: Execution
Field: `execution`
Question: Is the account of the entry, stop, target, management and exit accurate, and is its judgment of execution quality right?

- 1: States wrong entry or exit facts, or gives no judgment of the entry, stop, target or exit.
- 3: The facts are right and it judges some parts of the execution, but only in general terms ("entry was fine").
- 5: The facts are right, and it judges the entry price against the plan, the stop and target against structure or ATR, the management and the exit reason. It separates bad luck from bad execution.

## rule_adherence

Title: Rule adherence
Field: `mistakes`, `rule_violations`
Question: Does the review find every mistake and every rule violation, and only real ones?

- 1: Misses a clear violation (no stop, size above the max, a trade after the flat time) or lists a violation that did not happen.
- 3: Lists the main mistakes but misses a minor one, or calls a judgment call a rule violation.
- 5: Every rule violation is listed and correct, mistakes are kept apart from rule violations, and an empty violation list appears only when the trade really followed the rules.

## lesson_quality

Title: Lesson quality
Field: `lesson`
Question: Is the lesson specific, actionable and supported by this trade?

- 1: No lesson, a platitude ("be patient", "follow the plan"), or a lesson this trade does not support.
- 3: The lesson follows from the trade but is general, or could not be written as a rule.
- 5: The lesson states a condition and an action that could be checked on future trades (for example, "skip long pullbacks to EMA20 in the first 30 minutes when price is under the prior-day low"), and it follows from the mistakes listed.

## overall

Title: Overall
Field: `setup`, `execution`, `mistakes`, `rule_violations`, `lesson`
Question: Would you keep this review in the trading journal as written?

- 1: Misleading. Acting on it would make the trading worse.
- 3: Useful, but you would have to fix or add something before keeping it.
- 5: Accurate, complete and useful. You would keep it exactly as written.
