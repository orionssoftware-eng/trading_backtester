```text
$$$$$$$$\ $$$$$$$\   $$$$$$\  $$$$$$$\  $$$$$$\ $$\   $$\  $$$$$$\                                 
\__$$  __|$$  __$$\ $$  __$$\ $$  __$$\ \_$$  _|$$$\  $$ |$$  __$$\                                
   $$ |   $$ |  $$ |$$ /  $$ |$$ |  $$ |  $$ |  $$$$\ $$ |$$ /  \__|                               
   $$ |   $$$$$$$  |$$$$$$$$ |$$ |  $$ |  $$ |  $$ $$\$$ |$$ |$$$$\                                
   $$ |   $$  __$$< $$  __$$ |$$ |  $$ |  $$ |  $$ \$$$$ |$$ |\_$$ |                               
   $$ |   $$ |  $$ |$$ |  $$ |$$ |  $$ |  $$ |  $$ |\$$$ |$$ |  $$ |                               
   $$ |   $$ |  $$ |$$ |  $$ |$$$$$$$  |$$$$$$\ $$ | \$$ |\$$$$$$  |                               
   \__|   \__|  \__|\__|  \__|\_______/ \______|\__|  \__| \______/                                
                                                                                                   
                                                                                                   
                                                                                                   
$$$$$$$\   $$$$$$\   $$$$$$\  $$\   $$\ $$$$$$$$\ $$$$$$$$\  $$$$$$\ $$$$$$$$\ $$$$$$$$\ $$$$$$$\  
$$  __$$\ $$  __$$\ $$  __$$\ $$ | $$  |\__$$  __|$$  _____|$$  __$$\\__$$  __|$$  _____|$$  __$$\ 
$$ |  $$ |$$ /  $$ |$$ /  \__|$$ |$$  /    $$ |   $$ |      $$ /  \__|  $$ |   $$ |      $$ |  $$ |
$$$$$$$\ |$$$$$$$$ |$$ |      $$$$$  /     $$ |   $$$$$\    \$$$$$$\    $$ |   $$$$$\    $$$$$$$  |
$$  __$$\ $$  __$$ |$$ |      $$  $$<      $$ |   $$  __|    \____$$\   $$ |   $$  __|   $$  __$$< 
$$ |  $$ |$$ |  $$ |$$ |  $$\ $$ |\$$\     $$ |   $$ |      $$\   $$ |  $$ |   $$ |      $$ |  $$ |
$$$$$$$  |$$ |  $$ |\$$$$$$  |$$ | \$$\    $$ |   $$$$$$$$\ \$$$$$$  |  $$ |   $$$$$$$$\ $$ |  $$ |
\_______/ \__|  \__| \______/ \__|  \__|   \__|   \________| \______/   \__|   \________|\__|  \__|
```

```text

Professional backtesting engine for Dukascopy data.
Bar-based signals - Tick-by-tick execution - External strategies.

> **Note on formatting:** Every ASCII block in this document is wrapped in a code fence to prevent GitHub from collapsing the lines. Keep the fences intact when editing the file.

```

```text
## Table of Contents

1. [Features](#1-features)
2. [Architecture](#2-architecture)
3. [Installation and Dependencies](#3-installation-and-dependencies)
4. [Quick Start: GUI Batch File](#4-quick-start-gui-batch-file)
5. [Usage: GUI and CLI](#5-usage-gui-and-cli)
6. [External Strategies](#6-external-strategies)
7. [Prop Trading](#7-prop-trading)
8. [Tick-by-Tick Execution](#8-tick-by-tick-execution)
9. [Reports and Analysis](#9-reports-and-analysis)
10. [Project Structure](#10-project-structure)
11. [Requirements, Limitations, and Conventions](#11-requirements-limitations-and-conventions)

## 1. Features

**Backtesting Engine**
- **BAR** (candle) or **TICK-by-TICK** hybrid execution
- Parquet/Pickle cache with hash-based keys (path + size + mtime)
- Real costs: slippage (entry only), commissions per lot/side, overnight swaps with 22:00 rollover
- Multi-timeframe support declared by strategies (`REQUIRED_TFS`)
- External strategies as Python plugins in the `strategy/` folder

**Advanced Analysis**
- Detailed CSV trade reports with metadata and full statistics
- MAE (Maximum Adverse Excursion): worst floating PnL per trade, including swaps and commissions
- Daily, maximum (trailing or static), and floating drawdowns
- Win rate, profit factor, expectancy, CAGR, best/worst days

**User Interface**
- Modern CustomTkinter GUI with collapsible sections and live headers
- Integrated tick downloader (`dukascopy-node` via npx), single or massive
- Real-time progress bars, ETA, and CLI log
- Dynamic strategy parameters generated directly from files in `strategy/`

**Performance**
- Chunk-based tick reading (500,000 rows), constant memory footprint
- RAM + Disk cache, preventing unnecessary rebuilds
- Vectorized numpy tick engine with diagnostic counters

```

