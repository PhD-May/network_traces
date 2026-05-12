# network_traces

Repositorio de traces de rede para ABR/emulador/HAS, organizado em tres estagios:
- `raw_traces/`: dados como foram baixados.
- `intermediate/`: dados normalizados/intermediarios (antes do formato final do framework).
- `cooked_traces/`: JSON final em `throughput_kbps` para upload/execucao.

Este repositorio deve ficar irmao de `mec-streaming-framework` (ex.: `doctor/network_traces` e `doctor/mec-streaming-framework`).

## Estrutura

| Caminho | Conteudo |
|---|---|
| `raw_traces/belgium/` | Dataset 4G/LTE Belgium (`logs_all.zip`, `extracted/*.log`). |
| `raw_traces/hsdpa/` | Logs Norway HSDPA (mirror Simula, pastas espelhadas pelo `wget`). |
| `raw_traces/fcc/` | Tarball FCC + extracao/CSV quando disponivel. |
| `intermediate/pensieve_train/train/` | Traces cooked estilo Pensieve (`time_s throughput_Mbit/s`) para merge de treino. |
| `cooked_traces/train/` | Merge em JSON (`original_traces_train_merged_throughput_kbps.*`). |
| `cooked_traces/{belgium,hsdpa,fcc}/` | Um JSON por trace para o framework/HAS. |

## Download dos raw traces

```bash
./download_raw_traces.sh
```

- `SKIP_EXTRACT=1`: so baixa (sem `unzip`/`tar -xzf`).
- FCC pode falhar com 403 (Akamai) via `curl`/`wget`; nesse caso, baixe manualmente e coloque em `raw_traces/fcc/data-raw-2016-jun.tar.gz`.

## Processamento no mec-streaming-framework

Executar da raiz de `mec-streaming-framework`.

### Merge do train intermediario -> JSON

Entrada padrao: `../network_traces/intermediate/pensieve_train/train`
Saida padrao: `../network_traces/cooked_traces/train/`

```bash
python3 scripts/build_original_traces_train_merge.py
# opcional: sobrescrever caminhos de saida
# python3 scripts/build_original_traces_train_merge.py \
#   --out-json ../network_traces/cooked_traces/train/original_traces_train_merged_throughput_kbps.json \
#   --out-meta ../network_traces/cooked_traces/train/original_traces_train_merged_throughput_kbps.meta.json
```

### Raw -> cooked por corpus

```bash
python3 scripts/convert_pensieve_raw_traces_to_framework.py \
  --out-dir ../network_traces/cooked_traces/belgium \
  ../network_traces/raw_traces/belgium/extracted --glob "*.log"

python3 scripts/convert_pensieve_raw_traces_to_framework.py \
  --out-dir ../network_traces/cooked_traces/hsdpa \
  ../network_traces/raw_traces/hsdpa --glob "*.log"
```

Para FCC: `curr_webget_*.csv` -> bytes/s por sessao (`fcc_curr_webget_csv_to_bytesec_traces.py`) -> JSON (`convert_pensieve_raw_traces_to_framework.py`).

## Git

O `.gitignore` evita versionar arquivos grandes recriaveis (zips/extracoes/raw dumps) e o conteudo de `intermediate/pensieve_train/train/` (mantendo `.gitkeep`).
