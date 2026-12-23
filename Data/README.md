# Project data

This folder is needed by the FinMark pipeline and notebooks.

- `Raw Data/` contains the original supplied CSV files. Keep these as the source of truth; the pipeline reads them and does not overwrite them.
- `Clean/` contains generated, cleaned tables, the customer-level engineered feature table, and the audit log. These can be regenerated from the raw files by running the Week 2 preparation notebook or pipeline.

The current customer features keep satisfaction and likelihood to recommend separate. For each, the customer-level table reports valid-response count, median, standard deviation, and low-score rate rather than averaging across interactions.