## 2. Architecture

```text
DOWNLOADER (GUI)  -->  RAW tick CSV in download/
        |
        v
CACHE (dukascopy_cache.py)
  RAM -> Parquet -> build from tick (bid resample, logged anomalies)
        |
        v
STRATEGIES (strategy/*.py)
  build_signals(ctx) -> list of signals {dt, side, sl?, tp?}
        |
        v
ENGINE (dukascopy_backtest.py)
  BAR or TICK execution + Prop Guard + costs + MAE + margins
        |
        v
OUTPUT
  CLI log, GUI table, single CSV report, JSON, massive summary CSV

```
```text

Motore di backtesting per dati Dukascopy: segnali su barre, esecuzione
tick-by-tick, strategie esterne come plugin Python.

> Nota grafica: ogni blocco ASCII di questo documento vive dentro un fence
> perche' GitHub altrimenti collassa le righe. Mantieni i fence quando
> modifichi il file.

## Indice

1. [Caratteristiche](#1-caratteristiche)
2. [Architettura](#2-architettura)
3. [Installazione e dipendenze](#3-installazione-e-dipendenze)
4. [Avvio rapido: batch per la GUI](#4-avvio-rapido-batch-per-la-gui)
5. [Utilizzo: GUI e CLI](#5-utilizzo-gui-e-cli)
6. [Strategie esterne](#6-strategie-esterne)
7. [Prop trading](#7-prop-trading)
8. [Esecuzione tick-by-tick](#8-esecuzione-tick-by-tick)
9. [Report e analisi](#9-report-e-analisi)
10. [Struttura del progetto](#10-struttura-del-progetto)
11. [Requisiti, limiti e convenzioni](#11-requisiti-limiti-e-convenzioni)

## 1. Caratteristiche

**Motore**

- Esecuzione BAR (candele) oppure TICK-by-TICK ibrida
- Cache Parquet/Pickle con chiave hash (path + size + mtime)
- Costi reali: slippage (solo entry), commissioni per lotto/lato,
  swap per notte con rollover alle 22:00
- Multi-timeframe dichiarato dalle strategie (REQUIRED_TFS)
- Strategie come plugin Python nella cartella strategy/

**Analisi**

- Report CSV per operazione con metadati e statistiche complete
- MAE (max_dd_trade): peggior flottante per trade, swap e commissioni inclusi
- Drawdown giornaliero, massimo (trailing o statico), floating
- Win rate, profit factor, expectancy, CAGR, giorni migliori/peggiori

**Interfaccia**

- GUI CustomTkinter con sezioni collassabili e header informativi
- Download tick integrato (dukascopy-node via npx), singolo o massivo
- Barra di avanzamento, ETA e log CLI in tempo reale
- Parametri strategia generati dinamicamente dai file in strategy/

**Prestazioni**

- Lettura tick a chunk da 500.000 righe, memoria costante
- Cache RAM + disco, nessun rebuild inutile
- Tick engine vettorizzato numpy con contatori diagnostici
```
## 2. Architettura

