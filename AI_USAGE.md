# AI usage disclosure

**Riccardo De Giorgio** · 2026-10-10

The assistant was **Claude Opus (Claude Code, desktop app)**, used continuously through
the twelve-hour window.

The brief asks for three things: what I asked it to do, what I checked myself, and where
I overrode or corrected it. They map onto the sections below — section 1 covers the first
two, since what I checked is mostly *how* I caught what I caught, and section 3 covers
the third from the other direction, by listing what it got wrong.

This document separates three things, because conflating them would misrepresent how the
day went: **what I directed or caught**, **what the assistant did on its own
initiative**, and **where it was wrong**. The short version is that the assistant wrote
essentially all of the code and the first draft of every document, and I set the
decisions that could bias a result and caught the mistakes that mattered.

**On supporting files.** There is no side folder of discarded AI output, because nothing
was discarded. The **git history is the complete record** — forty-plus commits including
the versions that were wrong and the commits that corrected them. `git log -p` shows the
log-axis bug that stretched a chart to 1e84, the dependency upgrade that broke the
environment, the untested walk-forward claim and its retraction, and a self-serving
prediction verdict and its rescoring. `_prior_session/` holds material produced with the
assistant *before* the brief arrived; it is kept rather than deleted and is not part of
the study.

---

## 1. What I directed, and what I caught

**The pre-registration discipline.** The assistant proposed it; I adopted it and required
every later choice to go through it. Nothing was computed before the matching decision
was written down, and when the discipline was broken — overriding the KO/PEP gate — that
is recorded as an override rather than smoothed over.

**The out-of-sample leak it missed.** It had sequenced Phase 4 before the unlock,
following the brief's numbering. The Nasdaq short-interest window is a rolling twelve
months sitting **entirely inside** the withheld period, so analysing it first would have
been a back-door look while the registry still read zero unlocks. I reordered both
phases: Phase 5 before the unlock, since the bootstrap needs only in-sample returns and
settles one pre-registered condition without spending it; Phase 4 after. The assistant
agreed immediately and had not spotted it.

> The lock stops you calling the locked function. It does not stop you reaching the same
> data through another source. That is why the README calls it evidence, not proof.

**The data-quality audit.** It went straight from the EDA into Phase 2. I stopped it and
required an integrity audit first — gaps, duplicates, nonsensical values — because every
number in Phases 2 to 5 rests on those 11,737 rows, and a defect found after unlocking
could not have been fixed without compromising the test.

**Auditing the work against the brief rather than against memory.** Around the two-thirds
mark I had it re-read the task document and check our work line by line. That surfaced
the real gap: the third validation bullet asks about **small** parameter changes, and our
declared grid stepped 0.5 in entry and 60/120/250 in window, which is not small. The
609-cell fine scan came out of that audit and produced the clearest number in the
project — an in-sample/out-of-sample surface correlation of −0.220.

**The extension programme.** I set the order and the constraints rather than accepting a
plan: KO/PEP first and explicitly **as a method control, not a search for a pair that
works**; Kalman second and only if the first was closed; basket third and only if real
time remained. I required a written prediction before each, and a gate decided in advance
for whether KO/PEP would be backtested at all.

**Overriding my own gate, deliberately.** The gate failed on both conditions and I
directed the full pipeline anyway. It flagged the conflict before writing code rather
than complying silently, and we handled it as an amendment stating plainly that the gate
said no. The purpose changed with it: from *is KO/PEP profitable* to *was my gate's logic
right*. It was.

**Two corrections I required regardless of what else got finished.** The Phase 5 figure
said "1000 paths" while every statistic came from the 608 usable ones; I had the caption
fixed and the 392 exclusions written up as evidence rather than bookkeeping. And I
required the extensions **not** run to be named with reasons on their merits, because
"no time" reads as an excuse where "a basket presumes a two-asset spread worth widening,
and there is none" is an argument.

**Insisting the trial accounting be written out.** When KO/PEP and the Kalman runs
appeared I required the reasoning for why the INTC/AMD Deflated Sharpe still discounts
18 — a different pair is a different hypothesis — to be stated in the writeup rather than
left implicit in the code.

**The question that produced the sharpest finding.** After KO/PEP collapsed out-of-sample
I asked whether the relationship had broken or the half-life had lengthened. Neither
pre-declared box fit, and the answer — the legs still co-move, the level stopped standing
still — is the best thing in the project.

---

## 2. What the assistant did on its own initiative

Recorded separately because attributing it to me would be false, and because how well it
works unprompted is part of what is being assessed.

**Verified the Phase 4 data source before recommending a pair.** Rather than trusting the
brief, it called the Nasdaq endpoint for all four candidate tickers and showed the raw
row counts — AMD 24, INTC 24, PEP 24, KO 0 — then based its recommendation on that. I
accepted a recommendation resting on a result I could see.

