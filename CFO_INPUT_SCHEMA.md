# CFO input schema

Place four CSV files in DATA_DIR (default data/): balance.csv, ledger.csv, receivables.csv, payables.csv. See README.md for exact headers and allowed values.

All monetary values across all files must use one currency and one scale. The engine does not convert currencies. Use reconciled, current accounting records. The legacy CSV files in the repository root are sample fixtures only; do not use them as production data until provenance, currency, units, and reporting date are independently confirmed.
