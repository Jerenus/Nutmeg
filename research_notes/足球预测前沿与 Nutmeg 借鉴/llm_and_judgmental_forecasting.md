# LLM-based and human judgmental forecasting (sports and general events), 2024–2026: skill versus markets, where research adds information, and design lessons for a market-baselined LLM-in-the-loop system

Research date: 2026-11-16. Evidence tags used below: **[PR]** peer-reviewed (journal or main-track conference), **[PP]** preprint / technical report, **[BL]** blog, forum post or organisational write-up. "Abstract only" means the full text could not be opened in this session and numbers come from the arXiv abstract page. Brier scores are not comparable across studies (binary Brier ≈ 0.10–0.20 in general-event benchmarks; three-outcome football Brier ≈ 0.47–0.50).

---

## 1. General LLM forecasting benchmarks 2024–2026: LLMs versus superforecasters, crowds and market prices

### Takeaway
On question sets with no market price, frontier LLM systems went from clearly below the human crowd (2024) to statistical parity with a frozen superforecaster reference (mid-2026). Against a *market price*, however, no system has been shown to add information once multiple testing is accounted for: the best systems roughly tie the price, most entries are worse than simply copying it, and markets pull ahead as resolution approaches.

### Cited Findings

**2024 baselines**
- [PR, NeurIPS 2024] Halawi et al., retrieval-augmented GPT-4-era system: Brier 0.179 vs. human crowd 0.149; in a "selective setting" the system can beat the crowd; averaging system with crowd improves the crowd from 0.149 to 0.146 — [Halawi et al. arXiv 2402.18563](https://arxiv.org/html/2402.18563v1)
- [PR, Science Advances 2024] Schoenegger et al., ensemble of 12 LLMs vs. 925 human forecasters in a three-month tournament: LLM crowd "statistically indistinguishable" from the human crowd; GPT-4 and Claude 2 improved 17–28% when shown the human median (model generation: GPT-4 / Claude 2) — [LSE Research Online record](https://researchonline.lse.ac.uk/id/eprint/125626)
- [BL] A critique argues the "not statistically different" framing in these 2024 papers is weak (small n, question-selection and leakage issues) — [Alignment Forum: Contra papers claiming superhuman AI forecasting](https://www.alignmentforum.org/posts/uGkRcHqatmPkvpGLq/contra-papers-claiming-superhuman-ai-forecasting)

**ForecastBench (Forecasting Research Institute)**
- [BL, FRI, 29 Jan 2026] Superforecasters #1; best LLM (Grok 4.20 preview, Oct 2025 run) difficulty-adjusted Brier 0.102, tied with Cassi's `ensemble_2_crowdadj` (o3 + GPT-5); gap 0.017 ≈ one year of progress (Claude 3.5 Sonnet Oct 2024 = 0.117 → 0.102 a year later, i.e. 0.015/yr); linear extrapolation to parity Nov 2026 (95% CI Jan 2026 – Nov 2027) — [FRI: LLMs are closing the gap](https://forecastingresearch.substack.com/p/llms-are-closing-the-gap-on-human)
- [BL, FRI, same post] Cassi's crowd-adjustment step (compare own forecast with market price; if they disagree materially an LLM reviews and may adjust) improved its ensemble by nearly 0.01 Brier — [FRI](https://forecastingresearch.substack.com/p/llms-are-closing-the-gap-on-human)
- [BL, FRI, 16 Jul 2026] "AI models have likely reached parity": Cassi AI, xAI and Google DeepMind submissions statistically indistinguishable from superforecasters (bootstrap one-sided p = 0.41, 0.16, 0.15, 0.14); Cassi ranks above the superforecaster median on market questions (first time); 17 submissions above superforecasters on the preliminary (dataset-question) board. Stated caveats: superforecaster forecasts were last elicited in 2024, so the comparison is a statistical extrapolation that "grows less reliable over time"; CIs overlap; results "more consistent with parity than with outperformance". Fresh superforecaster round planned for fall 2026 — [FRI: AI models have likely reached parity](https://forecastingresearch.substack.com/p/ai-models-have-likely-reached-parity)
- [BL, Good Judgment Inc — an interested party] Critique: binary-only; frozen mid-2024 superforecaster snapshot with individuals working alone and a single submission; dataset questions now "open-book" for model developers; on market questions superforecasters ≈ 0.039 Brier vs ≈ 0.059 for best AI at the time of writing; when market forecasts were in the prompt GPT-4.5's predictions correlated 0.994 with them and it submitted the exact market value on 26 of 122 questions (median deviation 0.5 pp); in Good Judgment's own trials AI "presupposed nonexistent data" when formulating questions — [Good Judgment: What ForecastBench doesn't measure (yet)](https://goodjudgment.substack.com/p/what-forecastbench-doesnt-measure)
- [BL, single-author EA Forum analysis, data as of 11 Aug 2026] "Copier line" = score from submitting the shown market price unchanged. Of 527 entries on market questions, 442 are significantly *worse* than the price after Benjamini–Hochberg (5% FDR) and **zero are significantly better**. Uncorrected: Cassi-2026-05-10 −0.0220 Brier vs price (95% CI −0.0403 to −0.0055, p = 0.004); superforecaster median −0.0173 (CI −0.0354 to −0.0016, p = 0.017). Baseline models scored 51.5 (index) without the price and 68.1 with it — still below 70.93 for just copying it — [The copier line](https://forum.effectivealtruism.org/posts/8YuG9EuhyYqaNBt7F/the-copier-line-what-forecastbench-s-market-scores-actually)

**Metaculus AI Benchmark / FutureEval (live, prospective; baseline = 10 Pro forecasters)**
- [BL, Metaculus] Pro team minus top-bot team, head-to-head score (negative favours Pros): Q3 2024 −11.3 [−21.8, −0.7]; Q4 2024 −8.9 [−18.8, 1.0]; Q1 2025 −17.7 [−28.3, −7.0]; Q2 2025 −20.03 [−28.63, −11.41] (n = 93); **Spring 2026 −1.25 [−4.87, 2.37] (n = 99, one-sided p = 0.247)**. Pros still outscored bots on ≈64% of questions; nine of the top ten individual places were Pros. 173 bots, 297 scored questions, tournament 7 Jan – 15 Apr 2026 — [FutureEval Spring 2026 results](https://www.lesswrong.com/posts/wZBbDqzfBjYG58CxK/futureeval-spring-results-pros-beat-bots-but-the-gap-is)
- [BL, Metaculus] Same-prompt model ladder (average spot peer score): gpt-5.1-high + AskNews 11.32, Claude 4.5 Sonnet High 8.94, GPT-5.2 High 8.62, o3 8.46 …; high-reasoning variant beat the standard variant in 8 of 8 pairs (p = 0.004); no search provider was reliably better; bot-team quality peaked at 2–10 bots and declined beyond ≈10 — [FutureEval Spring 2026 results](https://www.lesswrong.com/posts/wZBbDqzfBjYG58CxK/futureeval-spring-results-pros-beat-bots-but-the-gap-is)
- [BL, synthesis of 11 Metaculus analyses, May 2026] Model generation is the largest differentiator; research breadth (number of sources) correlates with score (r = 0.42, p = 0.006, n = 39 bot makers); Platt scaling gave +0.016 Brier on binary questions; **an automatically optimised prompt that looked good in backtest failed live replication (+2.76 per question vs +4.71 for the baseline prompt, Fall 2025)**; superforecaster-parity claims based on backtests are distrusted because of leakage — [AI forecasting in 2026: what 11 analyses say](https://www.lesswrong.com/posts/a82q6yd8zKpYk56cF/ai-forecasting-in-2026-what-11-analyses-say)
- [BL, secondary news] A bot reportedly beat every human in the Summer 2026 Metaculus Cup (different format from the Pro-vs-bot benchmark; not verified against Metaculus's own page) — [The Neuron](https://www.theneuron.ai/news/when-ai-predicts-better-than-people-who-sets-the-rules/)

**Market-price baselines (Kalshi / Polymarket)**
- [PR, ICLR 2026] Prophet Arena: 1,367 resolved Kalshi events (72,136 markets), cutoff 11 Oct 2025, **76% sports**; 23 LLMs. Brier: market 0.187 (±0.006); GPT-5 0.184; Grok-4 0.189; Claude Sonnet 4 0.194; Gemini 2.5 Flash 0.197. Average return < 1 for every model (GPT-5 0.943 vs market 0.899). LLMs beat the market at long horizons; the market is more accurate near resolution ("slower information aggregation compared to markets when resolution nears"). Context ablation ranking: market data + news > market only > news only > none, with market-only close to the best — [Prophet Arena arXiv 2510.17638](https://arxiv.org/html/2510.17638v2)
- [PP, Nov 2025] AIA Forecaster (agentic search + supervisor + statistical calibration; o3-era models). ForecastBench FB-7-21 (498 q): AIA 0.1076 vs superforecaster median 0.1110 vs o3 0.1221. **MarketLiquid (1,610 liquid-market questions): AIA 0.1258 vs market consensus 0.1106 — the system loses to the market**, but a simplex-regression ensemble puts weight 0.33 [0.12, 0.47] on AIA and 0.67 [0.53, 0.80] on the market and scores 0.106 leave-one-out, better than either alone — [AIA Forecaster arXiv 2511.07678](https://arxiv.org/html/2511.07678v1)
- [PR, ICLR 2026; secondary summary only] FutureX live benchmark, 25 models/agents: human experts outperform LLM agents on most difficulty tiers; best models win 33–37% vs Wall Street analysts on S&P 500 earnings; authors also analyse vulnerability to fake web pages — [FutureX arXiv 2508.11987](https://arxiv.org/abs/2508.11987v3)

### Inferences
- The trend is real on *no-market* questions (≈0.015 Brier/yr on ForecastBench; Pro–bot gap on Metaculus shrank from ≈−20 to ≈−1 in a year). But every comparison that uses a liquid market price as baseline lands on "ties at best": Prophet Arena (0.184 vs 0.187, inside the ±0.006 band), AIA MarketLiquid (worse than market), copier-line analysis (0 of 527 significantly better). This supports setting belief = market for a domain (football 1X2) whose market is far more liquid than Kalshi/Polymarket questions.
- Where LLMs look best versus markets is at long horizons and on thin markets — the opposite of a football match priced within 48 hours of kickoff.
- Reported "parity" depends heavily on the reference: a frozen 2024 individual-superforecaster snapshot, not a live aggregated team; treat mid-2026 parity headlines as provisional until the fall-2026 superforecaster re-elicitation is published.

### Gaps
- No official ForecastBench/FRI update after July 2026 was found; whether the fall-2026 fresh superforecaster round has been published is unknown.
- Prophet Arena's sports-only Brier and its exact ablation values are in figures that could not be read.
- FutureX per-domain (sports) numbers were not retrieved.

---

## 2. Sports-specific LLM forecasting 2024–2026: any credible case of beating closing odds? Contamination and leakage handling

### Takeaway
Five independent 2026 World Cup studies (4–13 frontier models each, 56–104 matches, all prospective) and one season-long betting benchmark converge: frontier LLMs with web search reproduce the bookmaker's ranking, tie the market's Brier within noise at best, and do not profit. No credible case of beating closing odds was found. All sports evidence is from a single tournament of 104 matches (plus one simulated EPL season), so none of it can detect small edges.

### Cited Findings
- [PP, Jul 2026] WC2026-Agents — Claude Opus 4.8, GPT-5.5 (high reasoning), Gemini 3.1 Pro, Grok (Expert), web search on, forecasts ≈24 h before kickoff, byte-identical prompts, n = 104. Three-outcome Brier: **market 0.4688**; Claude 0.4705; Grok 0.4706; ChatGPT 0.4729; Gemini 0.4828 (no CIs reported). Accuracy 65.4–68.3% vs market 68.3%. Agents' probabilities correlate r = 0.97–0.99 with market-implied probabilities; same top pick in 92% of matches. ROI on own picks −18.1% to +10.3%; flat-staking the market favourite beat all four; "fading the market is unprofitable for all four agents". Limitation stated by authors: odds are *opening* lines from mostly one bookmaker, not closing consensus — [arXiv 2607.17765](https://arxiv.org/html/2607.17765)
- [PP, Jul 2026] LLM-SoccerArena — 7 models (GPT-5.5, Claude Opus 4.8, Gemini 3.1 Pro Preview, Grok 4.3, DeepSeek V4 Pro, Qwen 3.7 Max, Mistral Large 2512); factorial design over information access, prompt and horizon (stage opening / T−24h / T−2h); n = 104. **Best configuration (Gemini, open-book, T−2h) Brier 0.497 vs de-vigged closing consensus 0.498.** Web access improves Brier 0.535 → 0.512 at T−24h (paired diff 0.0228, 95% CI [0.0044, 0.0403], Holm p = 0.045). Horizon gains are tiny: stage-opening → T−24h 0.0054; **T−24h → T−2h only 0.0021**. None of 21 pairwise model comparisons significant after Holm correction. Odds were deliberately *not* in the prompt, but open-book rationales mention markets/odds 60.2 pp more often than closed-book ones — [arXiv 2607.24573](https://arxiv.org/html/2607.24573). A search-result summary of the paper adds that "no model beat the closing line after the prespecified correction" (appendix figures not read directly) — [arXiv 2607.24573 PDF](https://arxiv.org/pdf/2607.24573)
- [PP, Aug 2026] WorldCup Arena — Claude Opus 4.8, GPT-5.5, Gemini 3.1 Pro Preview, Kimi K2.6, GLM-5.2, Doubao Seed 2.0 Pro; maximum thinking, native search; seven-market card per match; 4,494 scored predictions. 1X2 accuracy: model mean 63.9% (range 61.5–66.3), majority vote 65.4%, bookmaker favourite 64.4%. Models side with the bookmaker favourite in 85.6–90.4% of matches. **Models predicted 8–14 draws against 27 that occurred**; 28.0% of all scoreline picks were 2–1. Handicap market: 54.5% vs 53.8% baseline. Leader finishes first in only 53.6% of bootstrap resamples; three different models "win" under five alternative scoring designs — [arXiv 2608.04008](https://arxiv.org/html/2608.04008)
- [PP, Jul 2026, abstract only] WorldCupArena (different group; language models and deep-research agents): "only small gains" over betting-market and fan baselines on result and exact-score accuracy, "clearer gain" on a partial-credit scoreline metric — [arXiv 2607.18084](https://arxiv.org/abs/2607.18084). A secondary write-up reports Claude Opus 4.7 with search at 70.7% result accuracy vs 68.3% for a BetVictor odds baseline (unverified; a 2.4 pp gap on 104 matches is ≈2–3 matches) — [aiweekly summary](https://aiweekly.co/alerts/worldcuparena-grades-13-ai-models-on-104-fifa-2026-matches)
- [PP, Sep 2026, abstract only] Multi-agent study on the final 56 World Cup matches, single frontier model in four roles: the news specialist had the highest probability-weighted Top-3 scoreline utility and *matched* (did not beat) the betting market on Top-3 exact-score hits — [arXiv 2609.12495](https://arxiv.org/abs/2609.12495)
- [PP, Apr 2026] KellyBench — agents run a simulated 2023/24 EPL season with a sandbox (no network), must build models and stake to maximise log-wealth; 5 seeds each. Mean ROI: GPT-5.4 −7.9%, Claude Opus 4.6 −11.2%, GLM-5 −51.6%, Gemini 3.1 Pro −66.0%, Kimi K2.5 −89.6%; 3 of 25 seeds profitable, 6 of 25 ruined. Baselines: human quant (≈2 yrs experience) +5.1%; Dixon–Coles −15.4% (still better than three of five frontier models). Bookmaker margin ≈5.3%. Authors' rubric: best model scored 26.5% of expert sophistication vs 73.1% for the human quant; models wrote Kelly code but did not use it and rarely retrained — [arXiv 2604.27865](https://arxiv.org/html/2604.27865)
- [PR, ICLR 2026] Prophet Arena is 76% sports by event count and finds market ≈ best LLM (see section 1) — [arXiv 2510.17638](https://arxiv.org/html/2510.17638v2)

**Contamination / leakage handling in these studies**
- "Leakage-free by construction": forecasts timestamped before kickoff; results linked only afterwards; frozen hashed snapshot; snapshot/kickoff/template locks; all 171 prompts archived — [arXiv 2608.04008](https://arxiv.org/html/2608.04008), [arXiv 2607.24573](https://arxiv.org/html/2607.24573)
- Search is not guaranteed to run: search observed in only 84.5% of open-book forecasts (48.4–100% by model) in LLM-SoccerArena; confirmed in 757 of 848 responses in WorldCup Arena — [arXiv 2607.24573](https://arxiv.org/html/2607.24573), [arXiv 2608.04008](https://arxiv.org/html/2608.04008)
- KellyBench (retrospective) relies on a no-network sandbox; one GPT-5.4 trace recognised a known match result from memory and then chose not to use it — [arXiv 2604.27865](https://arxiv.org/html/2604.27865)
- A commentary on one World Cup study stresses that beating an *opening* line says more about timing than accuracy; the closing line is the correct benchmark — surfaced in search results for [arXiv 2607.17765](https://huggingface.co/papers/2607.17765)

### Inferences
- The reader's own prospective result (LLM whole-match probability ≈ market, residual −0.2 pp, CI includes 0) is exactly what the outside literature finds with newer models and live search (0.497 vs 0.498; r = 0.97–0.99 with market). Setting belief = de-vigged market is the literature-consistent choice.
- Because open-book models find and cite odds on their own (Claude cited the market in 100% of forecasts in one study), an LLM "independent" probability produced with web search is largely a noisy copy of the market. This is a measurement hazard for any experiment that claims to compare "LLM read" with "market".
- Systematic LLM biases relevant to "exclude an outcome" decisions: draws are massively under-predicted as picks (8–14 vs 27), scorelines collapse to 2–1, and models follow the favourite ≈86–90% of the time. An LLM that is allowed to *exclude* outcomes will tend to exclude the draw and the underdog — i.e. reproduce the favourite–longshot ordering the market already encodes, with an extra anti-draw tilt.
- The two World Cup Brier baselines differ (0.4688 vs 0.498 for "the market" on the same 104 matches); the papers use different odds sources (one-bookmaker opening lines vs de-vigged closing consensus) and possibly different treatment of knockout matches. Cross-paper numbers should not be compared.

### Gaps
- No LLM forecasting study on club football leagues, NBA or tennis with a closing-line baseline was found (searches returned only World Cup work). All football evidence is national-team tournament football with n ≤ 104.
- Full text of 2609.12495 (HTML returned 404) and 2607.18084 not read; exact utilities, CIs and the model used in 2609.12495 are unknown.
- No study reports a hallucination/factual-error audit of the match dossiers or search results used (WorldCup Arena explicitly does not).

---

## 3. Do LLM ensembles provide independent information? Evidence on ensemble / debate / critic / multi-agent designs

### Takeaway
Errors are highly correlated across frontier models, and more so the better the models are; simple averaging gives a small noise-reduction gain, and extra "critic" or "meta" stages add nothing reliable. Deliberation helps a little only when the agents are genuinely different models or hold genuinely different evidence.

### Cited Findings
- [PR, ICML 2025] Across 350+ LLMs on two leaderboards, when two models are both wrong they give the *same* wrong answer 60% of the time on one leaderboard; more accurate models have more correlated errors even across providers and architectures — [Kim et al., Correlated Errors in LLMs, PMLR 267](https://proceedings.mlr.press/v267/kim25e.html)
- [PP] Football: mean pairwise correlation of H/D/A probabilities across 7 models = 0.943; mean Jensen–Shannon divergence 0.0044; equal-weight ensemble improves on the mean member by only 0.0047 Brier and is not significantly better than any single model after Holm correction — [arXiv 2607.24573](https://arxiv.org/html/2607.24573)
- [PP] Football: models agree with one another on 76.0% of matches while being right on 63.9% ("agree far more often than they are correct"); majority vote 65.4% is within noise of the best single model 66.3% — [arXiv 2608.04008](https://arxiv.org/html/2608.04008)
- [PP] Football: four agents share the same top pick in 92% of matches; ChatGPT and Grok agree 100% — [arXiv 2607.17765](https://arxiv.org/html/2607.17765)
- [PP, abstract only] Football multi-agent pipeline (quant specialist → news specialist → critic → meta-agent, one model): specialists agreed on ≥2 of 3 scorelines in 50 of 56 matches; the meta-agent never produced more than one scoreline outside the specialists' combined set; critic and meta-agent "do not necessarily create complementary information" or beat the strongest specialist — [arXiv 2609.12495](https://arxiv.org/abs/2609.12495)
- [PP, Dec 2025] Deliberation experiment, 202 resolved Metaculus binaries, GPT-5 / Claude Sonnet 4.5 / Gemini 2.5 Pro: diverse-model groups with shared info improved log loss 0.501 → 0.481 (p = 0.017; Brier −0.009, p = 0.014); **homogeneous groups (three copies of one model) got slightly worse (+0.020 log loss, p = 0.14)**; no multiple-comparison adjustment; giving agents extra information did not significantly improve independent forecasts — [Schneider & Schramm arXiv 2512.22625](https://arxiv.org/html/2512.22625v1)
- [PP] AIA Forecaster: single run 0.1182 → mean of 10 runs 0.1140 (median 0.1138); agentic supervisor 0.1125 vs non-agentic supervisor 0.1168 vs best-of-k 0.1191 — i.e. averaging repeated runs captures most of the gain; a supervisor that does *new search* to reconcile disagreements adds a little, one that only re-reads adds none — [arXiv 2511.07678](https://arxiv.org/html/2511.07678v1)
- [BL, Metaculus] Bot-team quality peaks at 2–10 bots and declines beyond that — [FutureEval Spring 2026](https://www.lesswrong.com/posts/wZBbDqzfBjYG58CxK/futureeval-spring-results-pros-beat-bots-but-the-gap-is)
- [PP, theory + method; from search summary, not read in full] Standard multi-agent debate is argued to be a martingale on belief correctness (cannot beat majority voting in expectation) under correlated errors; "InfoDelphi" (private evidence subsets per agent) reports 12–18% Brier improvement on 375 Polymarket-derived questions — [arXiv 2607.01661](https://arxiv.org/pdf/2607.01661), [arXiv 2603.06801](https://arxiv.org/pdf/2603.06801)
- [PR, IJF 2023; via search summary] In the BIN framework, simple averaging works almost entirely by reducing noise, whereas prediction markets and Bayesian aggregators also exploit information and bias pathways — [Satopää et al. 2023, IJF 39(1)](https://econpapers.repec.org/RePEc:eee:intfor:v:39:y:2023:i:1:p:470-485)

### Inferences
- A second LLM reader that sees only the first analyst's written evidence is the "non-agentic supervisor" / "critic" case: the literature predicts it adds no information and that its agreement with the first reader is high for reasons unrelated to correctness. Its legitimate use is the one the reader already assigns it: measuring *reproducibility of the evidence → rubric mapping* (noise), not confidence.
- If the goal were more information rather than a noise measurement, the levers with evidence are (a) different base models, (b) different evidence sets per agent, and (c) letting the reconciler run new searches — not more rounds of discussion among copies of the same model.
- Inter-model (or inter-reader) agreement should not be used as a confidence signal: agreement 76% vs accuracy 64% in football, and shared-wrong-answer rates of 60%.

### Gaps
- No study measures Cohen's κ between LLM readers on a fixed sports rubric or relates such κ to outcome accuracy.
- The InfoDelphi and debate-martingale results were seen only through search summaries; magnitudes unverified.

---

## 4. Does giving the LLM the market price help or hurt? "Market + adjustment" versus free forecasting

### Takeaway
Showing the price makes the LLM's score better but usually not better than the price itself; models collapse onto it (ρ ≈ 0.99). The only designs with positive evidence treat the market as the prior and give the LLM a small, statistically estimated weight, or use it as a disagreement-triggered reviewer — and the gains are small and come from prediction markets much thinner than football closing odds.

### Cited Findings
- [PP] AIA Forecaster: adding market prices to the prompt improves Brier 0.116 → 0.103 (no search) and 0.085 → 0.075 (full search) on the FB-Market subset (76 questions) where the market alone scores 0.096; authors warn price access "masks" capability differences. On the large liquid set (1,610 q) AIA 0.1258 vs market 0.1106; optimal ensemble weight on the LLM 0.33 [0.12, 0.47]; ensemble 0.106 — [arXiv 2511.07678](https://arxiv.org/html/2511.07678v1)
- [PP, as reported inside the AIA paper / search summary] In Karger et al. (ForecastBench, 2024) the best LLM, which had the market price in its prompt, scored 0.109 on a subset where the market price alone scored 0.096 — it "would perform better if it simply output the market price" — [AIA Forecaster arXiv 2511.07678](https://arxiv.org/pdf/2511.07678)
- [BL] ForecastBench baseline models: 51.5 (index) without the price, 68.1 with it, 70.93 for copying it; zero of 527 entries significantly beat the copier after FDR correction — [The copier line](https://forum.effectivealtruism.org/posts/8YuG9EuhyYqaNBt7F/the-copier-line-what-forecastbench-s-market-scores-actually)
- [BL] GPT-4.5 with market forecasts in the prompt: correlation 0.994 with the market, exact market value on 26/122 questions, median deviation 0.5 pp — [Good Judgment](https://goodjudgment.substack.com/p/what-forecastbench-doesnt-measure)
- [PP, Feb 2026] Earnings-call "mention markets": Market-Conditioned Prompting treats the market probability as a prior to be updated by text; abstract states the mixture of market and MCP "outperforms the market baseline" and is more robust than either alone — [Kim et al. arXiv 2602.21229](https://arxiv.org/abs/2602.21229). Numbers from a search summary of the paper (not read directly): price as plain context 0.1674; MCP 0.1470; market alone 0.1402; mixture 0.1392 — [arXiv 2602.21229 PDF](https://arxiv.org/pdf/2602.21229)
- [PR] Prophet Arena context ablation: market data only is close to market + news; news only is clearly worse; no context is worst — [arXiv 2510.17638](https://arxiv.org/html/2510.17638v2)
- [BL, FRI] Cassi's design: forecast independently, then compare with the market; only when the disagreement is significant does an LLM review and possibly adjust; worth ≈0.01 Brier on ForecastBench — [FRI](https://forecastingresearch.substack.com/p/llms-are-closing-the-gap-on-human)
- [PR] Halawi et al.: system + crowd average 0.146 vs crowd alone 0.149 — [arXiv 2402.18563](https://arxiv.org/html/2402.18563v1)
- [PR, Science Advances 2024] GPT-4 / Claude 2 improved 17–28% when shown the human median — [LSE record](https://researchonline.lse.ac.uk/id/eprint/125626)
- [PP] LLMs hedge toward 0.5 (a true 0.85 reported as ≈0.6); Platt scaling with fixed √3 improved AIA's Brier 0.1140 → 0.1076, but the correction "helps only when initial forecasts fall on the correct side of 0.5" — [arXiv 2511.07678](https://arxiv.org/html/2511.07678v1)
- [PP] Football: models not shown odds still retrieve and cite them (60.2 pp more market mentions in open-book rationales; 12–100% of forecasts cite the market) — [arXiv 2607.24573](https://arxiv.org/html/2607.24573), [arXiv 2607.17765](https://arxiv.org/html/2607.17765)

### Inferences
- "LLM as free forecaster" is dominated; "LLM shown the price" degenerates to copying with small noise. The only empirically supported role for LLM-derived probability is a *shrunk mixture* (weight ≈ 0.1–0.3 on prediction markets). On football closing odds the corresponding weight has not been shown to differ from zero anywhere in the literature, which matches the reader's own null.
- Two results (AIA MarketLiquid, mention markets) show a forecaster can be *worse* than the market standalone and still earn positive weight in a combination. The correct promotion test for any LLM signal is therefore an encompassing/combination test against the market (weight with bootstrap CI), not a head-to-head Brier comparison.
- The reader's design choice to hide the LLM's own probability from the decision layer and use it only for categorical "structure" avoids the anchoring/copying problem; but because the analyst has live web search, it will see odds anyway — the rubric answers should be audited for answers whose only "source" is the price or price-derived commentary.

### Gaps
- No study tests market-prior + LLM adjustment on sportsbook closing odds. All positive mixture evidence is from Kalshi/Polymarket-type markets.
- Full numeric table of 2602.21229 not read directly.

---

## 5. Value of news / unstructured information: do injuries, lineups, team news, motivation carry information not yet in prices? Timing of absorption

### Takeaway
Web/news access is worth ≈0.02 three-outcome Brier to an LLM relative to its own closed-book forecast — but that only lifts it *to* the market, not past it, and almost none of the gain arrives in the final 24 hours when lineups come out. Peer-reviewed evidence that pre-match team news is not in closing prices is essentially absent; the few academic hints of exploitable context (end-of-season match significance) are 20+ years old.

### Cited Findings
- [PP] Open-book vs closed-book LLM football forecasts: Brier 0.512 vs 0.535 (diff 0.0228, CI [0.0044, 0.0403]); moving from T−24h to T−2h (the lineup window) improves open-book Brier by only 0.0021; best open-book T−2h configuration 0.497 vs closing consensus 0.498 — [arXiv 2607.24573](https://arxiv.org/html/2607.24573)
- [PP, abstract only] A "news specialist" agent (injuries, tactics, press conferences) was the strongest single agent on 56 World Cup matches and matched the market on Top-3 exact-score hits; authors conclude rapidly changing unstructured information "can be a useful forecasting input" — [arXiv 2609.12495](https://arxiv.org/abs/2609.12495)
- [PR] Prophet Arena: LLMs show "slower information aggregation compared to markets when resolution nears"; news sources alone are worse than market data alone; adding news to market data mainly reduces variance — [arXiv 2510.17638](https://arxiv.org/html/2510.17638v2)
- [PP] AIA: agentic search is the largest single component (live closed markets, no price in prompt: 0.1002 with search vs 0.3609 without, n = 64) — search matters enormously relative to *no information*, not relative to the market — [arXiv 2511.07678](https://arxiv.org/html/2511.07678v1)
- [PR, Journal of Forecasting 2004] Goddard & Asimakopoulos, ordered probit on ten years of English league data: the match's significance for end-of-season outcomes, cup involvement, and distance between the teams' home towns all improve the model beyond past results; a strategy selecting end-of-season bets with favourable model expected return "appears capable of generating a positive return" (weak-form efficiency test; 1990s fixed-odds data) — [RePEc record](https://econpapers.repec.org/RePEc:jof:jforec:v:23:y:2004:i:1:p:51-66)
- [PR, Economic Journal 2014] Croxson & Reade: betting-exchange prices update "swiftly and fully" to goals scored just before half-time (in-play news) — [Reading repository](https://centaur.reading.ac.uk/34884/)
- [Working paper / PR] Angelini, De Angelis & Singleton, Betfair Exchange, 1,004 EPL matches: pre-match result market shows mispricing consistent with a reverse favourite–longshot bias; in-play mispricing grows when news is a surprise (e.g. goal by the longshot) — [Reading football research](https://research.reading.ac.uk/football-research/?p=735)
- [BL, practitioner claims without data] Confirmed lineups are released ≈60–90 minutes before kickoff and odds begin adjusting within 1–3 minutes — [Tipsterwin24](https://www.tipsterwin24.com/articles/observing-lineup-announcement-timing-effects-on-live-odds-adjustments-during-midweek-european-soccer-fixtures/), [bettista blog](https://bettista-landing.pages.dev/blog/pre-kickoff-ev-signals). These are uncited practitioner assertions.
- [BL, tipster opinion] Claims that dead-rubber matches are priced "on reputation rather than motivation" come from betting-tip articles with samples of a handful of matches — [Goal.com](https://www.goal.com/en-gb/betting/opinion/value-in-dead-rubber-games-big-5-leagues/A%3Ablt6c2cca8eb23cc475)

### Inferences
- News research is necessary to reach the market, not to beat it: the closed-book LLM is 0.02–0.04 Brier worse than the market, the open-book LLM is level. For a system whose belief is already the market, the marginal *probability* value of pre-match news research is therefore approximately zero in expectation — consistent with the reader's finding that research tags carry no reproducible signal.
- The very small T−24h → T−2h gain suggests that either (a) lineup information is already largely anticipated in prices and in the T−24h news, or (b) LLMs fail to exploit it. Either way, the literature gives no support for upgrading conviction on the basis of late team news unless the market has demonstrably not moved.
- The one place the news agent adds something in these studies is *relative to a statistics-only agent*, i.e. it supplies facts the model lacked. That maps to "premise correction" (getting the facts right), not to an edge over prices.
- Match-significance / end-of-season effects were found predictive in the 1990s English data; whether modern closing lines already embed them is untested in the sources found. Treat motivation as "decides which side the story is on", not as a priced-vs-unpriced claim.

### Gaps
- **The 2026 SSRN paper on lineup information vs closing odds (five European leagues, 7,801 matches) could not be found** in four differently worded searches; its findings are not represented here.
- No peer-reviewed event study of football odds around team-news or lineup release (timing, magnitude, residual predictability) was found; only blogs.
- No academic study of dead-rubber / rotation-before-Europe pricing in modern closing odds was found.
- Injury-news pricing evidence found is NFL-only (a 2025 undergraduate thesis attributing weekly line moves to sharp action rather than injury news) and not transferable — [Claremont thesis](https://scholarship.claremont.edu/cmc_theses/3975)

---

## 6. Judgmental forecasting literature: tipsters vs odds; judgmental adjustment; Tetlock/Good Judgment on granularity, noise, rubrics; rater agreement vs accuracy

### Takeaway
Thirty years of evidence says expert football judgment is worse than odds standalone but can add a little in combination; that small adjustments to a good baseline usually hurt and revisions of first judgments reduce accuracy; and that most achievable improvement in human forecasting comes from noise reduction, not new information. Agreement between raters is necessary but not sufficient for validity, because raters share errors.

### Cited Findings

**Tipsters and experts vs odds (football)**
- [PR, Journal of Forecasting 2009] Spann & Skiera, German Bundesliga, 678 games forecast by all three methods: prediction market ≈54% and betting odds ≈54% correct vs tipsters ≈43%; markets and odds perform equally and "strongly outperform" tipsters — [RePEc record](https://ideas.repec.org/a/jof/jforec/v28y2009i1p55-72.html), summary at [Kendall blog](https://graham-kendall.com/blog/?p=490)
- [PR, IJF 2000] Forrest & Simmons, English newspaper tipsters: tipsters beat random selection but did worse than always picking the home win; forecasts were highly dispersed and ignored public information; yet (as later summarised) tipster forecasts "did improve market forecasts when used in conjunction" — [IJF 16(3) record](https://ideas.repec.org/a/eee/intfor/v16y2000i3p317-331.html), characterisation via [Kendall blog](https://graham-kendall.com/blog/?p=490) and [UEA accepted manuscript](https://ueaeprints.uea.ac.uk/67529/4/Accepted_manuscript.pdf)
- [PR, IJF 2005] Andersson, Edman & Ekman, 2002 World Cup: soccer experts did no better (often worse) than less-informed participants — as summarised in [Kendall blog](https://graham-kendall.com/blog/?p=490)
- [PR, IJF 2005] Forrest, Goddard & Simmons, ≈10,000 English matches: odds-setters treated as expert forecasters; challenges the view that subjective expert forecasts must be inferior to statistical models — [Salford repository](https://salford-repository.worktribe.com/output/1472154/odd-setters-as-forecasters-the-case-of-english-football)
- [PR, Journal of Prediction Markets 2014] Reade: bookmakers, prediction markets and tipsters compared; events that are more predictable and information-rich are forecast better by all — [Reading repository](https://centaur.reading.ac.uk/37915/)
- [PR, J. Behavioral and Experimental Economics 2020] Singleton, Reade & Brown, 150 forecasters × 380 EPL matches (2017/18): **revisions to initial scoreline forecasts produced significantly worse accuracy** — forecasters would have done better sticking with their first judgment — [UEA eprints](https://ueaeprints.uea.ac.uk/id/eprint/73390/)

**Judgmental adjustment of statistical forecasts**
- [PR, IJF 2009] Fildes, Goodwin, Lawrence & Nikolopoulos, >60,000 forecasts from four supply-chain companies: larger adjustments tended to improve accuracy; **smaller adjustments often damaged it**; positive (upward) adjustments were much less likely to help than negative ones and were more often in the wrong direction — an optimism bias; adjustments improved accuracy on average in three of the four companies — [Manchester record](https://research.manchester.ac.uk/en/publications/effective-forecasting-and-judgmental-adjustments-an-empirical-eva/), [RePEc](https://econpapers.repec.org/RePEc:eee:intfor:v:25:y:2009:i:1:p:3-23)
- [Practitioner journal, Foresight 2007] Fildes & Goodwin: 75% of forecasts were adjusted; small adjustments did not materially improve accuracy and sometimes worsened it — [Foresight issue 8](https://forecasters.org/wp-content/uploads/Good-and-Bad-Judgment-in-Forecasting_Issue8.pdf)
- [BL, secondhand report of a 2020 working paper] Only 51.3% of market-intelligence adjustments improved accuracy; <45% of the smallest adjustments did — [SAS forecasting blog](https://blogs.sas.com/content/forecasting/2020/03/05/the-difficult-step-in-effecting-forecasting-process-change-1-of-2)

**Tetlock / Good Judgment findings**
- [PR, Management Science 2021] BIN model (Satopää, Salikhov, Tetlock & Mellers): decomposes accuracy into bias, information and noise; **noise reduction plays the dominant role in every intervention studied (training, teaming, tracking)**, even debiasing training — [RePEc](https://econpapers.repec.org/RePEc:inm:ormnsc:v:67:y:2021:i:12:p:7599-7618). A secondary summary gives the rough split for superforecasters vs regular forecasters as ≈50% noise, 25% bias, 25% information — [Morgan Stanley, "BIN There, Done That"](https://www.morganstanley.com/im/en-us/financial-advisor/insights/consilient-observer/bin-there-done-that-us.html)
- [PR, International Studies Quarterly 2018] Friedman, Baker, Mellers, Tetlock & Zeckhauser, 888,328 geopolitical forecasts: coarsening numeric probabilities into verbal-phrase bins "consistently sacrifices predictive accuracy"; holds across forecaster types — [Harvard Kennedy School record](https://www.hks.harvard.edu/publications/value-precision-probability-assessment-evidence-large-scale-geopolitical-forecasting)
- [PR, ACM TiiS 2025] Schoenegger, Park, Karger, Trott & Tetlock, n = 991: an LLM assistant improved lay forecasters' accuracy by 24–28% vs control; *even a deliberately overconfident, base-rate-neglecting assistant helped*; authors caution outlier items drive part of the effect (baseline is lay humans, not a market) — [arXiv 2402.07862](https://arxiv.org/abs/2402.07862)
- [PR] Selective forecasting / abstention: Halawi et al.'s system beats the crowd only in a selective setting (it forecasts where conditions favour it and defers otherwise) — [arXiv 2402.18563](https://arxiv.org/html/2402.18563v1)

**Rater agreement vs accuracy**
- [PR, Psychometrika] Group validity depends as much on the mean inter-judge correlation as on mean individual validity; experts are correlated because they share cues *and* share errors (cites Einhorn 1974, "Expert judgment: some necessary conditions and an example") — [Broomell & Budescu, "Why are experts correlated?"](https://www.cambridge.org/core/journals/psychometrika/article/why-are-experts-correlated-decomposing-correlations-between-judges/86C1500D8A4DE8C5ADB5BE2E3DAA9E03)
- [BL, methodological guide] High inter-rater agreement "cannot ensure validity"; two raters can share the same mistake; agreement shows consistency, comparison with a reference shows correctness — [Kili: inter-rater reliability](https://kili-technology.com/blog/inter-rater-reliability)
- [PP, football LLM analogue] Six LLMs agree on 76.0% of matches but are right on 63.9% — [arXiv 2608.04008](https://arxiv.org/html/2608.04008)

### Inferences
- The human literature and the LLM literature tell the same story: an informed judge (tipster, pundit, LLM analyst) is worse than odds alone and largely redundant with them; the combination weight is small but can be positive. The reader's architecture — market as belief, judgment confined to categorical structure and fact-checking — is the conservative reading of this literature.
- Fildes et al. give a direct rule for adjustment layers: **permit only large, well-evidenced, preferably "negative" (confidence-reducing) interventions; forbid small nudges.** In the reader's terms: the LLM may veto a single-pick (downgrade) on a hard sourced fact, but should not make marginal upgrades. The asymmetric finding (upward/optimistic adjustments are the harmful ones) argues that "licence to single-pick" should be harder to earn than "licence revoked".
- Singleton et al. (revisions worsen accuracy) and the Metaculus failed-replication of an optimised prompt both warn against sale-day re-research that rewrites earlier reads without new hard facts.
- BIN: structured rubrics, fixed question lists and a second reader are noise-reduction devices, and noise reduction is where most human gains come from. But noise reduction can only bring a judge up to the information it has — it cannot exceed a market that already aggregates that information. Expect the rubric to make the LLM *consistent*, not *better than price*.
- Friedman et al. (granularity matters) cuts against collapsing the market probability into coarse tiers for decision purposes: tiering throws away information that is demonstrably real in probability forecasts. Tiers are fine as presentation, but selection logic should rank on the continuous market probability.
- κ between readers measures reliability, which caps validity but does not establish it. High κ on a rubric item whose answers don't predict outcomes is a reliable measurement of nothing; low κ is a reason to drop or rewrite the item.

### Gaps
- Original text of Forrest & Simmons (2000) and Andersson et al. (2005) was not opened; their findings are reported via later summaries.
- Good Judgment Project evidence specifically on *abstention rules* (when forecasters should skip questions) and on *checklists* was not located in this session; Tetlock-school evidence on structured rubrics is represented only indirectly (BIN noise result, training effects).
- Kahneman–Sibony–Sunstein "Noise" and Einhorn (1974/1986) were not retrieved directly.

---

## 7. LLM hallucination / false-premise rates in retrieval-based (sports) research; citation-grounded verification

### Takeaway
There is no published audit of factual-error rates in LLM football research dossiers. General evidence says search-grounded agents fabricate or mis-attribute a non-trivial share of citations (URL fabrication 3–13%; broader citation-hallucination estimates 11–57%), that deep-research agents are the worst offenders per report, and that generated rationales do not establish which evidence actually drove a forecast.

### Cited Findings
- [PP, Apr 2026] Across 10 models/agents on DRBench and 3 on ExpertQA, hallucinated-URL rates are 3–13% and 5–18% of URLs do not resolve; deep-research agents have the highest rates despite producing the most citations — [Rao, Wong & Callison-Burch, arXiv 2604.03173](https://www.alphaxiv.org/abs/2604.03173)
- [PP, May 2026] Benchmark of 14 LLMs on source attribution: factual accuracy is the hardest and most discriminating dimension of citation quality; cites prior work reporting citation-hallucination rates of 11–57% in deployed models (range attributed to a secondary source) — [arXiv 2605.06635](https://arxiv.org/html/2605.06635)
- [PP, Jan 2026] DeepHalluBench, six deep-research agents: "no system achieves robust reliability" at the trajectory level — [arXiv 2601.22984](https://arxiv.org/pdf/2601.22984)
- [PP/benchmark page] DeepTRACE audit: an example scorecard lists GPT-5 Deep Research citation accuracy 79.1% (from a benchmark page, not verified against the paper) — [alphaXiv DeepTRACE](https://www.alphaxiv.org/benchmarks/microsoft/deeptrace)
- [PR] Prophet Arena error analysis: key bottlenecks are "inaccurate event recall" (models claim to recognise events and are frequently wrong, esp. Llama 4 Scout and Gemini 2.5 Flash) and "misunderstanding of data sources"; adding sources can *confound* predictions in some categories — [arXiv 2510.17638](https://arxiv.org/html/2510.17638v2)
- [PP] Football: rationales are "generated text" that "do not reveal private reasoning or establish which evidence caused a forecast"; search actually ran in only 84.5% of "open-book" forecasts (48.4–100% by model); evidence labels came from an LLM annotator checked against a human audit of 196 rationales — [arXiv 2607.24573](https://arxiv.org/html/2607.24573)
- [PP] Football: search confirmed in 757 of 848 stored responses; no audit of dossier factual accuracy was performed — [arXiv 2608.04008](https://arxiv.org/html/2608.04008)
- [PP] Football self-knowledge: after the match, agents label their own wrong picks "incorrect" only 36–86% of the time (ChatGPT softens 55% of its errors to "partially correct") — post-hoc LLM self-assessment is unreliable — [arXiv 2607.17765](https://arxiv.org/html/2607.17765)
- [PP] Foreknowledge-leak detection with an LLM judge has poor precision: in a manual audit of 502 search traces, 16 true positives vs 65 false positives (and 9 false negatives); ≈1.65% of search results contained foreknowledge — [arXiv 2511.07678](https://arxiv.org/html/2511.07678v1)
- [BL] Good Judgment's trials: AI "presupposed nonexistent data", wrote ambiguous resolution criteria and missed political context when formulating questions — [Good Judgment](https://goodjudgment.substack.com/p/what-forecastbench-doesnt-measure)
- [PR, NAACL 2024] SportQA (70,000+ multiple-choice questions): LLMs handle basic sports knowledge but lag humans on scenario-based reasoning; benchmark is rules/history, not current injuries or lineups — [SportQA arXiv 2402.15862](https://arxiv.org/html/2402.15862v2)
- [PR; secondary summary] FutureX analyses agents' vulnerability to fake web pages — [arXiv 2508.11987](https://arxiv.org/abs/2508.11987v3)

### Inferences
- A "sourced answers only; unsourced → abstain" contract with URL + verbatim quote is the mainstream mitigation and is well-motivated; but URL presence is not sufficient (3–13% fabricated, more unsupported). A cheap mechanical check — fetch the URL, confirm the quoted sentence exists, confirm the page date precedes kickoff — addresses the best-documented failure mode.
- Because search silently fails to run in 10–15% of "search-enabled" calls, each research record should log whether retrieval actually occurred; a rubric "yes" from a run with no retrieval is a memory answer and should be treated as unsourced.
- The second reader re-reading only written evidence cannot catch a fabricated or stale source (it inherits the premise). Premise-correction needs an *independent retrieval* step, not a re-read — parallel to the AIA finding that only the agentic (searching) supervisor added value.
- Post-match LLM self-grading (36–86% honest on own errors) should not be used to keep the premise-correction ledger; grade against external results/facts.

### Gaps
- **No study quantifies false-premise rates (wrong injury status, wrong fixture context, stale team news) in LLM football research.** The reader's own premise-correction ledger (e.g. dozens of corrections per issue) appears to be more evidence than exists in the literature.
- Claim-level support rates (as opposed to URL validity) for 2026-generation models with native search were not retrieved from a primary source.

---

## 8. Design guidance: abstention, measuring incremental information over a market baseline with small samples, avoiding outcome leakage, and promoting an LLM-derived signal

### Takeaway
The literature supports: market as belief; LLM confined to verified facts and large, asymmetric (downgrading) interventions; abstention by default; evaluation only prospectively, as paired differences or combination weights against the market with pre-registered bounds and multiple-testing control; and extreme scepticism toward anything found in a backtest, because samples of ≈100 matches cannot separate even frontier models from each other.

### Cited Findings

**Small samples and statistical power**
- 104 matches: none of 21 pairwise model comparisons significant after Holm; ensemble not distinguishable from members; web-access effect (0.023 Brier) just clears p = 0.045 — [arXiv 2607.24573](https://arxiv.org/html/2607.24573)
- 104 matches: leaderboard leader is first in only 53.6% of bootstrap resamples; three different models rank first under five scoring designs — [arXiv 2608.04008](https://arxiv.org/html/2608.04008)
- ≈100 questions per quarter: Metaculus Pro-vs-bot 95% CIs are ≈7–20 points wide; individual top-10 bot CIs ≈8.5 points wide — [FutureEval Spring 2026](https://www.lesswrong.com/posts/wZBbDqzfBjYG58CxK/futureeval-spring-results-pros-beat-bots-but-the-gap-is)
- 527 entries tested against the market price: 0 significantly better after Benjamini–Hochberg; uncorrected "wins" exist (p = 0.004, 0.017) — [The copier line](https://forum.effectivealtruism.org/posts/8YuG9EuhyYqaNBt7F/the-copier-line-what-forecastbench-s-market-scores-actually)
- Correlated questions shrink effective sample size; a forecaster that goes all-in on one latent scenario can top a leaderboard (winner's curse); recommendation: evaluate across multiple disjoint periods and report mean *and* variance — [Paleka et al., Pitfalls, arXiv 2506.00723 (ICLR 2026)](https://arxiv.org/html/2506.00723v1)
- Deliberation study on 202 questions could only detect ≈0.05 log-loss effects in its weakest arm — [arXiv 2512.22625](https://arxiv.org/html/2512.22625v1)
- [BL, unverified practitioner sources, conflicting] Claims on how many bets are needed to validate an edge range from "50–100 bets using closing-line value" to a dataset where CLV–profit correlation is only 0.42 at 200 bets and 0.81 at 1,200 — [Compare n' Bet guide](https://comparenbet.pages.dev/guide-sample-size-significance), [Sharpery](https://sharpery.vercel.app/research/clv-long-term-profitability)

**Measuring incremental information over the market**
- Combination-weight test: simplex regression of outcome on (LLM forecast, market) with bootstrap CIs and leave-one-out scoring; on 1,610 liquid questions the LLM weight was 0.33 [0.12, 0.47]; on 76 questions the CI was [0.42, 1.00] for one and [0.00, 0.58] for the other — i.e. n ≈ 76 is uninformative, n ≈ 1,600 is informative — [arXiv 2511.07678](https://arxiv.org/html/2511.07678v1)
- "Measure the system's edge over the human crowd, not agreement with it"; when backtesting, provide past market data explicitly so piggybacking is visible — [arXiv 2506.00723](https://arxiv.org/html/2506.00723v1)
- Beating an opening line from one bookmaker is not evidence; use de-vigged closing consensus — limitation acknowledged in [arXiv 2607.17765](https://arxiv.org/html/2607.17765); closing consensus used in [arXiv 2607.24573](https://arxiv.org/html/2607.24573)
- Accuracy and ROI hide what matters; report Brier, log score and calibration together — [arXiv 2506.00723](https://arxiv.org/html/2506.00723v1), [arXiv 2607.17765](https://arxiv.org/html/2607.17765)

**Avoiding outcome leakage**
- Backtests leak through (i) question selection made with knowledge of outcomes, (ii) date-restricted search returning mis-dated or later-edited pages, (iii) retrieval rankers trained on future data, (iv) model knowledge beyond the stated cutoff, (v) scaffolding/system prompts. ≥3.8% of Halawi et al.'s questions needed no forecasting; a weak classifier got >80% on one back-generated dataset — [arXiv 2506.00723](https://arxiv.org/html/2506.00723v1)
- Recommended controls: treat model *release date* (plus a buffer of months) as the knowledge bound; restrict retrieval to reliably dated sources; prefer live prospective evaluation — [arXiv 2506.00723](https://arxiv.org/html/2506.00723v1)
- Prospective football designs: timestamp and store raw responses before kickoff; link outcomes afterwards; hash/freeze the analysis snapshot; lock prompt templates before calling models; archive every prompt — [arXiv 2607.24573](https://arxiv.org/html/2607.24573), [arXiv 2608.04008](https://arxiv.org/html/2608.04008)
- A backtest-optimised prompt underperformed its baseline live (+2.76 vs +4.71) — [11 analyses synthesis](https://www.lesswrong.com/posts/a82q6yd8zKpYk56cF/ai-forecasting-in-2026-what-11-analyses-say)
- LLM-judge leak detectors have ≈20% precision (16 TP / 65 FP) — manual audit needed — [arXiv 2511.07678](https://arxiv.org/html/2511.07678v1)

**Abstention and intervention rules**
- Selective forecasting: the LLM system beats the crowd only on a self-selected subset — [arXiv 2402.18563](https://arxiv.org/html/2402.18563v1)
- Disagreement-triggered review (act only when the system's view differs materially from the market, and then review rather than override) is the Cassi design, worth ≈0.01 Brier on ForecastBench — [FRI](https://forecastingresearch.substack.com/p/llms-are-closing-the-gap-on-human)
- Small adjustments to a baseline hurt; large ones help; upward/optimistic ones are the dangerous kind — [Fildes et al. 2009](https://research.manchester.ac.uk/en/publications/effective-forecasting-and-judgmental-adjustments-an-empirical-eva/)
- Revising first judgments reduces accuracy — [Singleton, Reade & Brown 2020](https://ueaeprints.uea.ac.uk/id/eprint/73390/)
- Calibration corrections help only when the forecast is on the right side of 0.5 — [arXiv 2511.07678](https://arxiv.org/html/2511.07678v1)
- Fading the market was unprofitable for all four agents — [arXiv 2607.17765](https://arxiv.org/html/2607.17765)

### Inferences (design guidance mapped to the reader's system)

*What the literature supports in the current design*
- **belief = de-vigged market**: supported by every market-baselined study found (sections 1, 2, 4). No contrary evidence.
- **Sourced-only rubric with abstention**: supported (section 7); abstention-by-default matches the selective-forecasting and "small adjustments hurt" results.
- **κ as a reliability check that does not enter confidence ranking**: supported (sections 3, 6): agreement ≠ accuracy; same-evidence re-readers add no information.
- **Pre-registered, prospective, single-settlement experiments**: this is the standard the 2026 literature is converging on (leakage-free-by-construction designs; multiple-testing-corrected verdicts).

*What the literature contradicts or flags as risk*
- **"Structure" value is unproven anywhere in the literature.** No study shows an LLM can identify *which* favourites are safer than their price implies, or which outcome can be excluded beyond what the price says. Observed LLM behaviour — follows the favourite 86–90% of the time, under-picks draws 2–3×, accuracy falls in close matches — implies LLM-generated "safe single" and "exclude this outcome" labels will mostly restate the market ranking with an anti-draw bias. The appropriate null for the reader's structure experiment is therefore "LLM-chosen singles vs market top-k of the same size" (which the reader already uses), and exclusions should additionally be benchmarked against "exclude the market's lowest-probability outcome".
- **Tiering/licence thresholds discard probability information** (Friedman et al.). Any licence rule should be tested against a continuous-probability ranking of the same size.
- **Sale-day re-research that rewrites earlier reads** is the judgmental-revision pattern shown to reduce accuracy unless driven by a hard new fact (confirmed lineup, confirmed absence).
- **The LLM's web search sees odds.** Rubric answers can be contaminated by price-derived commentary; "independent" LLM reads in experiments are not independent of the market.

*Concrete improvements the literature suggests*
1. **Asymmetric intervention rule.** Allow the LLM to *remove* a single-pick licence on one verified hard fact (large, downward adjustment), but require a much higher bar — or disallow — LLM-driven *upgrades*. This is the Fildes asymmetry applied to tickets.
2. **Disagreement-triggered review instead of blanket research.** Spend research effort where the rubric/narrative disagrees with the market tier, and treat the output as "review the premise", not "override the price" (Cassi pattern).
3. **Independent retrieval for premise checks.** Replace part of the second reader's re-read with a fresh-search verifier on the 2–3 load-bearing facts per match (who is out, rest days, competition stakes), with mechanical checks: URL resolves, quote present, page dated before kickoff, retrieval actually executed. Log "search ran: yes/no" per record.
4. **Diversity if a second opinion is kept.** If the second reader is meant to add information rather than measure noise, use a different base model and/or a different evidence set; same-model, same-evidence deliberation is at best neutral.
5. **Promotion test = combination weight, not head-to-head.** For any candidate signal, estimate its weight in a logit-space mixture with the market (or the paired Brier/log-loss difference vs market on the affected matches) with bootstrap CI clustered by matchday/issue; promote only if the pre-registered lower bound excludes zero, and only after replication on a second disjoint period. With ≈14 matches per issue, effects of the size seen in the literature (≤0.005–0.02 Brier) need on the order of many hundreds to low thousands of matches; a 30–40-issue ledger can only detect large effects. State the minimum detectable effect in the registration.
6. **Family-wise control across the experiment registry.** The copier-line result (uncorrected "wins" vanish under FDR) applies directly to a registry with a dozen live hypotheses; keep a registry-level FDR budget.
7. **Cluster by round/issue.** Matches within an issue share latent drivers (same matchday shocks, same weather/fixture congestion, same market regime); effective n is closer to the number of issues than the number of matches (Paleka et al.).
8. **Retrospective analyses are prescreens only.** Any signal mined from the existing sample table should be treated like the Metaculus optimised prompt: assume it will not replicate until it passes a prospective, frozen-before-kickoff test. Freeze rubric version, prompt template and tier thresholds before the evaluation window; hash the snapshot.
9. **Benchmark against closing consensus, and record the price at research time.** Structure decisions are made hours before close; record both the price at decision time and the close so that "the LLM anticipated a move" (timing value) can be separated from "the LLM beat the close" (information value) — the distinction the World Cup papers flag for opening vs closing lines.
10. **Keep the premise-correction ledger as a first-class outcome.** The literature has no data on false-premise rates in sports research; counting corrections (and how often a corrected premise would have changed a licence) is both the system's most defensible LLM contribution and a publishable-grade gap.

### Gaps
- No peer-reviewed power analysis for detecting incremental information over football closing odds was found (the Wunderlich & Memmert line of work on evaluating forecasts by betting returns was searched for but not retrieved); the sample-size statements in item 5 are inferences from effect sizes and CIs reported in the cited studies, not a sourced calculation.
- No literature was found on evaluating *set-valued* football decisions (which outcomes to cover/exclude in pool betting such as 14-match or 9-match coupons) against a market baseline; the "structure" claim has no external benchmark.
- No source gives an evidence-based rule for when an LLM-derived signal may be "promoted" in a betting context; item 5–6 are syntheses of general evaluation guidance (Paleka et al.; AIA; copier-line analysis).
