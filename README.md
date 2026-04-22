# raw_traces

Corpora brutos (FCC MBA, Norway HSDPA / Simula, Belgium 4G) usados para gerar JSON de throughput no `mec-streaming-framework`.

## Download

```bash
./download_raw_traces.sh
```

Variável opcional: `SKIP_EXTRACT=1` — só descarrega, sem `unzip` / `tar -xzf`.

O tarball **FCC** (`data-raw-2016-jun.tar.gz`, ~2.4 GB) às vezes devolve **403** a `curl`/`wget` (Akamai). Nesse caso, descarregue o ficheiro a partir da [página oficial de raw data 2016](https://www.fcc.gov/reports-research/reports/measuring-broadband-america/raw-data-measuring-broadband-america-2016) e coloque-o em `fcc/data-raw-2016-jun.tar.gz`, depois volte a correr o script (ou extraia manualmente com `tar -xzf`).

## Pós-processamento (no repositório `mec-streaming-framework`)

Ver `original_traces/README.md`: `convert_pensieve_raw_traces_to_framework.py` e `fcc_curr_webget_csv_to_bytesec_traces.py`.
