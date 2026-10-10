# Playbook hackathon BlackSwanQuants

Tutto quello che ti serve domani, in ordine di utilizzo. Leggi le sezioni 1 e 2
prima di iniziare, il resto consultalo al momento.

---

## 1. Le prime 20 domande da fare agli organizzatori

Appena ricevi la task, prima di scrivere una riga di codice, chiarisci:

1. **Qual è il deliverable esatto?** Notebook, repo, slide, PDF, presentazione orale?
2. **Quanto dura la presentazione?** 3 minuti e 10 minuti sono progetti diversi.
3. **I dati sono forniti o li reperisco io?** Se forniti: che formato, che frequenza?
4. **Si può usare internet / librerie esterne / AI?** (Chiedilo. Non assumere.)
5. **Si lavora in team o individualmente?**
6. **Come viene valutato?** Accuratezza, rigore, originalità, codice, comunicazione?

Se qualcuna non ha risposta, scegli tu e **scrivi l'assunzione nella prima slide**.
Dichiarare un'assunzione è un segno di maturità; scoprire a fine giornata di aver
risposto alla domanda sbagliata è fatale.

---

## 2. Tabella di marcia: 7 ore

La regola che vince gli hackathon: **devi avere un risultato completo, anche
brutto, a metà del tempo.** Poi lo migliori. Chi costruisce la cosa perfetta
pezzo per pezzo arriva a fine tempo con tre pezzi e zero risultati.

| Ora | Cosa fai | Output concreto |
|---|---|---|
| **0:00 - 0:30** | Leggi la task. Scrivi in **una frase** l'obiettivo e **come si misura il successo**. Nessun codice. | Una riga di testo in cima al notebook |
| **0:30 - 1:00** | Brainstorming con me: validiamo l'idea, cerchiamo i punti debole, scegliamo l'approccio **più semplice** che risponde. Definiamo MVP + 2 extra opzionali. | Lista: MVP, extra 1, extra 2 |
| **1:00 - 1:30** | Dati: carica, ispeziona, pulisci. Un grafico esplorativo. Sanity check (date, NaN, outlier, split azionari). | Un grafico + shape del dataset |
| **1:30 - 3:30** | Implementa la **baseline** e l'**MVP**. Pipeline end-to-end che produce il numero finale. | Primo risultato completo |
| **3:30 - 4:30** | **Validazione**: walk-forward, costi di transazione, sensitività ai parametri, benchmark. | Tabella metriche IS vs OOS |
| **4:30 - 5:30** | Extra, *solo se* l'MVP è chiuso e validato. Altrimenti: più validazione. | Miglioramento misurato |
| **5:30 - 6:30** | Report e slide. Grafici finali con `tearsheet()`. Scrivi i limiti. | 5 slide + 2 figure |
| **6:30 - 7:00** | Prova il pitch a voce **due volte**. Pulisci il repo. Commit. | Pitch cronometrato |

**Checkpoint duri:**
- A **3:30** devi avere un numero finale. Se non ce l'hai, taglia lo scope adesso.
- A **5:30** si chiude il codice. Qualunque cosa succeda, si passa alla comunicazione.

---

## 3. I sette errori che fanno bocciare un progetto quant

Questi sono esattamente i punti che un valutatore esperto cerca. Il toolkit `bsq`
ti protegge da quasi tutti, ma devi sapere perché.

### 1. Look-ahead bias (il più grave)
Usare informazione che al momento della decisione non avevi. Esempio tipico:
calcoli un segnale con il prezzo di chiusura di oggi e lo applichi al rendimento
di oggi.

> `run_backtest(..., lag=1)` lo previene: un peso calcolato al tempo *t* guadagna
> solo il rendimento di *t+1*. Lo smoke test contiene una verifica apposita: un
> segnale che "sbircia" produce Sharpe > 8, cioè assurdo. **Se il tuo Sharpe è
> sopra 3, sospetta un leak prima di festeggiare.**

### 2. Survivorship bias
Usare i costituenti *attuali* dell'S&P 500 per testare una strategia dal 2005:
stai testando solo le aziende che sono sopravvissute. I rendimenti risultano
gonfiati.

> Non è risolvibile con dati gratuiti. **Soluzione: dichiaralo.** "Uso i
> costituenti attuali, quindi il risultato ha un bias di sopravvivenza che
> sovrastima i rendimenti; la direzione del bias è nota e non inverte la
> conclusione." Questa frase vale più di dieci righe di codice.

### 3. Costi di transazione assenti
Una strategia che ribilancia ogni giorno con turnover 40x l'anno può avere
Sharpe 2 a costo zero e Sharpe negativo a 5 bps.

> `cost_bps=5` è il default. Mostra **sempre** gross e net. Se il risultato
> sopravvive a 10 bps, dillo esplicitamente: è un punto di forza.

### 4. Overfitting e data snooping
Hai provato 50 combinazioni di parametri e riporti la migliore. Quello Sharpe
non è una stima, è il massimo di 50 estrazioni.

