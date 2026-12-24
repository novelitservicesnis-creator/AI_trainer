# Day 1 | 2026-12-18
M1: Python returned Follow-up later for a fictional 15-day email. The 27B model failed to load and timed out. Used installed dagbs/qwen2.5-coder-7b-instruct-abliterated:latest.
M2: local_ai.py handles local Ollama calls. requirements.txt records installed packages.
M3: api.py provides GET /health and POST /ask on 127.0.0.1:8000.
M4: Both require Authorization Bearer PERSONAL_AI_KEY (environment value) and X-Project Process360. Local label only. No external system or customer data accessed.
Live HTTP checks via python -B - returned health 200, ask 200 Follow-up later, missing credentials 401 and unknown project 403. Verification server stopped.
Next pending approval: Day 2 M5 login review.
