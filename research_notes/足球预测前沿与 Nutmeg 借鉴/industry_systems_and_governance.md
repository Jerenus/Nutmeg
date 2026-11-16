# Industry prediction systems, professional betting operations, data/tooling, and research governance for a small quantitative betting-research operation (as of 2026-11-16)

Scope notes for the report writer:
- All "status" statements are as of 2026-11-16 unless another date is given. Repo/package status lines were read directly from the GitHub, PyPI and CRAN APIs on 2026-11-16.
- Source quality is flagged inline: **[primary]** = operator/author's own page, paper, court-reported filing or API; **[journalism]**; **[secondary]** = aggregator, blog, vendor or search-summary-only (treat as weaker).
- Arithmetic in "Inferences" sections is my own calculation (normal approximation), not taken from a source.

---

## 1. Public prediction systems: how they are built, and what is documented about their accuracy relative to betting markets

### Takeaway
The best-known public systems either **use market odds as an input** (Opta "supercomputer", Zeileis bookmaker-consensus, Groll hybrid) or are ratings models (SPI, Elo variants) that the academic literature consistently finds **less accurate than bookmaker odds**; I found no documented case of a public ratings system beating closing odds over a large sample. Ratings/Poisson baselines are therefore useful as sanity checks and feature generators, not as a source of edge over the market.

### Cited Findings

