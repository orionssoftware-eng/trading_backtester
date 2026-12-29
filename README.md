 _______   __    __  __    __   ______    ______    ______    ______   _______   __      __         
/       \ /  |  /  |/  |  /  | /      \  /      \  /      \  /      \ /       \ /  \    /  |        
$$$$$$$  |$$ |  $$ |$$ | /$$/ /$$$$$$  |/$$$$$$  |/$$$$$$  |/$$$$$$  |$$$$$$$  |$$  \  /$$/         
$$ |  $$ |$$ |  $$ |$$ |/$$/  $$ |__$$ |$$ \__$$/ $$ |  $$/ $$ |  $$ |$$ |__$$ | $$  \/$$/          
$$ |  $$ |$$ |  $$ |$$  $$<   $$    $$ |$$      \ $$ |      $$ |  $$ |$$    $$/   $$  $$/           
$$ |  $$ |$$ |  $$ |$$$$$  \  $$$$$$$$ | $$$$$$  |$$ |   __ $$ |  $$ |$$$$$$$/     $$$$/            
$$ |__$$ |$$ \__$$ |$$ |$$  \ $$ |  $$ |/  \__$$ |$$ \__/  |$$ \__$$ |$$ |          $$ |            
$$    $$/ $$    $$/ $$ | $$  |$$ |  $$ |$$    $$/ $$    $$/ $$    $$/ $$ |          $$ |            
$$$$$$$/   $$$$$$/  $$/   $$/ $$/   $$/  $$$$$$/   $$$$$$/   $$$$$$/  $$/           $$/             
                                                                                                    
                                                                                                    
                                                                                                    
 _______    ______    ______   __    __  ________  ________   ______   ________  ________  _______  
/       \  /      \  /      \ /  |  /  |/        |/        | /      \ /        |/        |/       \ 
$$$$$$$  |/$$$$$$  |/$$$$$$  |$$ | /$$/ $$$$$$$$/ $$$$$$$$/ /$$$$$$  |$$$$$$$$/ $$$$$$$$/ $$$$$$$  |
$$ |__$$ |$$ |__$$ |$$ |  $$/ $$ |/$$/     $$ |   $$ |__    $$ \__$$/    $$ |   $$ |__    $$ |__$$ |
$$    $$< $$    $$ |$$ |      $$  $$<      $$ |   $$    |   $$      \    $$ |   $$    |   $$    $$< 
$$$$$$$  |$$$$$$$$ |$$ |   __ $$$$$  \     $$ |   $$$$$/     $$$$$$  |   $$ |   $$$$$/    $$$$$$$  |
$$ |__$$ |$$ |  $$ |$$ \__/  |$$ |$$  \    $$ |   $$ |_____ /  \__$$ |   $$ |   $$ |_____ $$ |  $$ |
$$    $$/ $$ |  $$ |$$    $$/ $$ | $$  |   $$ |   $$       |$$    $$/    $$ |   $$       |$$ |  $$ |
$$$$$$$/  $$/   $$/  $$$$$$/  $$/   $$/    $$/    $$$$$$$$/  $$$$$$/     $$/    $$$$$$$$/ $$/   $$/ 
                                                                                                    
                                                                                                    
                                                                                                    
