# Dashboard storytelling and analytical choices

The interface is designed around actual business questions, not a generic collection of charts. All dashboard values are calculated from the existing, read-only DLD warehouse; no fabricated numbers or new transaction records are introduced.

| Dashboard | Business question | Visual and interpretation |
|---|---|---|
| Project home | What is the scope and purpose? | Raw record total, exact transaction-class composition, documented data flow, links to analytical modules and source limitations. |
| Market overview | How large and concentrated is the selected market? | Comparative KPIs with identical non-date filters; annual bar charts, same-cutoff year comparison, community activity shares, price brackets, paired property-type shares by count and recorded value, registration composition. |
| Trends | How has activity and composition changed? | Latest complete month versus the same month last year (if selected), monthly timeline, annual bars with incomplete years marked, monthly count heatmap, median recorded AED/m² with nulls shown as gaps and normalized registration mix by year. |
| Communities | How do places differ? | Count-versus-median-unit-value bubble chart (log x-axis; marker size scales with value; at least 30 priced records, top 50 by count), ranked bars, concentration and community versus city scope drill-down. |
| Forecast | What is projected, and how reliable are the forecasts? | Observations and forecast with empirical band, model error comparison on validation and final holdout, common-scale range plots. Selection remains fixed by validation. The chosen seasonal-naive forecast has worse holdout MAE than its comparator, explicitly shown. |
| Estimator | What can a price model estimate, and what is its error? | CatBoost versus historical baseline errors, temporal data split, feature importance, point estimate with empirical error band. |
| Data analyst | What does a supported analytical query produce? | Intent-matched chart with auditable result table. Rule-based intent routing, not an external LLM. |
| Data quality | Where are the gaps and limitations? | Structural checks, unusual-value flag counts, transaction class composition, building link coverage and source fingerprints. |

## Comparison rules

- KPI ratios use the immediately preceding period of exactly the same number of calendar days, preserving property/community/registration/transaction-class filters. A comparison is unavailable if the preceding window falls before the eligible data start. Percentage change is not calculated against zero.
- Annual bars represent selected calendar dates only. Incomplete calendar years are striped; the separate same-calendar-cutoff comparison uses the latest selected year's start to the selected end date and the same calendar cutoff in the preceding year, if both fall inside the selection.
- A complete month must be enclosed by the effective date range. An empty complete calendar month means zero matching records. Median unit value has no observation in an empty month and is not interpolated.
- Brackets use lower-inclusive, upper-exclusive amount thresholds and omit unavailable/nonpositive amounts, which are separately counted. Shares are reconciled against the relevant denominator; medians are computed directly from transactions.
- Transaction counts represent recorded events, not unique properties or households. Cross-class sums describe recorded amounts, not total sales revenue. Higher values do not imply higher returns.
- User-selected filters affect analytical pages, including all cards and charts. The precomputed forecasts and model evaluation remain citywide (sales) and are explicitly labeled.
- No new match claims, model retraining, rental analysis or new external data were added in this visual update.