```text
DOWNLOADER (GUI)  -->  RAW tick CSV in download/
        |
        v
CACHE (dukascopy_cache.py)
  RAM -> Parquet -> build da tick (resample bid, anomalie loggate)
        |
        v
STRATEGIE (strategy/*.py)
  build_signals(ctx) -> lista segnali {dt, side, sl?, tp?}
        |
        v
MOTORE (dukascopy_backtest.py)
  esecuzione BAR oppure TICK + Prop Guard + costi + MAE + margini
        |
        v
OUTPUT
  log CLI, tabella GUI, report CSV singolo, JSON, CSV riepilogo massivo
```
```text
## 3. Installazione e dipendenze

1. Python 3.10 o superiore: <https://www.python.org/downloads/>
   Durante il setup spuntare "Add python.exe to PATH".
2. Repository:

   ```bash
   git clone https://github.com/orionssoftware-eng/trading_backtester.git
   cd dukascopy
   ```

3. Ambiente virtuale:

   ```bash
   python -m venv venv
   venv\Scripts\activate        # Windows
   source venv/bin/activate     # Linux/Mac
   ```

4. Dipendenze Python (comando unico):

   ```bash
   python -m pip install --upgrade pip
   pip install pandas numpy pyarrow customtkinter
   ```

5. Node.js LTS, serve solo al downloader dei tick: <https://nodejs.org/>

   ```bash
   node --version
   npx --version
   ```

6. Cartelle dati (create al primo uso, escluse da git):
   `download/`, `cache/`, `reports/`

## 4. Avvio rapido: batch per la GUI

Avvio consigliato: doppio click su `avvia_gui.bat` nella root del repository.
Il batch attiva il venv e lancia la GUI: e' il modo previsto per partire
senza ricordare comandi.

```bat
@echo off
cd /d %~dp0
call venv\Scripts\activate.bat
python dukascopy_gui.py
```

Se il venv ha un nome diverso, adattare la riga "call".
Avvio manuale equivalente: `python dukascopy_gui.py`

## 5. Utilizzo: GUI e CLI

**GUI** - sezioni collassabili: DOWNLOADER, BACKTESTER, PARAMETRI SINGOLO,
SELETTORE MASSIVO, PARAMETRI STRATEGIA, OUTPUT, OPERAZIONI.
All'avvio tutto chiuso tranne DOWNLOADER; OUTPUT si apre al lancio di un job,
OPERAZIONI all'arrivo dei risultati. Pulsante maestro comprimi/esplandi tutto.

**CLI - test singolo a barre**

```bash
python dukascopy_backtest.py --symbol EURUSD --tf M5 \
  --strategy STRESS_PULLBACK_DOJI \
  --date-from 2026-01-01 --date-to 2026-12-31 \
  --single-report 1 --execution BAR
```

**CLI - test singolo tick-by-tick con costi**

```bash
python dukascopy_backtest.py --symbol XAUUSD --tf M5 \
  --strategy TF_TREND_SLTP --execution TICK \
  --slippage-points 2 --commission-per-lot-side 3.5 \
  --swap-long -5.0 --swap-short 2.5
```

**CLI - test massivo**

```bash
python dukascopy_backtest.py --massive \
  --symbols EURUSD,GBPUSD,XAUUSD --tfs M5,M15,H1 \
  --strategies STRESS_PULLBACK_DOJI,TF_TREND_SLTP
```

**CLI - cache, elenco e metadati strategie**

```bash
python dukascopy_backtest.py --cache-only --symbols XAUUSD --tfs M1,M5,M15,M30,H1,H4,D1
python dukascopy_backtest.py --list-strategies
python dukascopy_backtest.py --describe-strategies
```

## 6. Strategie esterne

Ogni strategia e' un file `.py` in `strategy/` con questo contratto:

```python
NAME = "MIA_STRATEGIA"        # identificativo univoco
VERSION = 1                   # finisce nei report
DESCRIPTION = "Una riga"      # mostrata in GUI
REQUIRED_TFS = ["H1", "D1"]   # TF extra da precaricare
PARAMS = {                    # schema parametri per la GUI
    "ema_fast": {"type": "int", "default": 20,
                 "min": 2, "max": 400, "label": "EMA veloce"},
}

def build_signals(ctx):
    df = ctx.bars()            # TF principale, filtrato per date
    h1 = ctx.bars("H1")        # TF extra dichiarato
    ema  = ctx.ind.ema(df["Close"], ctx.params["ema_fast"])
    return [{"dt": ..., "side": "BUY", "sl": ..., "tp": ...}]