+----------------------------------------------------------------------------+
|                                                                            |
|   Dukascopy Backtester - Motore di backtesting per dati Dukascopy          |
|   Segnali su barre - Esecuzione tick-by-tick - Strategie esterne           |
|                                                                            |
|     .-|[-]|-.-|[-]|-.-|[-]|-.-|[-]|-.-|[-]|-.                               |
|                                                                            |
+----------------------------------------------------------------------------+
| INDICE                                                                     |
+----------------------------------------------------------------------------+
|    1. Caratteristiche                                                      |
|    2. Architettura                                                         |
|    3. Installazione e dipendenze                                           |
|    4. Avvio rapido: batch per la GUI                                       |
|    5. Utilizzo: GUI e CLI                                                  |
|    6. Strategie esterne                                                    |
|    7. Prop trading                                                         |
|    8. Esecuzione tick-by-tick                                              |
|    9. Report e analisi                                                     |
|   10. Struttura del progetto                                               |
|   11. Requisiti, limiti e convenzioni                                      |
|                                                                            |
+----------------------------------------------------------------------------+
| 1. CARATTERISTICHE                                                         |
+----------------------------------------------------------------------------+
|  - Esecuzione BAR (candele) oppure TICK-by-TICK ibrida                     |
|  - Cache Parquet/Pickle con chiave hash (path + size + mtime)              |
|  - Costi reali: slippage (solo entry), commissioni per lotto/lato,         |
|    swap per notte con rollover alle 22:00                                  |
|  - Strategie come plugin Python in strategy/ con parametri dinamici        |
|  - Report CSV per operazione con metadati, statistiche e MAE               |
|  - Regole Prop Firm: DD giornaliero, max/trailing DD, consistenza,         |
|    target, max floating                                                    |
|  - GUI CustomTkinter con sezioni collassabili e header informativi         |
|  - Download tick integrato (dukascopy-node via npx), singolo o massivo     |
|  - Test massivo: griglia simboli x TF x strategie x combo ncp/rev/step5    |
|                                                                            |
+----------------------------------------------------------------------------+
| 2. ARCHITETTURA                                                            |
+----------------------------------------------------------------------------+
|   DOWNLOADER (GUI)  -->  RAW tick CSV in download/                         |
|           |                                                              |
|           v                                                                |
|   CACHE (dukascopy_cache.py)                                               |
|     RAM -> Parquet -> build da tick (resample bid, anomalie loggate)       |
|           |                                                              |
|           v                                                                |
|   STRATEGIE (strategy/*.py)                                                |
|     build_signals(ctx) -> lista segnali {dt, side, sl?, tp?}               |
|           |                                                              |
|           v                                                                |
|   MOTORE (dukascopy_backtest.py)                                           |
|     esecuzione BAR oppure TICK + Prop Guard + costi + MAE + margini        |
|           |                                                              |
|           v                                                                |
|   OUTPUT                                                                   |
|     log CLI, tabella GUI, report CSV singolo, JSON, CSV riepilogo massivo  |
|                                                                            |
+----------------------------------------------------------------------------+
| 3. INSTALLAZIONE E DIPENDENZE                                              |
+----------------------------------------------------------------------------+
|  1) Python 3.10 o superiore:                                               |
|         https://www.python.org/downloads/                                  |
|     Durante il setup spuntare "Add python.exe to PATH".                    |
|  2) Repository:                                                            |
|         git clone https://github.com/orionssoftware-eng/dukascopy.git      |
|         cd dukascopy                                                       |
|  3) Ambiente virtuale:                                                     |
|         python -m venv venv                                                |
|         venv\Scripts\activate            (Windows)                         |
|         source venv/bin/activate         (Linux/Mac)                       |
|  4) Dipendenze Python (comando unico):                                     |
|         python -m pip install --upgrade pip                                |
|         pip install pandas numpy pyarrow customtkinter                     |
|  5) Node.js LTS (serve solo al downloader dei tick):                       |
|         https://nodejs.org/                                                |
|         verifica:  node --version   e   npx --version                      |
|  6) Cartelle dati (create al primo uso, escluse da git):                   |
|         download/   cache/   reports/                                      |
|                                                                            |
+----------------------------------------------------------------------------+
| 4. AVVIO RAPIDO: BATCH PER LA GUI                                          |
+----------------------------------------------------------------------------+
|                                                                            |
|     >>>  AVVIO CONSIGLIATO: doppio click su  avvia_gui.bat  <<<            |
|                                                                            |
|  Il batch si trova nella root del repository: attiva il venv e lancia      |
|  la GUI. E' il modo previsto per partire, senza ricordare comandi.         |
|  Contenuto di riferimento:                                                 |
|      @echo off                                                             |
|      cd /d %~dp0                                                           |
|      call venv\Scripts\activate.bat                                        |
|      python dukascopy_gui.py                                               |
|  Se il venv ha un nome diverso o Python non risiede nel venv,              |
|  adattare la riga "call" e/o il percorso del python.                       |
|  Avvio manuale equivalente:  python dukascopy_gui.py                       |
|                                                                            |
+----------------------------------------------------------------------------+
| 5. UTILIZZO: GUI E CLI                                                     |
+----------------------------------------------------------------------------+
|  GUI: sezioni collassabili DOWNLOADER, BACKTESTER, PARAMETRI SINGOLO,      |
|  SELETTORE MASSIVO, PARAMETRI STRATEGIA, OUTPUT, OPERAZIONI.               |
|  All'avvio tutto chiuso tranne DOWNLOADER; OUTPUT si apre al lancio        |
|  di un job, OPERAZIONI all'arrivo dei risultati.                           |
|                                                                            |
|  CLI - Test singolo a barre:                                               |
|    python dukascopy_backtest.py --symbol EURUSD --tf M5 \                  |
|      --strategy STRESS_PULLBACK_DOJI \                                     |
|      --date-from 2026-01-01 --date-to 2026-12-31 \                         |
|      --single-report 1 --execution BAR                                     |
|                                                                            |
|  CLI - Test singolo tick-by-tick con costi:                                |
|    python dukascopy_backtest.py --symbol XAUUSD --tf M5 \                  |
|      --strategy TF_TREND_SLTP --execution TICK \                           |
|      --slippage-points 2 --commission-per-lot-side 3.5 \                   |
|      --swap-long -5.0 --swap-short 2.5                                     |
|                                                                            |
|  CLI - Test massivo:                                                       |
|    python dukascopy_backtest.py --massive \                                |
|      --symbols EURUSD,GBPUSD,XAUUSD --tfs M5,M15,H1 \                      |
|      --strategies STRESS_PULLBACK_DOJI,TF_TREND_SLTP                       |
|                                                                            |
|  CLI - Solo cache / elenco strategie / metadati:                           |
|    python dukascopy_backtest.py --cache-only --symbols XAUUSD \            |
|      --tfs M1,M5,M15,M30,H1,H4,D1                                          |
|    python dukascopy_backtest.py --list-strategies                          |
|    python dukascopy_backtest.py --describe-strategies                      |
|                                                                            |
+----------------------------------------------------------------------------+
| 6. STRATEGIE ESTERNE                                                       |
+----------------------------------------------------------------------------+
|  Ogni strategia e' un file .py in strategy/ con questo contratto:          |
|      NAME = "MIA_STRATEGIA"        # identificativo univoco                |
|      VERSION = 1                   # finisce nei report                    |
|      DESCRIPTION = "Una riga"      # mostrata in GUI                       |
|      REQUIRED_TFS = ["H1", "D1"]   # TF extra da precaricare               |
|      PARAMS = {                    # schema parametri per la GUI           |
|          "ema_fast": {"type": "int", "default": 20,                        |
|                        "min": 2, "max": 400, "label": "EMA veloce"},       |
|      }                                                                     |
|      def build_signals(ctx):                                               |
|          df = ctx.bars()             # TF principale, filtrato per date    |
|          h1 = ctx.bars("H1")         # TF extra dichiarato                 |
|          ema = ctx.ind.ema(df["Close"], ctx.params["ema_fast"])            |
|          return [{"dt": ..., "side": "BUY", "sl": ..., "tp": ...}]         |
|                                                                            |
|  Regola d'oro: "dt" e' la barra di INGRESSO, cioe' quella successiva       |
|  al setup (niente lookahead). Se sl/tp mancano, il motore usa il Low/High  |
|  della barra precedente e il tp_percent configurato.                       |
|                                                                            |
|  Indicatori ufficiali (ctx.ind):                                           |
|     +------------------------+---------------------------------------+     |
|     | Metodo                 | Descrizione                           |     |
|     +------------------------+---------------------------------------+     |
|     | ema(series, span)      | Media mobile esponenziale             |     |
|     | sma(series, n)         | Media mobile semplice                 |     |
|     | rsi(series, period)    | Relative Strength Index               |     |
|     | macd(series)           | Ritorna (macd, signal, hist)          |     |
|     | adx(h, l, c, period)   | Ritorna (plus_di, minus_di, adx)      |     |
|     | atr(h, l, c, period)   | Average True Range                    |     |
|     +------------------------+---------------------------------------+     |
|                                                                            |
|  Template: strategy/_template.py - Guida: strategy/GUIDA_SVILUPPO.md       |
|  I file che iniziano con "_" vengono ignorati dalla discovery.             |
|                                                                            |
+----------------------------------------------------------------------------+
| 7. PROP TRADING                                                            |
+----------------------------------------------------------------------------+
|  Limiti da GUI o CLI (vuoto o 0 = disattivo):                              |
|     +------------------------+---------------------------------------+     |
|     | Flag CLI               | Significato                           |     |
|     +------------------------+---------------------------------------+     |
|     | --prop-mode 1          | Attiva la modalita' Prop              |     |
|     | --prop-daily-dd 3      | Drawdown giornaliero max (%)          |     |
|     | --prop-max-dd 6        | Drawdown max/trailing (%)             |     |
|     | --prop-dd-trailing 1   | DD misurato dal picco equity          |     |
|     | --prop-consistency 25  | Giorno migliore <= 25% profitto tot   |     |
|     | --prop-target 10       | Stop positivo al target (%)           |     |
|     | --prop-max-floating 1  | Perdita flottante max (%)             |     |
|     +------------------------+---------------------------------------+     |
|  Capitale e leva: --initial-balance, --leverage (intero).                  |
|  La leva determina il margine richiesto per ogni posizione aperta.         |
|  Esiti nel report: PASS, BREACH, CONSISTENCY_FAIL, NO_TARGET, NO_BREACH.   |
|  Nota: in BAR la Prop vede l'equity al close delle barre;                  |
|  in TICK la vede a ogni tick (misura reale, piu' severa).                  |
|                                                                            |
+----------------------------------------------------------------------------+
| 8. ESECUZIONE TICK-BY-TICK                                                 |
+----------------------------------------------------------------------------+
|  Architettura ibrida: i segnali nascono sulle barre del TF scelto,         |
|  l'esecuzione scorre i tick RAW (colonne timestamp, askPrice, bidPrice).   |
|                                                                            |
|     BAR  :  [====]  [====]  [====]   valutazione a ogni candela            |
|     TICK :  ||||||  ||||||  ||||||   valutazione a ogni tick               |
|                                                                            |
|  - entry al primo tick della barra del segnale, spread reale               |
|  - SL/TP al tocco del bid (long) o dell'ask (short)                        |
|  - slippage in punti SOLO sull'entry (anche sui reversal)                  |
|  - commissione per lotto per lato (meta' open, meta' close)                |
|  - swap per lotto per notte, long/short separati, rollover 22:00           |
|  - RAW obbligatorio in TICK mode; la cache serve solo per i segnali        |
|  - diagnostica nel log: [TICK DIAG] con chunk, righe lette/valide,         |
|    tick processati e scarti per causa (invalid / range / non monotoni)     |
|                                                                            |
+----------------------------------------------------------------------------+
| 9. REPORT E ANALISI                                                        |
+----------------------------------------------------------------------------+
|  Report CSV singolo in reports/, nome:                                     |
|    single_ASSET_TF_STRATEGIA_BAR|TICK_SLP.._PARAMETRI_DA_A_timestamp.csv    |
|  Intestazione con righe "# chiave;valore" (metadati, parametri, stats,     |
|  versione e file della strategia, contatori tick) seguita dalla tabella:   |
|    ticket, signal_time, open_time, close_time, side, volume, entry,        |
|    exit, sl_final, tp_final, reason, outcome, source, duration_min,        |
|    swap, commission, pnl, max_dd_trade, balance_after                      |
|  Lettura in pandas ignorando i metadati:                                   |
|    pd.read_csv(path, sep=";", comment="#")                                 |
|  Il massivo scrive un riepilogo ordinato per profitto con colonne          |
|  prop, DD e costi. La GUI mostra le operazioni con colonna DD Max e        |
|  riepilogo Tot/Vol/Profitto/DD/Balance/Prop.                               |
|                                                                            |
+----------------------------------------------------------------------------+
| 10. STRUTTURA DEL PROGETTO                                                 |
+----------------------------------------------------------------------------+
|   dukascopy/                                                               |
|   |-- avvia_gui.bat               BATCH DI AVVIO DELLA GUI (doppio click)  |
|   |-- dukascopy_gui.py            interfaccia grafica                      |
|   |-- dukascopy_backtest.py       motore, CLI, report                      |
|   |-- dukascopy_cache.py          cache TF + lettore tick                  |
|   |-- README.md                   questo documento                         |
|   |-- .gitignore                  esclude dati, cache, report, venv        |
|   |-- strategy/                                                            |
|   |   |-- GUIDA_SVILUPPO.md       contratto e checklist sviluppatore       |
|   |   |-- _template.py            esempio commentato (ignorato)            |
|   |   |-- stress_pullback_doji.py                                          |
|   |   |-- listener_ema50.py                                                |
|   |   |-- trend_pullback_h1d1.py                                           |
|   |   |-- tf_trend_sltp.py                                                 |
|   |-- download/                   RAW tick (escluso da git)                |
|   |-- cache/                      Parquet per simbolo/TF (escluso)         |
|   |-- reports/                    CSV di output (escluso)                  |
|                                                                            |
+----------------------------------------------------------------------------+
| 11. REQUISITI, LIMITI E CONVENZIONI                                        |
+----------------------------------------------------------------------------+
|  Requisiti: Python 3.10+, pandas, numpy, pyarrow, customtkinter;           |
|  Node.js solo per il downloader dei tick.                                  |
|  Limiti noti del modello:                                                  |
|   - niente book/order queue: fill al tocco, nessun parziale                |
|   - slippage modellato (fisso), non osservabile dai dati                   |
|   - sui gap il fill avviene al primo tick disponibile oltre il livello     |
|   - swap conteggiato per notti solari al rollover, senza triple wedge      |
|  Convenzioni repo:                                                         |
|   - dati, cache e report NON vanno committati (.gitignore)                 |
|   - un commit piccolo e descrittivo prima di ogni modifica importante      |
|   - le strategie vivono solo in strategy/: il motore non ne contiene       |
|  Domande o problemi: apri una issue o contatta il manutentore del repo.    |
|                                                                            |
+----------------------------------------------------------------------------+
```