> Usa `param_sweep` per vedere tutta la griglia, poi `deflated_sharpe(returns,
> n_trials=50)`. Se il Deflated Sharpe crolla, il risultato era selezione.
> **Dichiarare quante configurazioni hai provato ti fa guadagnare punti**, non
> perdere.

### 5. Niente benchmark
"La mia strategia fa +12% annuo." Rispetto a cosa? Se l'S&P ha fatto +13% con
meno rischio, hai costruito un modo complicato di perdere soldi.

> `buy_and_hold(prices)` e passalo a `print_report(..., benchmark=...)`.

### 6. Annualizzazione sbagliata
252 per dati giornalieri, 52 settimanali, 12 mensili, 1638 per barre orarie.
Sbagliare questo numero cambia lo Sharpe di un fattore 3 ed è l'errore che fa
dire "questo non sa cosa sta facendo".

> `periods_per_year("1h")` te lo dà. Passa `periods=` a tutte le metriche.

### 7. Sharpe senza incertezza
Uno Sharpe di 0.8 su 2 anni di dati e uno su 20 anni non sono la stessa
affermazione.

> `block_bootstrap_sharpe(returns)` ti dà l'intervallo di confidenza al 90%.
> Se include lo zero, **non puoi dire che la strategia funziona**. Dillo tu prima
> che lo dicano loro: è la differenza tra uno studente e un ricercatore.

**Bonus — NaN e forward fill.** `ffill()` su un prezzo mancante inventa un dato
e crea rendimenti zero falsi. Preferisci eliminare la riga o la colonna, e
dichiara quante osservazioni hai perso.

---

## 4. La struttura del pitch (5 slide)

Funziona per qualunque task. Il contenuto cambia, l'ossatura no.

| # | Slide | Contenuto |
|---|---|---|
| 1 | **La domanda** | Cosa ho cercato di capire e perché conta. Le assunzioni che ho fatto. |
| 2 | **Dati e metodo** | Universo, periodo, frequenza. Il metodo in 3 righe. Niente formule se non servono. |
| 3 | **Risultato** | UN grafico (`tearsheet`) + la tabella metriche. Il numero chiave in grande. |
| 4 | **Perché ci credo** | Walk-forward IS vs OOS, costi, sensitività, Deflated Sharpe, intervallo di confidenza. |
| 5 | **Limiti e prossimi passi** | Cosa non ho testato, dove il modello si rompe, cosa farei con una settimana. |

La slide 4 è quella che ti fa prendere. Quasi nessuno la fa.
La slide 5 ti protegge: se dici tu i limiti, la domanda difficile non arriva.

**Apertura del pitch** (30 secondi, provala a voce):
> "Ho studiato *[domanda]*. L'approccio è *[metodo in una frase]*. Il risultato
> principale è *[numero]*, out-of-sample, al netto di *[costi]* bps di costi.
> Ho validato con walk-forward su *N* fold e dichiarato *K* configurazioni
> testate, quindi il Deflated Sharpe è *[valore]*. Il limite principale è *[X]*."

Se dici questa frase con i numeri giusti, hai già vinto la maggior parte del
confronto.

---

## 5. Frasi vere che pesano

Usale **solo** se hai fatto davvero la cosa — il toolkit te le rende tutte
disponibili in una riga.

- "Il peso calcolato a *t* guadagna il rendimento di *t+1*, quindi non c'è look-ahead."
- "Lo Sharpe in-sample è 1.4, out-of-sample 0.6: riporto il secondo."
- "Ho testato 24 configurazioni; il Deflated Sharpe tiene conto della selezione."
- "L'intervallo di confidenza bootstrap dello Sharpe è [0.2, 1.1], quindi non
  posso escludere che l'edge sia nullo."
- "Ho usato purged k-fold con embargo perché le label si sovrappongono nel tempo
  e un k-fold normale avrebbe fatto leak."
- "Il risultato sopravvive fino a 12 bps di costo; oltre, l'edge scompare."
- "Uso i costituenti attuali dell'indice, quindi c'è survivorship bias: la
  direzione è nota e sovrastima i rendimenti."

---

## 6. Setup: cosa c'è già pronto

**Ambiente**: Python 3.12.10 in `.venv`. Attivalo così:

```bash
cd "D:\python for finance\bsq-hackathon"; .\.venv\Scripts\Activate.ps1
```

Oppure usa direttamente l'interprete senza attivare nulla:
`.\.venv\Scripts\python.exe script.py`

**Librerie installate e verificate**: numpy, pandas 2.3.3, scipy, matplotlib,
seaborn, statsmodels, scikit-learn, yfinance, arch (GARCH), hmmlearn (HMM),
ruptures (change point), linearmodels (Fama-MacBeth, panel), PyPortfolioOpt,
cvxpy, xgboost, optuna, ta, hurst, quantstats, torch (CPU), pandas-datareader,
networkx, vaderSentiment, jupyterlab.

**Due avvertenze dall'installazione di stanotte:**
- **LightGBM non è installabile** su questa macchina: Smart App Control di
  Windows blocca la sua DLL non firmata. Usa `xgboost` o
  `sklearn.ensemble.HistGradientBoostingClassifier/Regressor` (praticamente
  identico a LightGBM come algoritmo e velocità). Entrambi testati e funzionanti.
