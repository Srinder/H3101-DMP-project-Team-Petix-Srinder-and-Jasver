# Week 3 — Data and Feature Preparation Submission

**Team Leader:** Srinder Kour Singh  
**Team Member:** Jasver Kour Singh  
**Team approval date:** 2026-12-23

We approved this Week 3 submission on 2026-12-23. We prepared these outputs as the team’s shared data-preparation handoff; Milestone 1 has not started yet.

## Files

- `data_feature_preparation.ipynb` — documented workflow, decisions, validation, and export steps.
- `finmark_feedback_prepared.csv` — deduplicated feedback with original measures, quality flags, and cleaned satisfaction score.
- `finmark_product_catalog_prepared.csv` — deduplicated product catalog; all-empty age-group field removed.
- `finmark_transactions_prepared.csv` — deduplicated transactions with parsed dates, missing/outlier flags, imputed amount, and date/amount features.
- `finmark_engineered_features.csv` — one row per customer; satisfaction and recommendation each have separate valid-response counts, medians, standard deviations, and low-score rates, plus transaction summaries. The rating summaries are computed from original valid responses, not imputed values.
- `cleaning_audit.txt` — cleaning counts, feature-engineering note, and validation results.

We kept the source tables separate because they have different row grains, and added one customer-level engineered table. We did not merge product offerings with customer activity because the activity files contain no product ID. Our source files also do not provide customer age/income or product ownership, so future recommendations can only be supported at the segment level with the current data.

## Rubric coverage in the notebook

- **Problem/need identification:** We connect FinMark’s lack of personalized product fit to the planned customer-segmentation goal and identify what the available behavior data can and cannot tell us.
- **Solution alternatives and design:** We compare row deletion with targeted imputation, global with transaction-type medians, outlier removal/capping with flag-and-retain, and raw joins with customer-level aggregation. We explain why we chose the less destructive, grain-safe options.
- **Implementation:** We use reusable OOP classes to load, clean, engineer, validate, and export the data in a repeatable sequence.
- **Data verification:** We assert expected row counts, key uniqueness, score bounds, source-value preservation, date parsing, customer coverage, feature-total reconciliation, and exported-file read-back.
- **Data cleaning:** We document each issue, its observed count, the chosen correction, and why we preserve original values and outlier flags.
- **Data collection and analysis:** We inventory and profile the three supplied CSVs, then summarize the issues found before cleaning.

## Our verification result

We executed all five notebook code cells in order against the supplied files. The checks confirmed the separate rating distributions match valid source responses, response counts reconcile, data integrity holds, and all four exported datasets can be read back with expected row counts and keys.

## Project Goal

Our longer-term project goal is to cluster customers by behavior and use those segments to guide personalized financial product recommendations. This folder is for Week 3 preparation only; we have not begun Milestone 1, clustering, or recommendations. When that work begins, we will exclude IDs and quality-control flags from behavioral inputs, prepare time features, and scale numeric features appropriately.

We do not combine satisfaction and recommendation into one measure or average either rating across a customer’s interactions. We summarize each valid score distribution separately using its median, standard deviation, response count, and share of scores from 1 through 5. Imputed satisfaction values remain in the row-level cleaned table but are excluded from these customer-level summaries. The source has no feedback interaction ID or date, so individual ratings cannot be matched to specific transactions.

## Why we chose these features

We use the median for survey-score summaries because ratings are bounded from 1 to 10 and the source includes missing and invalid values; the valid satisfaction-score median was 6.0. For missing transaction amounts, we use the median within transaction type because the amounts include very large observations that could pull an average upward. We preserve the original values and flags so the replacements and potential outliers remain visible.

For each customer, we summarize satisfaction and likelihood to recommend separately. Each measure has its own median, response count, standard deviation, and proportion of low scores (1–5). We chose these features to show a typical response, how much responses vary, and how much valid feedback supports the summary without blending two different survey questions. Imputed satisfaction values stay in the row-level cleaned data but are excluded from these customer-level summaries. We cannot link an individual rating to a particular transaction because the source has no feedback interaction ID or date.

We also include `Average_Transaction_Amount_Clean`, along with total and maximum transaction amounts. This is a separate financial-activity measure, not an average of satisfaction or recommendation.