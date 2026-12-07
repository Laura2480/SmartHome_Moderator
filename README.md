# SmartHome_Moderator

Benchmark: istruzioni in smart home + moderator properties (vincoli logici sugli stati dei device). Vedi `CLAUDE.md` per la struttura e `docs/contesto_riunione_2026-12-04.md` per obiettivo, pipeline e punti aperti.

Generare case:
```
python generator/home_devices.py --homes 10 --seed 42 --out data/homes/Home_devices.json
```