- Per lo stesso motivo **non usare `uv python install`** per scaricare altri
  Python: vengono bloccati. Se domani serve un pacchetto, installalo nel venv
  esistente con:
  ```bash
  uv pip install --python "D:\python for finance\bsq-hackathon\.venv\Scripts\python.exe" NOME_PACCHETTO
  ```
  Se un pacchetto fallisce per "Microsoft Visual C++ 14.0 required", significa che
  non ha wheel precompilate: cerca un'alternativa invece di installare il
  compilatore (ci vorrebbero 40 minuti).

**Dati già in cache** (`data/raw/*.parquet`, nessuna rete necessaria domani):
ETF, indici, settori, fattori, FX, crypto, futures, costituenti S&P 500 e
Nasdaq-100 con OHLCV giornaliero dal 2005, barre orarie degli ultimi 2 anni,
barre a 5 minuti degli ultimi 55 giorni, e circa 28 serie macro FRED.

Controlla cosa c'è con:
```python
from bsq import cache_status
print(cache_status())
```

**Verifica che tutto funzioni** (30 secondi, fallo appena accendi il PC):
```bash
.\.venv\Scripts\python.exe scripts\smoke_test.py
```
Deve stampare `ALL CHECKS PASSED`.

---

## 7. Il toolkit `bsq` in una pagina

```python
from bsq import *

# --- dati -------------------------------------------------------------
prices  = load_prices(["SPY","QQQ","TLT"], start="2010-01-01")  # dalla cache
rets    = to_returns(prices)
macro   = load_macro(["DGS10","VIXCLS"])
members = universe("sp500")
print(cache_status())

# --- costruisci pesi --------------------------------------------------
w = equal_weight(prices)
mom = prices.pct_change(120)
w = cross_sectional_weights(mom, n_long=10, n_short=10)   # long/short neutrale
w = zscore_weights(mom)                                   # pesi continui

# --- backtest ---------------------------------------------------------
res = run_backtest(w, prices=prices, cost_bps=5, lag=1,
                   rebalance="ME", vol_target=0.10)
print(res)                       # riga riassuntiva
print(res.summary())             # tutte le metriche
bench = buy_and_hold(prices[["SPY"]])
print_report(res, "Momentum", benchmark=bench, n_trials=24)

# --- validazione (la parte che conta) ---------------------------------
def build(window=None, lookback=120, n_long=10):
    px = prices.loc[window] if window is not None else prices
    s  = px.pct_change(lookback)
    return run_backtest(cross_sectional_weights(s, n_long, n_long),
                        prices=px, cost_bps=5)

sweep = param_sweep(lambda lookback, n_long: build(None, lookback, n_long),
                    {"lookback":[20,60,120,250], "n_long":[5,10,20]})
wf = walk_forward_optimize(build,
                           {"lookback":[20,60,120,250], "n_long":[5,10,20]},
                           prices.index, n_splits=5)
validation_report(wf)
print(block_bootstrap_sharpe(wf["oos_returns"]))
print("p-value:", sharpe_pvalue(wf["oos_returns"]))
print("DSR:", deflated_sharpe(wf["oos_returns"], n_trials=wf["n_trials"]))

# --- figure e tabelle -------------------------------------------------
tearsheet(res, title="Momentum", benchmark=bench, save="momentum")
oos = returns_to_oos_result(wf)
tearsheet(oos, title="Momentum - out of sample", save="momentum_oos")
save_table(format_table(print_report(res, "Momentum")), "metriche")
```

Tutte le figure vanno in `outputs/figures/`, le tabelle in `outputs/tables/`.

---

## 8. Se qualcosa si rompe

| Sintomo | Causa probabile | Rimedio |
|---|---|---|
| `FileNotFoundError: No cached data` | cache vuota per quel campo/intervallo | `python scripts/download_data.py` o passa `field="close"` |
| Sharpe > 3 | look-ahead bias | controlla che il segnale non usi dati futuri; verifica `lag=1` |
| `ValueError: weights and returns do not overlap` | indici o colonne diversi | `prices, w = align(prices, w)` |
| grafici non appaiono nel notebook | backend | `%matplotlib inline` nella prima cella |
| `resample("M")` dà errore | pandas 2.x | usa `"ME"` (month end), `"QE"`, `"YE"` |
| pacchetto non installabile | serve compilatore C++ | cerca un'alternativa, non installare MSVC |
| tutto lento | stai ciclando sulle righe | usa operazioni vettoriali su tutto il DataFrame |

---

## 9. Promemoria finale

1. **Un risultato completo a metà tempo.** Non negoziabile.
2. **Il benchmark prima della strategia.** Senza confronto non esiste risultato.
3. **Out-of-sample o niente.** L'in-sample serve solo come slide del "prima".
4. **Dichiara tutto**: assunzioni, numero di configurazioni, bias, limiti.
5. **Il 50% del voto è comunicazione.** Prova il pitch a voce, cronometrato.
6. Meglio una cosa semplice, validata e spiegata bene che tre cose fragili.
