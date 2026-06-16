#!/bin/bash
# Deterministic MCQ verification — gold answer baked in at generation time
EXPECTED="AC"
ANSWER=$(cat /app/answer.txt 2>/dev/null | tr -d '[:space:]' | tr '[:lower:]' '[:upper:]')

# For single-letter answers compare first char only; for multi-char (>26 choices) compare full string
if [ "${#EXPECTED}" -eq 1 ]; then
  ANSWER=$(echo "$ANSWER" | head -c1)
fi

if [ "$ANSWER" = "$EXPECTED" ]; then
  echo 1 > /logs/verifier/reward.txt
else
  echo 0 > /logs/verifier/reward.txt
fi
