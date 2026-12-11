#!/usr/bin/env bash
# Runs the whole pipeline: data -> dbt -> agent. Then start the dashboard yourself.
set -e
python data/generate_data.py
(cd transform && dbt build --profiles-dir .)
python agent/investigator.py "$@"
echo "Done. Now run: streamlit run app/streamlit_app.py"