**Opta "supercomputer" / Opta Power Rankings**
- Opta's own explainer: the model "estimates the probability of each match outcome (win, draw or loss) by using betting market odds and the Opta Power Rankings", then simulates remaining fixtures "thousands of times" and counts finishing positions. The page does **not** disclose how odds and rankings are weighted and makes **no accuracy/backtest claims**. [primary] — [The Analyst: Opta football predictions](https://theanalyst.com/articles/opta-football-predictions)
- Opta Power Rankings are described as "a hierarchical Elo-based rating system" using results and, where available, xG; each team gets a 0–100 score; coverage described as 13,000–15,000+ men's and women's domestic teams (figure varies by page version), 190 countries, 600+ leagues, updated daily. [primary] — [The Analyst: Opta Power Rankings](https://theanalyst.com/articles/opta-power-rankings/); [The Analyst: best team in the world](https://theanalyst.com/articles/who-are-the-best-football-team-in-the-world-opta-power-rankings)
- For the 2026 World Cup Opta ran 10,000 tournament simulations (Spain 16.1%). [journalism] — [SportBible, 2026-06-01](https://sportbible.com/football/football-news/fifa-world-cup/opta-supercomputer-simulates-world-cup-10-000-times-949560-20260601)

**FiveThirtyEight SPI (club soccer)**
- Design (archived methodology): each team has offensive and defensive ratings (goals vs an average team on neutral ground) giving an overall SPI; preseason ratings combine last season's rating with **Transfermarkt squad market value**; after each match ratings update on a composite of three metrics — adjusted goals, shot-based xG, non-shot xG; match probabilities come from **two independent Poisson distributions with diagonal (draw) inflation "somewhere around 9 percent"** (league-specific); seasons simulated **20,000 times**. [primary, archived] — [FiveThirtyEight methodology via Wayback Machine](https://web.archive.org/web/2023/https://fivethirtyeight.com/methodology/how-our-club-soccer-predictions-work/)
- Self-reported calibration: club soccer forecasts "line up really well along the calibration line", slightly underconfident on heavy underdogs and slightly overconfident on massive favourites. This is calibration, not a comparison against market odds. [primary] — [FiveThirtyEight: how well did our sports predictions hold up](https://fivethirtyeight.com/features/how-well-did-our-sports-predictions-hold-up-during-a-year-of-chaos/)
- An independent slide deck reports an RPS of 0.1957 for SPI club forecasts (no market benchmark in the excerpt). [secondary] — [C. Lee slides, 2023-04-28](https://clement-lee.github.io/slides/sports_20230428.pdf)
- A 2022 Erasmus MSc thesis (14,062 matches, eight European leagues, July 2016–March 2022; features = FIFA player attributes + FiveThirtyEight ratings + Bet365 odds): simply picking the Bet365 favourite scored 52.95% accuracy vs 53.67% for the best ML model using all features; the best model's flat-stake ROI was +1.49% with a bootstrap **95% CI of [−4.17%, +7.13%]**, i.e. not distinguishable from zero. [primary, student thesis] — [van der Leije 2022](https://thesis.eur.nl/pub/62828/Master_Thesis_20220623_PepijnvanderLeije.pdf)
- Timeline: soccer models launched January 2017; on 2023-06-22 a staff member posted that the team would "no longer [be] maintaining or supporting our sports forecasts" after Disney/ABC layoffs; the whole site was closed in March 2025. As observed on 2026-11-16 the original fivethirtyeight.com methodology URL redirects to abcnews.com. [journalism] — [Awful Announcing](https://awfulannouncing.com/disney/fivethirtyeight-no-more-sports-forecasts.html); [From the Byline](https://fromthebyline.substack.com/p/fivethirtyeight-is-dead-long-live); [Front Office Sports](https://frontofficesports.com/article/abc-disney-layoffs-538-shuttered/)

**Elo family (ClubElo, World Football Elo) vs bookmaker odds**
- Hvattum & Arntzen (International Journal of Forecasting, 2010): Elo-based predictions for English football beat other rating/econometric benchmarks but were **less accurate than bookmaker odds**. [primary abstract / secondary summaries] — [IDEAS record](https://ideas.repec.org/a/eee/intfor/v26yi3p460-470.html)
- Leitner, Zeileis & Hornik (IJF 2010, EURO 2008): Elo and FIFA ratings were inferior to bookmaker-odds-based abilities. [primary record] — [IDEAS record](https://ideas.repec.org/a/eee/intfor/v26yi3p471-481.html)
- Wunderlich & Memmert (PLOS ONE 2018), "The betting odds rating system": an Elo variant updated from **bookmaker-implied probabilities instead of match results** outperforms classic Elo — pre-match odds carry more information about team strength than the result itself. [primary record] — [IDEAS record](https://ideas.repec.org/a/plo/pone00/0198668.html)
- ClubElo is a modified Elo that accounts for home advantage and goal difference (secondary descriptions; clubelo.com/System returned HTTP 403 to automated fetch on 2026-11-16). World Football Elo (national teams) uses a 100-point home bonus and match-importance/goal-difference weights. [secondary] — [Csató, arXiv 1912.02076](https://arxiv.org/pdf/1912.02076); [Wikipedia: World Football Elo Ratings](https://en.wikipedia.org/wiki/World_Football_Elo_Ratings)

**Bookmaker-consensus and hybrid tournament models**
- Zeileis/Leitner/Hornik bookmaker consensus model: remove bookmaker margins, average the adjusted odds into a consensus, back out team abilities via a Bradley-Terry-type model, then simulate the tournament; the 2018 edition used odds from 26 bookmakers/exchanges. [primary] — [Innsbruck WP 2018-09](https://econpapers.repec.org/RePEc:inn:wpaper:2018-09); [R-bloggers Euro 2016](https://www.r-bloggers.com/predictive-bookmaker-consensus-model-for-the-uefa-euro-2016/)
- Groll, Ley, Schauberger & Van Eetvelde (JQAS 2019) introduced the hybrid random forest that combines Poisson ranking methods with random forests. [primary record] — [EconPapers](https://econpapers.repec.org/RePEc:bpj:jqsprt:v:15:y:2019:i:4:p:271-287:n:1)
- The 2026 World Cup edition blends historic-match ability estimates, **odds-based ability estimates from 24 bookmakers**, player ratings and squad market value, trained on major tournaments 2006–2024; headline: Spain 14.5%, England 12.4%, France 12.4%, Germany 11.2% ("more than 85 percent chance that Spain will not win"). [primary/press release] — [R-bloggers, June 2026](https://www.r-bloggers.com/2026/06/football-meets-machine-learning-forecasting-the-2026-fifa-world-cup/); [EurekAlert](https://www.eurekalert.org/news-releases/1130700)

**Club-side analytics (not match-outcome forecasting)**
- TacticAI (Google DeepMind + Liverpool FC, Nature Communications, March 2024): geometric deep learning on 7,176 Premier League corner kicks (2020–21); its suggested setups were preferred by Liverpool expert raters 90% of the time. It is a tactical-assistant tool, not a betting or outcome model. [primary] — [DeepMind blog](https://deepmind.google/discover/blog/tacticai-ai-assistant-for-football-tactics/); [arXiv 2310.10553](https://arxiv.org/pdf/2310.10553)

**Market efficiency evidence relevant to "can a public model beat odds"**
- Angelini & De Angelis (IJF 2019): forecast-based efficiency test on 41 bookmakers, 11 European leagues, 11 years — most markets efficient; with best-odds selection eight markets are efficient and three show exploitable inefficiency. [primary record] — [EconPapers](https://econpapers.repec.org/RePEc:eee:intfor:v:35:y:2019:i:2:p:712-721)
- Kaunitz, Zhong & Kreiner (arXiv 2017): a strategy using only the **bookmakers' own average odds** to find mispriced outliers was profitable in paper trading and with real money, until "some bookmakers began to severely limit" the accounts a few weeks in. [primary] — [arXiv 1710.02824](https://arxiv.org/pdf/1710.02824)

### Inferences
- The design pattern of serious public systems is "market prior + ratings + simulation", not "pure model". Opta, Zeileis and Groll all take odds as an input; the literature (Hvattum–Arntzen, Leitner et al., Wunderlich–Memmert) says results-based Elo is strictly less informative than odds. Adding a Poisson/Elo baseline to a system that already ingests de-vigged market odds would add a *weaker* estimator of the same quantity; its defensible uses are (a) fallback where no sharp odds exist, (b) a sanity/monitoring comparator, (c) converting 1X2 probabilities into score matrices.
- The SPI design (two Poisson + ~9% diagonal inflation, 20,000 sims) is a transparent, replicable baseline if a score-matrix generator is ever needed; nothing in the record suggests it beat the market.
- None of the public systems publishes a head-to-head log-loss/RPS comparison against closing odds; absence of such claims from Opta's own page is itself informative.

### Gaps
- No rigorous published head-to-head of FiveThirtyEight SPI vs closing (e.g. Pinnacle) odds by log loss/RPS was found; the thesis above is the closest and is only indirect.
- Opta does not publish the odds/rankings blending weights or any validation; could not be determined.
- Gracenote (Nielsen) football ranking / Euro Club Index methodology: no reliable source retrieved in this pass.
- clubelo.com's own system page could not be fetched (403); ClubElo specifics (k-factor, home-advantage estimation, "tilt") are from secondary descriptions only.

---

## 2. Professional betting operations: what is publicly known, where the edge comes from, and why it does not transfer to retail/high-margin products

### Takeaway
Documented professional operations (Starlizard, Smartodds, the Hong Kong horse-racing syndicates) are **100–200-person firms** combining proprietary data collection, models layered **on top of market prices**, and a separate bet-placement function with access to low-margin, high-limit Asian-handicap markets through brokers/third-party accounts; much of what circulates about their size and profits is allegation or anonymous-source reporting. Their edge depends on margins of ~2–3% and on market access that a retail customer of a ~12%+-margin product does not have.

### Cited Findings

**Starlizard / Tony Bloom — reported description (not court-established)**
- Racing Post (2025-12-04): Starlizard was founded in 2006 as a data-collection company that builds statistical models used to find an edge in football betting, "primarily Asian handicaps"; it sells information to a select group with Bloom its main client; employees were invited into syndicates. Head of football named as Ian McAleavy. [journalism] — [Racing Post](https://www.racingpost.com/news/britain/high-court-case-alleges-tony-blooms-betting-empire-makes-600m-a-year-so-what-do-we-know-about-his-starlizard-syndicate-aNlkE7t8daxQ/)
- A New York Times piece (as republished) describes the firm as operating "like a quantitative hedge fund" with "about 200 employees — traders, software engineers and analysts". [journalism, republished copy] — [republished NYT text](https://seanpatrickgriffin.net/?p=7054)
- Business Insider's 2016 "Inside Starlizard" (anonymous former employees) is the origin of most structural claims (strict NDAs, no press engagement, Bloom as largest client); the article could not be retrieved directly in this pass. [journalism, not directly verified] — [Business Insider India copy](https://www.businessinsider.in/Inside-Starlizard-The-story-of-Britains-most-successful-gambler-and-the-secretive-company-that-helps-him-win/articleshow/50930973.cms)

**Starlizard / Bloom — High Court claim (allegation vs admission)**
- ALLEGED (claimant Ryan Dudfield, claim filed November 2025, London High Court): he is owed about $17.5m as a profit share; the "Starlizard Betting Syndicate"/"Tony Bloom Betting Syndicate" makes around **£600m a year in winnings**; bets were placed through third parties' accounts (footballers, sportsmen, businessmen) who keep a share; Dudfield's role was "placer", deciding when and where to place bets, and introducing a "whale" whose account was used. [journalism reporting court documents] — [Racing Post](https://www.racingpost.com/news/britain/high-court-case-alleges-tony-blooms-betting-empire-makes-600m-a-year-so-what-do-we-know-about-his-starlizard-syndicate-aNlkE7t8daxQ/); [Brighton and Hove News](https://www.brightonandhovenews.org/2025/12/04/premier-league-team-chairman-sued-over-600m-gambling-syndicate/)
- ADMITTED/ASSERTED in Bloom's defence (as reported): there was an agreement under which winnings from a particular account were to be split between Bloom, George Cottrell and Dudfield; he denies owing anything; Starlizard keeps "information barriers" between departments and those who place bets; much of his betting does not "involve the use of such accounts". The £600m figure is not confirmed by Bloom. [journalism] — [Gambling Insider](https://www.gamblinginsider.com/news/105962/tony-bloom-denies-17-5m-betting-syndicate-claim); [Guardian via inkl](https://www.inkl.com/news/billionaire-gambler-tony-bloom-denies-owing-millions-to-former-colleague); [Casino.org](https://www.casino.org/news/epl-club-owner-tony-bloom-admits-using-proxy-betting-account-in-13m-lawsuit/)

**Smartodds / Matthew Benham**
- Smartodds describes itself as providing statistical research/modelling to professional gamblers; Companies-House-derived aggregator data: turnover £16.64m for year ended March 2025, average 105 employees. [secondary aggregator] — [Endole](https://open.endole.co.uk/insight/brand/136664-smartodds)
- Reported history: Benham founded Smartodds in 2004 after working with/for Bloom; models are in the Dixon–Coles tradition (expected goals from attacking/defensive strengths). [secondary blog — low confidence] — [theesk.org analysis, 2026-04-10](https://theesk.org/2026/04/10/matthew-benham-an-analysis-of-matthew-benhams-statistical-gambling-operations-and-football-governance/)
- Club-side use: Midtjylland's staff said the club "combines the data from Smartodds with the eyes of scouts" and uses a model ranking every European club as if in one league; analysts message coaches at half-time. [journalism] — [Guardian via Yahoo](https://ca.news.yahoo.com/isnt-rocket-science-fc-midtjylland-080003923.html); [Sports Illustrated 2015](https://www.si.com/soccer/2015/05/15/soccer-analytics-brentford-midtjylland-matthew-benham)

**Pinnacle and the Asian-handicap market structure**
- Academic description (Karl Whelan, UCD): the Asian handicap market "is dominated by specialist 'sharp' online bookmakers such as Pinnacle. They earn low profit margins per bet and seek to offset this by taking high betting volumes"; low margins make it "particularly attractive for well informed bettors and professional betting syndicates"; these books are generally happy to take informed bets and use them to adjust odds. [primary academic] — [Whelan lecture notes](https://www.karlwhelan.com/Teaching/BettingMarkets/13.PointSpreadsandAsianHandicap.pdf); [Emerald, Review of Behavioral Finance](https://www.emerald.com/insight/content/doi/10.1108/RBF-11-2023-0314/full/html); [CEPR VoxEU](https://cepr.org/voxeu/columns/forecasting-soccer-matches-betting-odds-tale-two-markets)
- Pinnacle's head of trading Marco Blume has discussed "laying big figures to small margins" and that coding/models predominate in trading; a widely repeated line attributed to him is that sharp bettors are "a source of information", not a threat (the latter appears on a low-quality SEO page; treat as unverified wording). [journalism / secondary] — [SBC News 2021](https://sbcnews.co.uk/gambling-tv/2021/11/08/marco-blume-punters-play-a-role-in-high-level-markets-but-coding-predominates/); [CompleteSports](https://www.completesports.com/how-pinnacle-sets-the-sharpest-lines/)
- Joseph Buchdahl (author of *Squares & Sharps*, *Monte Carlo or Bust*; operator of football-data.co.uk) treats Pinnacle's closing price as the best available estimate of true probability; he reports that over nearly 20,000 bets of his "Wisdom of the Crowd" method (betting soft-book prices that exceed Pinnacle's de-margined price) realised yield was 3.4% vs 4.0% expected, and says a better name would be "Wisdom of the *Pinnacle* Crowd". Self-reported, not independently audited. [secondary interviews] — [interview/summary](https://pod-mu.vercel.app/blog/joseph-buchdahl's-betting-strategy); [A view from the Pinnacle](https://networked.substack.com/p/a-view-from-the-pinnacle)
- Account restriction is the documented counter-measure of soft books: Kaunitz et al. had accounts "severely limit[ed]" within weeks of profitable real-money betting. [primary] — [arXiv 1710.02824](https://arxiv.org/pdf/1710.02824)
- Access to Asian books for restricted bettors is commonly via brokers (e.g. AsianConnect, BetInAsia) — source is affiliate-style marketing. [secondary, commercial interest] — [search-surfaced guide](https://pod-d614f9k2t-pod-team.vercel.app/blog/pinnacle-sportsbook-live-odds-access-complete-guide-2025)

**Closest fully documented analogue: Hong Kong horse-racing syndicates (Benter/Woods)**
- Bloomberg Businessweek (Chellel, 2018): HKJC pari-mutuel commission "about 17 percent"; Benter's early model had ~20 inputs, later 120+ factors per horse; first season (1986) the team lost $120,000 of $150,000; the "most important innovation" was **using the public odds as a starting point and refining them with the model** ("dramatically more profitable"); bets were eventually fed by cable into a Jockey Club terminal; accounts were suspended in 1997; career winnings "close to a billion dollars". [journalism, on-record] — [Bloomberg](https://www.bloomberg.com/news/features/2018-05-03/the-gambler-who-cracked-the-horse-racing-code)
- Benter's own 1994 paper describes the logit technique for combining a fundamental model with the public's implied probabilities. [primary] — [Benter 1994](https://gwern.net/doc/statistics/decision/1994-benter.pdf)

### Inferences
- Sources of professional edge, ranked by how well documented they are: (1) **market access and price** — low-margin AH books, brokers, third-party accounts, a dedicated "placer" function (court filings; Whelan); (2) **model-on-top-of-market** — combining a fundamental model with public prices (Benter primary; Opta/Zeileis do the same publicly); (3) **proprietary information collection** at scale (100–200 staff); (4) pure modelling skill is the *least* separable component. A one-person operation can copy (2) conceptually but not (1) or (3).
- Why it does not transfer to a ~12%+-margin fixed-odds parlay or a 64%-payout pool: a professional edge of a few percent over a 2–3% margin is wiped out several times over. Own arithmetic: break-even requires beating the fair price by ×1.136 on a single leg at 12% margin, ×1.29 on a two-leg parlay and ×1.47 on a three-leg parlay if the margin compounds per leg; a 64%-payout pool requires the ticket's true win probability to exceed its pool-implied share by ×1.56.
- "More agents/more tables" is not what distinguishes professionals in the record; **information barriers between analysis and placement**, explicit profit-share contracts, and price/market selection are.

### Gaps
- No verified, on-record description of Starlizard's or Smartodds' model internals, staffing split, bet sizes or true profitability exists publicly; the £600m/yr figure is a claimant's allegation. No 2026 update on the Dudfield v Bloom case (trial/settlement) was found.
- Book-length sources (*The Expected Goals Philosophy*, *Football Hackers*, *Squares & Sharps*, *Monte Carlo or Bust*) were not directly consulted; only marketing summaries surfaced, which say professional gamblers used xG to out-forecast bookmakers without giving verifiable detail.
- No primary Pinnacle document on how its lines are built was found.
- Nothing reliable on specific Asian operators (SBOBET, IBC/Maxbet), exchange-trader operations or their limits.

---

## 3. Data sources as of 2025–2026: terms, status and quality pitfalls

### Takeaway
The free-data landscape degraded in 2025–26: football-data.co.uk flags its **Pinnacle columns as systematically stale since 2025-07-23**, **FBref lost all Opta advanced data on 2026-01-20**, and the main R scraper (worldfootballR) is archived. Timestamp semantics ("pre-closing" snapshots taken Friday/Tuesday afternoons vs true closing) remain the main backtest trap.

### Cited Findings

**football-data.co.uk**
- Verbatim from the data page (retrieved 2026-11-16): "** Since 23/07/2025 Pinnacle's public API for odds delivery has become unreliable meaning their odds are systematically out of date relative to odds for other bookmakers, including both the pre-closing and closing odds. Consequently they should be used with caution when undertaking any betting analyses, and are no longer being included for the calculation of market average and maximum odds." [primary] — [football-data.co.uk/data.php](https://www.football-data.co.uk/data.php)
- Same page: "Since 2019/20 I have collected two sets of odds. The first set is collected after market opening at times specified on my fixtures page. The second set are the closing odds ('C' included the data column headings). Closing home-draw-away odds are also available for Pinnacle bookmaker only back to 2012/13. In earlier seasons, there are only the pre-closing odds." Average/maximum prices come "from Betbrain (from Oddsportal since 2019/20)". 16 extra worldwide divisions have results and closing odds back to 2012/13. [primary] — [football-data.co.uk/data.php](https://www.football-data.co.uk/data.php)
- Notes file: "Betting odds for weekend games are collected Friday afternoons, and on Tuesday afternoons for midweek games"; closing-odds columns carry a "C" suffix (e.g. B365CH); Betfair Exchange columns BFEH/BFED/BFEA; Pinnacle AH columns PAHH/PAHA. [primary] — [football-data.co.uk/notes.txt](https://www.football-data.co.uk/notes.txt)

**FBref / Sports Reference**
- On 2026-01-20 Sports Reference announced its advanced soccer data provider (Opta/Stats Perform) had terminated the feed and required immediate deletion; the termination letter alleged breach of agreement, which Sports Reference denies; it did not contest because "any effort to retain access to this advanced data would have been costly and uncertain". xG, progressive passes, shot-creating actions etc. are gone; basic stats remain. Context: earlier in January 2026 Stats Perform was named FIFA's exclusive worldwide betting-data distributor. No replacement provider announced in sources found. [journalism] — [Awful Announcing, 2026-01-23](https://awfulannouncing.com/soccer/sports-reference-pulls-advanced-data-agreement-violation-dispute.html); [The IX](https://www.theixsports.com/the-ix-soccer/fbrefs-loss-advanced-stats-womens-soccer-data-accessibility/)

**StatsBomb (Hudl) open data**
- Repo README terms: data is "freely available for public use for research projects and genuine interest in football analytics"; anyone who publishes work based on it must "state the data source as StatsBomb and use our logo". Covers selected competitions (events, lineups, some 360 data), not a live feed. A LICENSE.pdf is in the repo. The GitHub API returns "Moved Permanently" for statsbomb/open-data and statsbomb/statsbombpy (repos relocated/renamed; old raw paths still resolve). [primary] — [statsbomb/open-data](https://github.com/statsbomb/open-data)

**Odds history vendors**
- The Odds API: historical odds only on paid plans; featured-market snapshots from 2020-06-06 at 10-minute intervals, 5-minute from September 2022; a query returns the closest snapshot at or before the requested time. [primary] — [The Odds API historical data](https://the-odds-api.com/historical-odds-data/)
- Betfair Exchange historical data: three tiers — Basic (free; last traded price at 1-minute intervals, no volume), Advanced (1-second, prices and volume), Pro (50 ms, volume included; "required for any robust simulations or backtesting"); stream data back to 2016. [primary/community docs] — [Betfair Data Scientists: data sources](https://betfair-datascientists.github.io/modelling/dataSources); [betcode FAQ](https://betcode-org.github.io/faq/using-data)
- Sportmonks premium pre-match odds history is retained only until seven days after kickoff — an example of vendors that do not keep long odds history. [primary] — [Sportmonks docs](https://docs.sportmonks.com/football/endpoints-and-entities/endpoints/premium-odds-feed/premium-pre-match-odds/get-all-historical-odds)

**Scraping fragility**
- worldfootballR users report HTTP 403 from target sites and that the maintainers archived the repo; GitHub API confirms `archived: true`, last push 2025-09-18. [primary API + forum] — [Posit forum](https://forum.posit.co/t/http-403-error-worldfootballr-scraping/209090); [JaseZiv/worldfootballR](https://github.com/JaseZiv/worldfootballR)
- Understat is accessed only through unofficial scraping of JSON embedded in its pages (six leagues, 2014/15 onward per third-party scraper listings); no official API or published terms were found. [secondary] — [Apify scraper listing](https://apify.com/crawlergang/understat-scraper)

### Inferences
- Any backtest that uses football-data.co.uk Pinnacle columns (PSH/PSD/PSA, PSC*, PAH*) for matches after 2025-07-23 as the "sharp fair price" is contaminated; the site itself dropped them from Avg/Max. Use Bet365 closing, market average closing, or Betfair Exchange columns for that period, and treat cross-period comparisons (before/after the cutoff) with care.
- "Pre-closing" odds in that dataset are a Friday/Tuesday-afternoon snapshot, i.e. 1–3 days before kickoff — not comparable with a lottery product's sale-time price unless timestamps are aligned; mixing them silently creates look-ahead or stale-price artefacts.
- For a system whose belief layer is "market", the scarce asset is a **timestamped odds archive it collects itself**; vendors either charge (Odds API, Betfair Pro) or purge quickly (Sportmonks 7 days).
- xG-dependent features built on FBref now have no free successor at the same depth; Understat covers only six leagues and is scrape-only.

### Gaps
- No explicit licence/usage-terms text was found on the football-data.co.uk data or notes pages in this pass (the site states the data is provided for download; redistribution/commercial terms not located).
- API-Football: official statements on odds-history retention and update cadence were not retrieved.
- OddsPortal terms of use and the reliability of its "closing" odds, and Kaggle football datasets (licences, staleness), were not verified.
- Whether FBref has signed a replacement advanced-data provider since January 2026: none found, but absence of evidence only.
- Team-name mapping and survivorship pitfalls: no dedicated source consulted; left to the writer as practitioner knowledge rather than a cited finding.

---

## 4. Open-source tooling: capabilities and maintenance status (as of 2026-11-16)

### Takeaway
The Python stack is actively maintained (penaltyblog, soccerdata, kloppy, mplsoccer all released within the last ~2 months); socceraction is in slow maintenance; in R, footBayes is current, `implied` is stable but old on CRAN, `goalmodel` is GitHub-only and dormant since March 2024, and worldfootballR is archived. Everything a Poisson/Dixon–Coles/Elo baseline needs already exists in one package (penaltyblog), so building new infrastructure for it is unnecessary.

### Cited Findings
- **penaltyblog** (Python, MIT): v1.13.1 released 2026-10-05; last push 2026-10-19; 250 stars; 1 open issue. Capabilities per docs: Poisson, bivariate Poisson, Dixon–Coles and other goal models; Elo, Massey, Colley and Pi ratings; overround removal to implied probabilities; probabilities for Asian handicaps/totals; scrapers for FBref, Understat, Club Elo, FPL; StatsBomb connection; "optimized with Cython"; backtesting and metrics sections exist in the docs TOC. [primary] — [GitHub](https://github.com/martineastwood/penaltyblog); [PyPI](https://pypi.org/project/penaltyblog); [docs](https://penaltyblog.readthedocs.io/en/master/)
- **soccerdata** (Python scrapers for FBref, Understat, ClubElo, football-data.co.uk etc.): v2026.43.0 released 2026-10-19; last push 2026-11-04; 2,140 stars; 38 open issues. [primary] — [GitHub](https://github.com/probberechts/soccerdata); [PyPI](https://pypi.org/project/soccerdata)
- **kloppy** (event/tracking data standardisation, BSD-3): v3.19.1 released 2026-10-03; last push 2026-11-06; 571 stars. [primary] — [GitHub](https://github.com/PySport/kloppy)
- **mplsoccer** (pitch plotting, MIT): v1.8.1 on PyPI 2026-09-14; last push 2026-10-27; 555 stars. [primary] — [GitHub](https://github.com/andrewRowlinson/mplsoccer); [PyPI](https://pypi.org/project/mplsoccer)
- **socceraction** (SPADL/VAEP/xT, MIT): latest release v1.5.3 dated 2024-08-15 although the repo saw a push on 2026-10-18; 830 stars; 40 open issues. [primary] — [GitHub](https://github.com/ML-KULeuven/socceraction)
- **statsbombpy**: v1.22.0 on PyPI 2026-07-30. [primary] — [PyPI](https://pypi.org/project/statsbombpy)
- **footBayes** (R, Bayesian/MLE football models via Stan): CRAN v2.1.0 published 2026-10-07; repo push 2026-10-14. [primary] — [CRAN](https://cran.r-project.org/package=footBayes); [GitHub](https://github.com/LeoEgidi/footBayes)
- **implied** (R, odds → probabilities, multiple methods): CRAN v0.5 published 2023-06-11; repo push 2026-05-23. [primary] — [CRAN](https://cran.r-project.org/package=implied); [GitHub](https://github.com/opisthokonta/implied)
- **goalmodel** (R, Poisson/Dixon–Coles family): not on CRAN; last repo push 2024-03-30; not archived. [primary] — [GitHub](https://github.com/opisthokonta/goalmodel)
- **worldfootballR** (R scrapers): GitHub repo archived, last push 2025-09-18; CRAN version 0.6.2 dates from 2022-11-26. [primary] — [GitHub](https://github.com/JaseZiv/worldfootballR); [CRAN](https://cran.r-project.org/package=worldfootballR)

### Inferences
- If a Poisson/Dixon–Coles/Elo comparator is wanted, it is a dependency import (penaltyblog) and a few dozen lines, not new tables or new agents. The reason to add it would be diagnostic (how far a results-only model sits from the market), not predictive.
- Scraper-type packages (soccerdata, penaltyblog scrapers) inherit the upstream breakage in section 3: FBref's advanced tables are gone regardless of scraper health.
- socceraction/kloppy/mplsoccer/TacticAI-type tooling serves event/tracking analysis for clubs; none of it addresses pricing 1X2/handicap outcomes against a market.

### Gaps
- I did not test-install or run any package; capability lists come from docs/README only.
- Exact behaviour of soccerdata/penaltyblog FBref scrapers after the January 2026 data removal was not checked.

---

## 5. Research governance with many trials: which methods are practical at n ≈ 100–500 prospective samples and effects of a few percentage points

### Takeaway
The finance literature's core message — **count every trial, raise the hurdle (t ≈ 3+), and expect discovered effects to shrink** — applies directly; but the heavy machinery (PBO/CSCV, deflated Sharpe, CPCV, Reality Check/SPA, Thresholdout) was built for long return series and thousands of strategies and has little bite at n = 100–500 binary outcomes. At that scale the binding constraint is statistical power: a single experiment can only detect effects of roughly **6–14 percentage points**, so pre-registration with frozen samples and single-shot verdicts (already in place) plus an honest trial ledger and a higher evidence bar are the practical tools; sequential/e-value methods are only worth adding if interim looks are actually wanted.

### Cited Findings

**Backtest-overfitting control (López de Prado school)**
- Bailey, Borwein, López de Prado & Zhu, "The Probability of Backtest Overfitting" (J. Computational Finance): standard hold-out is "unreliable and inaccurate in the context of investment backtests"; proposes estimating PBO via combinatorially symmetric cross-validation (CSCV) across the full set of tried configurations. [primary] — [SSRN 2326253](https://papers.ssrn.com/abstract=2326253); [Risk.net](https://www.risk.net/journal-of-computational-finance/2471206/the-probability-of-backtest-overfitting)
- Bailey & López de Prado, "The Deflated Sharpe Ratio" (J. Portfolio Management 2014): corrects a Sharpe ratio for selection under multiple testing and non-normal returns; inputs are sample length, number of trials and the variance of trial Sharpe ratios; "not controlling for the number of trials involved in a particular discovery leads to over-optimistic performance expectations". Practical critique: the effective number of independent trials is rarely known and correlated trials reduce it. [primary + secondary] — [SSRN 2460551](https://papers.ssrn.com/abstract=2460551); [CXO Advisory summary](https://www.cxoadvisory.com/big-ideas/sharper-sharpe-ratio)
- Combinatorial purged cross-validation (López de Prado, *Advances in Financial Machine Learning*, 2018): split into N groups, test on every K-subset (C(N,K) splits), purge training observations whose label window overlaps the test set and embargo observations just after it; yields a distribution of out-of-sample paths rather than one backtest. [secondary] — [Wikipedia: Purged cross-validation](https://en.wikipedia.org/wiki/Purged_cross-validation)

**Data-snooping tests**
- White's Reality Check (Econometrica 2000) bootstraps whether the *best* of a universe of rules beats a benchmark given the search; Sullivan, Timmermann & White (1999) found technical trading rules lost predictive power on US indices after the mid-1980s once snooping was accounted for; Hansen's SPA test (2005) is more powerful and less sensitive to padding the universe with poor rules; stepwise SPA variants identify individual rules (a 2023 study applied one to 6,406 rules). [secondary summaries of the originals] — [AgEcon survey paper](https://ageconsearch.umn.edu/record/19039/files/cp05pa01.pdf); [Financial Markets and Portfolio Management 2023](https://link.springer.com/content/pdf/10.1007/s11408-023-00433-2.pdf)

**Multiple-testing hurdles and FDR**
- Harvey, Liu & Zhu, "…and the Cross-Section of Expected Returns" (RFS 2016): given hundreds of tried factors, "a newly discovered factor needs to clear a much higher hurdle, with a t-statistic greater than 3.0"; they argue most claimed findings in financial economics are likely false. [primary] — [NBER w20592](https://www.nber.org/papers/w20592)
- Chordia, Goyal & Saretto (RFS 2020): generating ~2.1 million strategies, multiple-testing-adjusted thresholds are t ≈ 3.8 (time-series) and 3.4 (cross-sectional); very few strategies survive. [primary record + secondary] — [EconPapers](https://econpapers.repec.org/RePEc:oup:rfinst:v:33:y:2020:i:5:p:2134-2179.); [CXO Advisory](https://www.cxoadvisory.com/big-ideas/brute-force-stock-trading-signal-discovery/)
- Benjamini–Hochberg controls FDR for independent (and positively dependent) p-values; Benjamini–Yekutieli adds a harmonic-number penalty and is valid under arbitrary dependence. [primary/secondary] — [Blanchard & Roquain, JMLR](https://jmlr2020.csail.mit.edu/papers/volume10/blanchard09a/blanchard09a.pdf); [Wikipedia: False discovery rate](https://en.wikipedia.org/wiki/False_discovery_rate)

**How much do discovered effects shrink?**
- McLean & Pontiff (J. Finance 2016), 97 published predictors: returns decay out of sample and further after publication (working-paper headline ≈ 35% post-publication decay; see Gaps for the published split). [primary] — [paper copy](https://www.gwern.net/doc/economics/2016-mclean.pdf)
- Chen & Zimmermann (Fed working paper 2018; RAPS 2020), 156 published long-short portfolios: publication-bias-adjusted returns are only ≈ 12% smaller than in-sample (bootstrap s.e. 1.8 pp) — i.e. for *published, high-t* effects shrinkage is modest; the correction depends on the dispersion of true effects relative to noise. [primary] — [Federal Reserve FEDS](https://www.federalreserve.gov/econres/feds/publication-bias-and-the-cross-section-of-stock-returns.htm)
- Winner's-curse corrections in online experimentation: selecting "winners" at a significance threshold inflates estimated effects; empirical-Bayes shrinkage (Microsoft KDD 2021; Meta 2026 "Bayesian Hybrid Shrinkage") is the standard remedy; bias grows with sampling noise and the selection threshold and falls as the true effect grows. [primary] — [Deng et al., KDD 2021](https://microsoft.com/en-us/research/uploads/prod/2021/06/PostSelectionKDD2021.pdf); [arXiv 2603.12867](https://arxiv.org/abs/2603.12867)

**Pre-registration / registered reports**
- Scheel, Schijen & Lakens (AMPPS 2021): first-hypothesis positive-result rate was **96% in standard psychology reports (n = 152) vs 44% in Registered Reports (n = 71)**; the authors note this does not by itself prove RRs reduce bias. [primary] — [TU/e record](https://research.tue.nl/en/publications/an-excess-of-positive-results-comparing-the-standard-psychology-l/)

**Holdout reuse**
- Dwork, Feldman, Hardt, Pitassi, Reingold & Roth, "The reusable holdout" (Science 2015): Thresholdout answers adaptive queries against a holdout by releasing only noisy, thresholded comparisons with the training estimate (differential-privacy argument); the number of valid queries can be exponential in holdout size provided overfitting is limited. In the illustrative experiment, naive holdout reuse produced inflated accuracy on pure-noise data while Thresholdout stayed near 50%. [primary + explainer] — [arXiv 1506.02629](https://arxiv.org/pdf/1506.02629); [A. Roth summary](https://cis.upenn.edu/~aaroth/reusable.html); [KDnuggets](https://www.kdnuggets.com/2015/08/feldman-avoid-overfitting-holdout-adaptive-data-analysis.html)

**Sequential / anytime-valid inference**
- Ramdas, Grünwald, Vovk & Shafer, "Game-theoretic statistics and safe anytime-valid inference" (Statistical Science 2023): e-processes/test supermartingales and confidence sequences remain valid under optional stopping and continuation, defined through a betting framework (Ville's inequality). Book-length treatment: Ramdas & Wang, *Hypothesis Testing with E-values* (2024–25). [primary] — [Project Euclid](https://projecteuclid.org/journals/statistical-science/volume-38/issue-4/Game-Theoretic-Statistics-and-Safe-Anytime-Valid-Inference/10.1214/23-STS894.full); [arXiv 2210.01948](https://arxiv.org/abs/2210.01948); [arXiv 2410.23614](https://alphaxiv.org/abs/2410.23614)
- Johari, Pekelis & Walsh, "Always valid inference: continuous monitoring of A/B tests": always-valid p-values via mixture SPRT control type-I error at any stopping time, at a cost in power per sample relative to a fixed-horizon test. [primary] — [arXiv 1512.04922](https://arxiv.org/pdf/1512.04922v2)
- Cost caveat (lecture slides, secondary): conservative e-value tests can need roughly double the sample of a classical fixed-n test, and may compare unfavourably with classical group-sequential designs. [secondary, check before relying] — [slides, 2024](https://marcoegv.github.io/publications/slides-ctu-240305.html)

### Inferences

**Minimum-detectable-effect arithmetic (own calculation; one-sample test of a hit rate against a fixed benchmark p0, normal approximation, power 0.80):**

| n | MDE two-sided α=0.05 (p0=0.33 / 0.50 / 0.65) | MDE one-sided α=0.05 | 95% CI half-width at p=0.50 |
|---|---|---|---|
| 100 | 13.4 / 13.8 / 12.8 pp | 11.9 / 12.3 / 11.4 pp | ±9.8 pp |
| 200 | 9.5 / 9.8 / 9.2 pp | 8.4 / 8.7 / 8.2 pp | ±6.9 pp |
| 300 | 7.7 / 8.1 / 7.6 pp | 6.8 / 7.2 / 6.7 pp | ±5.7 pp |
| 500 | 6.0 / 6.2 / 5.9 pp | 5.3 / 5.5 / 5.2 pp | ±4.4 pp |
| 1,000 | 4.2 / 4.4 / 4.2 pp | 3.7 / 3.9 / 3.7 pp | ±3.1 pp |
| 2,000 | 3.0 / 3.1 / 3.0 pp | 2.6 / 2.8 / 2.6 pp | — |
| 5,000 | 1.9 / 2.0 / 1.9 pp | 1.7 / 1.8 / 1.7 pp | — |

- Sample needed (two-sided α=0.05, power 0.80, p0=0.50): 2 pp → ~4,900; 3 pp → ~2,200; 5 pp → ~780; 8 pp → ~300; 10 pp → ~190. Comparing two arms (e.g. rule vs market on different matches) is worse: per-arm MDE ≈ 11 pp at n=300, 8.8 pp at n=500, 6.2 pp at n=1,000.
- ROI rather than hit rate (per-bet return SD ≈ 1 for even-money singles; ≈ 2–5 for parlays): detecting a true +5% ROI needs ~3,100 bets at SD 1, ~12,600 at SD 2, ~78,000 at SD 5; +10% ROI needs ~785 / 3,100 / 19,600.
- Family-wise picture for the reader's ~27 experiments: if all nulls were true and tests independent at α=0.05, P(at least one false "win") ≈ 75% and the expected number of false positives ≈ 1.35. Bonferroni for 27 tests means α ≈ 0.0019, z ≈ 3.11 — numerically the same neighbourhood as the Harvey–Liu–Zhu "t > 3" hurdle; at that bar the MDE at n=300 rises from 8.1 to ~11.4 pp and at n=500 from 6.2 to ~8.8 pp. Exploratory factor-mining rounds on overlapping samples add an unknown number of further implicit trials on top of the 27.

**Practicality ranking for n ≈ 100–500 binary outcomes, effects of a few pp:**
- *High value, low cost (largely already practised):* (1) pre-registration with a frozen prospective sample, a registered bound and a single-shot verdict; (2) a complete **trial ledger** — every experiment and every exploratory mining pass counted, including dropped ones (the DSR paper's "number of trials" point); (3) a raised bar for anything that gates money (t ≈ 3 / α ≈ 0.002–0.005, or equivalently require replication on a fresh prospective sample); (4) reporting effects with CIs and a shrunken estimate rather than point estimates; (5) explicit MDE stated at registration so "not rejected" is not read as "no effect" and so under-powered experiments (true effect of 2–3 pp at n = 300) are not run at all.
- *Useful if the family is treated as a family:* Benjamini–Hochberg/BY across the 27 verdicts as a one-off audit (cheap; BY if samples overlap heavily). Empirical-Bayes shrinkage across the 27 effect estimates gives a principled "how much of the best result is selection" number; with 27 noisy estimates most will shrink close to the grand mean.
- *Conditional:* e-values/mSPRT or an alpha-spending group-sequential design are only worth it if the operator wants to stop experiments early for harm/futility; with single-shot verdicts at a fixed n they add nothing and cost power. For a binary outcome against a fixed null they are simple to implement (a running likelihood-ratio "wealth" process), so the cost is statistical, not engineering.
- *Low practical value at this scale:* PBO/CSCV, deflated Sharpe, CPCV and Reality Check/SPA need a matrix of per-period returns for *all* tried configurations over long histories; they fit the 403-day replay "gym" (as a check on any policy family tuned there) far better than the prospective experiments. Since the gym already shows no strategy family with positive ROI, there is no selected "winner" to deflate. Thresholdout adds noise of the same order as the tolerance (≈ 1/√n ≈ ±5–6 pp at n = 300), which is as large as the effects being sought, so a reusable holdout is not a practical route to re-mining the same small sample.
- The 96%→44% registered-reports contrast is the best external evidence that the reader's already-high rate of null/negative verdicts is what honest prospective testing looks like, not a sign the process is broken.
- Factor mining on overlapping samples cannot be rescued after the fact by any correction if the number of looks was not recorded; the defensible treatment is to label those outputs "hypothesis-generating only" and require a fresh frozen prospective sample (or an external dataset) before any use — which matches the "check new indicators on external data first" practice.

### Gaps
- The originals of White (2000), Hansen (2005), Benjamini–Hochberg (1995), Lan–DeMets/O'Brien–Fleming and López de Prado's book were not opened; descriptions rely on abstracts and secondary summaries. No source was found quantifying group-sequential power loss specifically for small binary samples.
- McLean & Pontiff: the commonly quoted published-version split (≈26% lower out-of-sample, ≈58% lower post-publication) was not confirmed from the text in this pass; only the ≈35% working-paper figure surfaced.
- No published application of PBO/DSR/SPA to sports-betting strategy research was found; applicability statements above are inference.
- No source directly addresses "pre-registration for a one-person betting-research operation"; evidence is transferred from psychology and finance.

---

## 6. Risk management and behavioural discipline: Kelly under uncertainty, negative-EV loss budgeting, stop-loss and pre-commitment evidence

### Takeaway
Kelly theory says to **bet nothing without a positive edge** and to shrink stakes when the edge is uncertain; staking plans and stop-losses cannot change the expected loss rate of a negative-EV product, only the distribution and total volume — so for a ~12%+-margin product the rational frame is a fixed entertainment/loss budget, where caps that reduce turnover are what actually reduce losses. Evidence that voluntary limit tools cut losses is weak (prompted voluntary deposit limits showed no effect in an RCT); binding/global limits and feedback near the limit have better support, and account-level data show only a few percent of online bettors come out ahead.

### Cited Findings

**Kelly and parameter uncertainty**
- MacLean, Thorp & Ziemba, "Good and bad properties of the Kelly criterion": the Kelly fraction for an even-money bet is f* = p − q (positive only with an edge); full Kelly maximises long-run growth but "the E log maximizing bettor must be very careful not to over bet because of inaccurate mean estimates"; fractional Kelly trades growth for much lower drawdown risk. [primary] — [paper](https://www.stat.berkeley.edu/~aldous/157/Papers/Good_Bad_Kelly.pdf)
- Thorp, "The Kelly Criterion in Blackjack, Sports Betting, and the Stock Market". [primary] — [paper](https://gwern.net/doc/statistics/decision/2006-thorp.pdf)
- Baker & McHale, "Optimal betting under parameter uncertainty: improving the Kelly criterion" (Decision Analysis 2013): when the win probability is estimated, "the size of the bet should be shrunk"; they derive shrinkage factors (a data-driven fractional Kelly) and show improvement over raw Kelly in simulation and on tennis betting data. [primary record] — [IDEAS](https://ideas.repec.org/a/inm/ordeca/v10y2013i3p189-199.html)
- Growth turns negative beyond roughly twice the Kelly stake; a negative Kelly fraction means "don't bet". [secondary] — [Wikipedia: Kelly criterion](https://en.wikipedia.org/wiki/Kelly_criterion)

**Staking systems / stop-loss cannot repair negative EV**
- With a house edge every bet has negative expectation and so does any combination of bets; progressive staking changes the *distribution* of outcomes (many small wins, rare large losses), not the expectation; the optional stopping theorem formalises that no stopping rule based on past results yields positive expected gain in a fair or unfavourable game. [secondary reference] — [Wikipedia: Martingale (betting system)](https://en.wikipedia.org/wiki/Martingale_(betting_system)); [Wikipedia: Optional stopping theorem](https://en.wikipedia.org/wiki/Optional_stopping_theorem)

**How recreational bettors actually fare**
- UC San Diego study of 700,000+ online gamblers (2019–23): only about **4% withdrew more than they deposited** over five years (covers sportsbook, casino and DFS merchants together). [secondary report of the study] — [gamblingharm.org summary](https://gamblingharm.org/most-online-gamblers-lose-study/)
- Bank of America deposit/withdrawal analysis: online bettors took out roughly 75 cents per dollar deposited. [journalism] — [Casino.org](https://casino.org/news/bofa-bettors-taking-out-75-cents-for-each-1-they-put-in)

**Limits and pre-commitment evidence**
- RCT (online gambling operator, Finland/Nordic): prompting customers to set a voluntary deposit limit of optional size "did not affect subsequent net loss" compared with unprompted customers. [primary] — [Ivanova et al., Frontiers in Psychology 2019](https://www.frontiersin.org/article/10.3389/fpsyg.2019.00639/full)
- Australian research on regular race/sports bettors: only a minority had deposit limits (31.9–40.8% in the samples); tailored messaging in a 1,200+ person RCT raised adoption (32% set at least one limit); 93% of those with limits found them helpful (self-report; no loss outcome reported). [primary report] — [Gambling Research Australia 2022](https://www.gamblingresearch.org.au/sites/default/files/2022-01/Voluntary%20opt-out%20pre-commitment%20report%20%282022%29.pdf)
- bwin sportsbook cohort: only 0.3% of bettors ever exceeded their deposit limits; those who did bet more and larger. [primary record] — [Harm Reduction Journal 2008](https://doaj.org/article/aadf08ce01ab45258edbea87eaf3acba)
- Norsk Tipping (Norway's state operator) introduced a **mandatory global monthly loss limit (NOK 20,000)**; in a survey of 2,352 customers four-fifths viewed it positively, and follow-up work reports few customers moved to other operators after hitting the limit; separately, personalised feedback when a player passed 80% of a self-set limit was associated with significant reductions in subsequent gambling (matched-pairs design). [primary] — [Auer, Reiestad & Griffiths 2018](https://link.springer.com/article/10.1007/s11469-018-9892-x); [Auer, Hopfgartner & Griffiths 2018](https://pmc.ncbi.nlm.nih.gov/articles/PMC6376395); [loss-limit reminder study](https://irep.ntu.ac.uk/id/eprint/35133/)

**Loss chasing**
- Systematic scoping review (Banerjee, Chen, Clark & Noël, Neurosci. Biobehav. Rev. 2023): loss-chasing is operationalised inconsistently — between-session (39 studies) vs within-session (38 studies), expressed as continuing and/or intensifying play via higher risk, larger stakes or faster play. [primary] — [PubMed 37648042](https://www.pubmed.gov/37648042/)
- Account-data studies build chasing markers from bet size, odds taken and time between bets; in a study of 36,325 online sports bettors, daily-loss windows best predicted harm outcomes (loss trajectory, voluntary self-exclusion). [primary] — [Edson et al. 2025](https://www.divisiononaddiction.org/wp-content/uploads/2025/05/EdsonLouderback2025.pdf); [PMC12657544](https://pmc.ncbi.nlm.nih.gov/articles/PMC12657544)

### Inferences
- For a product with ~12%+ margin (or a 64% pool) and no demonstrated edge, Kelly-optimal stake is zero; any staking is consumption. Expected loss ≈ margin × turnover, so the levers that matter are the ones that cap **turnover**: per-issue stake caps, a monthly loss budget, a cap on number of tickets. A monthly stop-loss does not improve expectation per unit staked but mechanically bounds the month's loss and removes the highest-risk state (betting while behind).
- The behavioural literature's markers of chasing — stake escalation, moving to longer odds, shorter gaps between bets after losses — map directly onto rules already in place (fixed per-issue amount set in advance, cap on tickets, no topping-up after a win or loss, reasons written before kickoff). The evidence favours **binding, pre-set, global** limits and near-limit feedback over optional ones — i.e. machine-enforced vetoes rather than reminders.
- Because edge estimates at n = 100–500 have ±5–10 pp uncertainty (section 5), Baker–McHale-type shrinkage would push any "Kelly" stake derived from such an estimate close to zero anyway; a flat capped stake is the practical equivalent.
- If a positive-EV situation were ever identified (e.g. a pool rollover), fractional Kelly with heavy shrinkage is the documented professional practice; the reference class (section 7) suggests such situations are rare and capacity-limited.

### Gaps
- No study was found that isolates the effect of a self-imposed **stop-loss rule** on recreational sports bettors' long-run losses; the claim that it only bounds losses via reduced turnover is theoretical.
- No systematic review comparing voluntary vs mandatory limits was retrieved; evidence above is a handful of studies, several by the same author group with operator data.
- The UCSD "4%" figure was read from a secondary summary; the underlying paper was not opened and pools casino with sports.
- Risk-of-ruin formulas for negative-EV repeated betting (gambler's ruin, Dubins–Savage bold play) were not sourced in this pass.

---

## 7. Is there any documented case of sustained profit against a state-lottery sports product with ~12%+ margin or a ~64% payout pool, other than via rollovers, promotions or stale-price arbitrage?

### Takeaway
I found **no documented case** of sustained profit against a state-lottery *football* product of this kind by forecasting skill alone. Every documented case of beating high-takeout pools or lottery-style games relies on at least one of: rollovers/roll-downs (Cash WinFall, Benter's Triple Trio), a huge informational/modelling advantage over an uninformed pari-mutuel crowd plus industrial bet placement (Hong Kong racing, ~17% takeout), or soft/stale fixed prices that the operator then shuts off (account limits).

### Cited Findings
- **Hong Kong horse racing (pari-mutuel, takeout "about 17 percent")** is the clearest documented case of sustained profit against a high-takeout pool: it required a multi-year build (first season lost $120k of $150k), a model with 120+ factors combined with the public odds, direct terminal access for mass bet placement, and still ended with account suspension in 1997; one of the largest single wins was a Triple Trio jackpot that "had rolled over six times". Profit came at the expense of less-informed pool bettors. [journalism, on-record] — [Bloomberg 2018](https://www.bloomberg.com/news/features/2018-05-03/the-gambler-who-cracked-the-horse-racing-code)
- **Massachusetts Cash WinFall**: syndicates (including an MIT group that wagered $17–18m and made at least $3.5m before taxes per the Inspector General) profited only in **roll-down** draws, when the jackpot was redistributed to lower tiers; the lottery eventually ended the syndicate betting. [journalism reporting the IG report] — [The Tech, 2012-08-01](https://thetech.com/2012/08/01/cashwinfall-v132-n30); [ABC News](https://abcnews.go.com/blogs/business/2012/08/massachusetts-lottery-critics-say-game-cheated-public/)
- **Spanish La Quiniela (state football pool)**: 15-match 1X2 pool, **take-out rate 45%**, jackpot rolls over when unwon; the paper finds bookmakers ("experts") forecast better than the pool crowd and documents favourite–longshot bias in Spanish football betting — but reports no profitable strategy against the pool. [primary] — [García, Pérez & Rodríguez 2016, MPRA 69687](https://mpra.ub.uni-muenchen.de/69687/1/MPRA_paper_69687.pdf)
- **Pool-betting theory**: in sports pools participants over-bet favourites; maximising expected *return* differs from maximising expected score, and in large pools the advantage comes from differentiated (contrarian) picks — a structural, crowd-relative edge rather than a forecasting edge. [primary] — [Clair & Letscher, Operations Research](https://www.stat.berkeley.edu/~aldous/157/Papers/clair.pdf)
- **Fixed-odds soft prices**: Kaunitz et al. profited from bookmakers' mispriced outliers until accounts were limited within weeks — i.e. the "stale/soft price" route, closed by the operator. [primary] — [arXiv 1710.02824](https://arxiv.org/pdf/1710.02824)
- **China Sports Lottery football context**: trade press put the authorised football lottery's return to players at 69% in 2014 (vs 85–90% at offshore books) and an overall return-to-player of about 73% in 2026; single-match sales during the 2026 World Cup topped US$11.6bn. No academic efficiency/arbitrage study of the product was found. [trade journalism] — [Inside Asian Gaming 2014](https://www.asgam.com/mags/201408/40/); [AGBrief, 2026-07-24](https://agbrief.com/news/china/24/07/2026/chinas-single-match-football-betting-sales-top-11-6b-during-world-cup/)

### Inferences
- The reference class answers the reader's question in the negative for skill-only play: documented winners against ≥17%-takeout pools needed either a **carryover** or an **order-of-magnitude information/model advantage over the pool crowd plus bet-placement infrastructure**, and football 1X2 pools give far less room for the latter than racing exotics because sharp global odds make the "true" probabilities common knowledge to anyone who looks.
- For a 64%-payout 14-match/9-match pool the only structural routes consistent with the literature are (a) rollovers large enough to lift expected payout above 100% of stake, and (b) crowd-relative ticket construction (covering outcomes the pool under-weights relative to market probabilities). (b) improves expected return *relative to other pool players* but must still overcome a ×1.56 hurdle to be positive in absolute terms; without a rollover this is implausible on a sustained basis. This is consistent with the reader's own findings (403-day replay with no positive-ROI strategy family; pool rollover being the only thing that changes expectation).
- For the ~12%+-margin fixed-odds parlays, the only documented positive-EV mechanisms are operator-side price lags vs sharp markets and promotions; both are capacity-limited and removable by the operator.

### Gaps
- No peer-reviewed or journalistic account of a professional group profiting long-term from a state football pool (Quiniela, Totocalcio, Stryktipset, toto, China's 14-match/任九 pools) was found; a Stockholm University thesis on expected value in Stryktipset exists but was not read ([abstract link](https://www2.math.su.se/matstat/reports/seriec/2012/rep7/abstract.pdf)). Absence of evidence in an English-language search is not proof of absence; Chinese-language literature (e.g. CNKI on 竞彩 返奖率/赔率) was not searched.
- Rebate arrangements for high-volume pool bettors (known in racing) were not sourced; the Bloomberg article does not mention them.
- No source quantifies how often state football pools' rollovers actually push expected value above stake.
