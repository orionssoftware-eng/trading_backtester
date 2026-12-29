# Guida allo sviluppo delle strategie

Una strategia = **un file `.py`** dentro `C:\trading\dukascopy\strategy\`.
Il motore le scopre all'avvio: nessun file del motore va toccato.

## Regole di cartella e naming
- Un file = una strategia. Nome file libero; il nome ufficiale è la costante `NAME`.
- I file che iniziano con `_` sono **ignorati** (es. `_template.py`).
- Un file con errore di sintassi o contratto incompleto viene **saltato con warning**: non rompe gli altri.

## Contratto obbligatorio
```python
NAME = "MIA_STRATEGIA"          # identificativo univoco, maiuscolo
VERSION = 1                     # intero: finisce nei report CSV
DESCRIPTION = "Una riga"        # mostrata in GUI
REQUIRED_TFS = []               # TF extra oltre al principale, es. ["H1", "D1"]
PARAMS = {}                     # opzionale: schema parametri (vedi sotto)

def build_signals(ctx):
    ...
    return signals              # lista di dizionari segnale