**Framed Phase 5 as a null-hypothesis test.** Its argument: an Ornstein-Uhlenbeck process
calibrated on the historical spread assumes the mean reversion under test, while a joint
block bootstrap destroys long-run cointegration and keeps everything else, so it yields a
p-value rather than a confidence band. It then proposed mirroring the *whole selection
procedure* on each synthetic path, not just the frozen configuration, because comparing a
hand-picked winner against a null not allowed to pick a winner is what makes overfitted
strategies look significant. That test settled condition (3).

**Caught its own tests polluting the audit trail.** Its first test suite for the
out-of-sample lock called the real registry, so running the tests appended fake
`oos_unlock` rows to the one file whose purpose is to be trustworthy. It noticed on the
first green run, isolated the tests against a temporary database, and deleted the
polluted file.

**Built the publication lag into Phase 4 from the start.** Short interest is published
about eight business days after it settles, more than half a fortnight on this series.
Aligning on the settlement date would have reported r = +0.454 as a tradeable signal; the
correct alignment gives +0.263 and no significance.

**Screened for split artefacts and cross-checked the data source** before trusting any
correlation: zero days beyond ±40% across 8,776 observations, and the pair checkpoint
against a separately downloaded 597-ticker cache — 5,477 overlapping days, maximum
relative difference 0.000%.

**Noticed what the aggregate in-sample number hid.** After the out-of-sample run it
decomposed by decade unprompted: 1980–89 Sharpe +1.190, 1990–2014 Sharpe −0.201 at
−77.7%. That reframed the conclusion from "it broke out-of-sample" to "a single split
could never have shown this".

**Diagnosed the Kalman filter's silence correctly.** When the canonical formulation opened
zero positions in forty-six years the obvious read was a bug. It was not: observation
variance of 2.78, inherited from R² = 0.07, means the filter's own forecast variance
declares every deviation to be inside expected noise, so it declines to trade a pair with
no relationship — better behaviour than the rolling-window version managed.

**Kept the audit trail honest when it was inconvenient.** Three separate times — a
registry reset after a crash, a repeat out-of-sample access, six Kalman rows for two
configurations — it logged an event explaining the irregularity rather than cleaning it
up silently. On the repeat unlock it did first propose suppressing the second access; I
rejected that, and it rewrote the check to assert the thing that actually matters, that
the *first* unlock came after the freeze.

---

## 3. Where it was wrong

**Chart-library edge cases, three times.** A log-axis annotation placed at `10**19800`
stretched a price chart to 1e84 and flattened both series; an axis reference written as
`"y1 domain"` crashed a figure at render time after a two-minute computation had
completed; a zero-size rectangle anchored to categorical labels silently distorted a
panel. None failed loudly. All three surfaced only because figures were rendered and
looked at. After the third it stopped patching inline and wrote a named helper with
regression tests.

**Broke a working environment.** Asked to add `pytest` and `ruff`, it ran an unpinned
dependency add that re-resolved everything and upgraded pandas 2.3.3 → 3.0.6, whose
compiled extensions are blocked by Windows Smart App Control on this machine. It then
spent a wrong diagnosis on it — assuming mark-of-the-web, trying `Unblock-File`, finding
nothing marked — before identifying the version bump. Cost about eight minutes.

**Asserted something it had not tested.** In the out-of-sample report it wrote that a
walk-forward "would have rejected the signal in 1995". That was a guess. Running the
walk-forward refuted it: it re-fits beta annually, so it adapts rather than dying, and
the trailing five-year Sharpe only turns negative for good in 2025. The retraction sits
in the script that made the claim.

**Marked its own homework.** The Kalman prediction had three parts and its first
implementation checked only the in-sample one, printing "held" when the out-of-sample
part had failed. That is precisely the failure mode this project is about. It now scores
each part separately and reports 2 of 3 as a failure.

**Silently shipped an incomplete figure.** A transient export failure left one chart as
HTML with no PNG, swallowed at debug level. The save helper now retries once and warns
loudly.

**Wrote a discriminator that could not discriminate.** The KO/PEP diagnosis amendment said
"half-life" without saying which. Measured on short windows it barely moved; measured over
the whole period it went to infinity. Those point to opposite verdicts, and the drift
measurement that settles it was added after seeing the conflict, not declared in advance —
itself recorded rather than presented as planned.

---

## 4. The overall picture

The assistant wrote essentially all of the code, all of the tests, and the first draft of
every document here. It is fast, it argues back on method when it has a case, and left
alone it builds more rigour than asked for — the experiment registry, the publication
lag and the null-hypothesis framing were all its proposals.

It is also confidently wrong in a specific, recognisable way: **it does not know when it
has not checked something.** The walk-forward claim, the self-serving prediction verdict
and the ambiguous discriminator are the same failure in different clothes — a plausible
statement produced with the same fluency as a verified one. Every chart bug reached me
because a human looked at a picture. Every substantive error reached me because someone
asked "is that actually true?"

That is the division of labour the day settled into, and the one I would use again: the
assistant proposes and builds; I decide what gets believed.