```

Regola d'oro: `dt` e' la barra di INGRESSO, cioe' quella successiva al setup
(niente lookahead). Se `sl`/`tp` mancano, il motore usa il Low/High della
barra precedente e il tp_percent configurato.

Indicatori ufficiali (`ctx.ind`):

| Metodo                 | Descrizione                      |
| ---------------------- | -------------------------------- |
| `ema(series, span)`    | Media mobile esponenziale        |
| `sma(series, n)`       | Media mobile semplice            |
| `rsi(series, period)`  | Relative Strength Index          |
| `macd(series)`         | Ritorna (macd, signal, hist)     |
| `adx(h, l, c, period)` | Ritorna (plus_di, minus_di, adx) |
| `atr(h, l, c, period)` | Average True Range               |

Template commentato: `strategy/_template.py`.
Guida sviluppatore: `strategy/GUIDA_SVILUPPO.md`.
I file che iniziano con "_" vengono ignorati dalla discovery.

## 7. Prop trading

Limiti da GUI o CLI (vuoto o 0 = disattivo):

| Flag CLI                | Significato                         |
| ----------------------- | ----------------------------------- |
| `--prop-mode 1`         | Attiva la modalita' Prop            |
| `--prop-daily-dd 3`     | Drawdown giornaliero max (%)        |
| `--prop-max-dd 6`       | Drawdown max/trailing (%)           |
| `--prop-dd-trailing 1`  | DD misurato dal picco equity        |
| `--prop-consistency 25` | Giorno migliore <= 25% profitto tot |
| `--prop-target 10`      | Stop positivo al target (%)         |
| `--prop-max-floating 1` | Perdita flottante max (%)           |

Capitale e leva: `--initial-balance`, `--leverage` (intero); la leva
determina il margine richiesto per ogni posizione aperta.
Esiti nel report: PASS, BREACH, CONSISTENCY_FAIL, NO_TARGET, NO_BREACH.

Nota: in BAR la Prop vede l'equity al close delle barre; in TICK la vede a
ogni tick (misura reale, piu' severa). Un NO_BREACH ottenuto in BAR puo'
diventare BREACH in TICK.

## 8. Esecuzione tick-by-tick

Architettura ibrida: i segnali nascono sulle barre del TF scelto,
l'esecuzione scorre i tick RAW (colonne timestamp, askPrice, bidPrice).

```text
BAR  :  [====]  [====]  [====]   valutazione a ogni candela
TICK :  ||||||  ||||||  ||||||   valutazione a ogni tick
```

- entry al primo tick della barra del segnale, spread reale
- SL/TP al tocco del bid (long) o dell'ask (short)
- slippage in punti SOLO sull'entry (anche sui reversal)
- commissione per lotto per lato (meta' open, meta' close)
- swap per lotto per notte, long/short separati, rollover 22:00
- RAW obbligatorio in TICK mode; la cache serve solo per i segnali
- diagnostica nel log: [TICK DIAG] con chunk, righe lette/valide,
  tick processati e scarti per causa (invalid / range / non monotoni)

## 9. Report e analisi

Report CSV singolo in `reports/`, nome:

```text
single_ASSET_TF_STRATEGIA_BAR|TICK_SLP.._PARAMETRI_DA_A_timestamp.csv
```

Intestazione con righe "# chiave;valore" (metadati, parametri, statistiche,
versione e file della strategia, contatori tick) seguita dalla tabella:

```text
ticket, signal_time, open_time, close_time, side, volume, entry, exit,
sl_final, tp_final, reason, outcome, source, duration_min, swap,
commission, pnl, max_dd_trade, balance_after
```

Lettura in pandas ignorando i metadati:

```python
pd.read_csv(path, sep=";", comment="#")
```

Il massivo scrive un riepilogo ordinato per profitto con colonne prop, DD e
costi. La GUI mostra le operazioni con colonna DD Max e riepilogo
Tot/Vol/Profitto/DD/Balance/Prop.

## 10. Struttura del progetto

```text
dukascopy/
|-- avvia_gui.bat               BATCH DI AVVIO DELLA GUI (doppio click)
|-- dukascopy_gui.py            interfaccia grafica
|-- dukascopy_backtest.py       motore, CLI, report
|-- dukascopy_cache.py          cache TF + lettore tick
|-- README.md                   questo documento
|-- .gitignore                  esclude dati, cache, report, venv
|-- strategy/
|   |-- GUIDA_SVILUPPO.md       contratto e checklist sviluppatore
|   |-- _template.py            esempio commentato (ignorato)
|   |-- stress_pullback_doji.py
|   |-- listener_ema50.py
|   |-- trend_pullback_h1d1.py
|   |-- tf_trend_sltp.py
|-- download/                   RAW tick (escluso da git)
|-- cache/                      Parquet per simbolo/TF (escluso)
|-- reports/                    CSV di output (escluso)
```

## 11. Requisiti, limiti e convenzioni

**Requisiti**: Python 3.10+, pandas, numpy, pyarrow, customtkinter;
Node.js solo per il downloader dei tick.

**Limiti noti del modello**

- niente book/order queue: fill al tocco, nessun parziale
- slippage modellato (fisso), non osservabile dai dati
- sui gap il fill avviene al primo tick disponibile oltre il livello
- swap conteggiato per notti solari al rollover, senza triple wedge

**Convenzioni repo**

- dati, cache e report NON vanno committati (.gitignore)
- un commit piccolo e descrittivo prima di ogni modifica importante
- le strategie vivono solo in strategy/: il motore non ne contiene

Domande o problemi: apri una issue o contatta il manutentore del repo.