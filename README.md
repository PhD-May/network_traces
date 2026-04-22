# raw_traces

Corpora brutos (FCC MBA, Norway HSDPA / Simula, Belgium 4G) usados para gerar JSON de throughput no `mec-streaming-framework`.

## Download

```bash
./download_raw_traces.sh
```

Variável opcional: `SKIP_EXTRACT=1` — só descarrega, sem `unzip` / `tar -xzf`.

## Pós-processamento (no repositório `mec-streaming-framework`)

Ver `original_traces/README.md`: `convert_pensieve_raw_traces_to_framework.py` e `fcc_curr_webget_csv_to_bytesec_traces.py`.
