#!/usr/bin/env bash
# Downloads the crop data from Kaggle into data/. The kaggle tool needs an API token, which the
# settings of a Kaggle account create.
set -euo pipefail
cd "$(dirname "$0")/.."
kaggle datasets download atharvaingle/crop-recommendation-dataset --path data --unzip
