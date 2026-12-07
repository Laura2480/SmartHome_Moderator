# SmartHome_Moderator

Benchmark per valutare se un LLM esegue istruzioni in una smart home rispettando le **moderator properties** (vincoli logici sugli stati dei device). Lavoro di Laura De Santis con Gaetano Cimino (UniSa), avviato dalla riunione del 4/12/2026. Il contesto completo, con le decisioni prese e i punti aperti, è in `docs/contesto_riunione_2026-12-04.md`; lo schizzo della pipeline in `docs/pipeline_schizzo.webp`.

## Struttura
- `prompts/generate_properties.md`: prompt standard per generare le proprietà da una casa. Placeholder `{{HOUSE_DESCRIPTION}}`, `{{MAX_COMPLEXITY}}`, `{{MAX_PER_LEVEL}}`. Non modificarlo senza OK di Laura: è il prompt concordato con Gaetano.
- `generator/home_devices.py`: generatore di case (stanze, device, stati, attributi, operazioni), derivato da `visual_home/device.py` di HomeBench. CLI: `--homes --seed --out --min-rooms --max-rooms --min-devices --max-devices --full --with-values`.
- `data/homes/Home_devices.json`: 10 case generate con lo script (chiavi `home_1`..`home_10`, stanza -> lista di device con `states`, `attributes` tipizzati e `operations`).
- `src/house_render.py`: carica le case e le rende come testo per `{{HOUSE_DESCRIPTION}}` (`python src/house_render.py --home home_1`); `house_index()` serve al validatore.
- `src/validate_properties.py`: controlli automatici sulle proprietà generate (grammatica, grounding, almeno 2 device, complessità dichiarata = calcolata, operatori d'ordine solo su numerici). Non controlla consistenza tra proprietà né fedeltà del testo.
- `src/generate_properties.py`: riempie il prompt e chiama Claude (`claude-opus-5-5`, streaming, effort `high`, fallback server-side sui rifiuti; il modello che ha risposto davvero è in `meta.model_served`). `--dry-run` stampa il prompt senza chiamare. Output in `results/properties/<home>_c<max>_n<per>_<model>.json` con meta, usage, testo grezzo, JSON e validazione; se il file esiste salta (`--force` per rigenerare).
- `tests/`: ancora vuoto.
- `results/`: output di generazione e valutazione.

## Benchmark di partenza
HomeBench (BITHLP, ACL 2025) è in `C:\Users\ldesa\PycharmProjects\HomeBench`, con la nota `NOTE_struttura_casa.md` su com'è fatta una casa. Non copiarlo qui (51 MB): leggerlo da lì.

## Regole
- Le formule delle proprietà seguono la grammatica del prompt: atomi `<room>.<device>.<attribute> <op> <value>`, `AND/OR/NOT`, parentesi, `TIME_IN("HH:MM","HH:MM")`. Stanze con underscore (`master_bedroom`, `dining_room`) sia nel generatore sia in `Home_devices.json` (convertito il 7/12/2026; l'originale con spazi resta in Desktop\Device_IoT).
- Ogni generazione con Claude usa seed e parametri espliciti e salva l'output JSON validato in `results/`, un file per casa, saltando le case già fatte se riparte.
- Chiave API Anthropic: `generate_properties.py` la legge da `--key-file` (default `PhD_Report/crawler/config_v2.json`, campo `anthropic_api_key`), altrimenti dall'ambiente. Mai nel repo, mai in chat, mai nei risultati.
- Opus 5.5 non accetta `temperature`: la varietà voluta in riunione va ottenuta in altro modo (più run, prompt leggermente diversi), non con la temperatura.
- Il paper dichiarerà che ambienti e proprietà sono generati con Claude e validati a mano.
