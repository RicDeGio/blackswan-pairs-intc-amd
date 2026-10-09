# Cheatsheet - pandas e finanza quantitativa

Pensato per essere tenuto aperto accanto al notebook. Ogni blocco è copiabile e
funziona con le versioni installate (pandas 2.3.3, numpy 2.5).

---

## 0. Avviare l'ambiente

```bash
cd "D:\python for finance\bsq-hackathon"; .\.venv\Scripts\Activate.ps1
```

```bash
jupyter lab
```

Prima cella di ogni notebook:

```python
%matplotlib inline
import sys; sys.path.insert(0, r"D:\python for finance\bsq-hackathon")
import numpy as np, pandas as pd
import matplotlib.pyplot as plt
from bsq import *
set_style()
pd.set_option("display.max_columns", 50, "display.width", 200)
```

---

## 1. La regola d'oro: niente cicli `for` sui dati

Il 90% degli errori e della lentezza viene da qui. Pandas lavora su interi
array in una volta.

```python
# NO - lento e pieno di bug
for i in range(len(df)):
    df.loc[i, "ret"] = df.loc[i, "close"] / df.loc[i-1, "close"] - 1

# SI - una riga, istantaneo
df["ret"] = df["close"].pct_change()
```

Se ti serve "il valore di ieri", non usare un indice: usa `.shift(1)`.

---

## 2. Selezionare e tagliare

```python
df["SPY"]                      # una colonna -> Series
df[["SPY","QQQ"]]              # più colonne -> DataFrame
df.loc["2020-03-01":"2020-04-01"]        # intervallo di date (estremi inclusi)
df.loc["2020"]                            # tutto il 2020
df.iloc[0]                                # prima riga per posizione
df.iloc[-1]                               # ultima riga
df.loc[df["SPY"] > 400]                   # filtro per condizione
df.loc[:, df.notna().sum() > 1000]        # solo colonne con dati sufficienti
```

Attenzione: `df.loc` usa le **etichette**, `df.iloc` le **posizioni**.

---

## 3. Le sei operazioni che userai sempre

```python
r = px.pct_change()                 # rendimenti semplici
lr = np.log(px).diff()              # rendimenti logaritmici

px.shift(1)                         # valore del periodo precedente (anti look-ahead!)
r.rolling(20).mean()                # media mobile a 20 periodi
r.rolling(20).std()                 # volatilità mobile
r.expanding().mean()                # media da inizio campione a oggi

r.rank(axis=1)                      # classifica CROSS-SEZIONALE (fra asset, stessa data)
r.rank()                            # classifica nel tempo (raramente quello che vuoi)
```

**`axis=1` = lungo le colonne (fra asset, a parità di data).**
**`axis=0` = lungo le righe (nel tempo, a parità di asset).**
Confondere i due è l'errore numero uno nel lavoro cross-sezionale.

---

## 4. Cambiare frequenza

```python
mensili = (1 + r).resample("ME").prod() - 1     # rendimenti mensili composti
px_sett = px.resample("W").last()               # ultimo prezzo della settimana
vol_mens = r.resample("ME").std()
```

Alias di periodo in pandas 2.x: `"D"` giorno, `"W"` settimana, `"ME"` fine mese,
`"QE"` fine trimestre, `"YE"` fine anno, `"h"` ora.
**`"M"` e `"A"` sono stati rimossi: usa `"ME"` e `"YE"`.**

---

## 5. Idiomi quant pronti all'uso

```python
# momentum a 12 mesi, salta l'ultimo mese (standard in letteratura)
mom = px.shift(21) / px.shift(252) - 1

# z-score cross-sezionale (quanto un asset è estremo rispetto agli altri, oggi)
z = (sig.sub(sig.mean(axis=1), axis=0)).div(sig.std(axis=1), axis=0)

# volatilità annualizzata mobile
vol = r.rolling(60).std() * np.sqrt(252)

# inverse volatility weighting (risk parity ingenuo)
inv = 1 / r.rolling(60).std()
w = inv.div(inv.sum(axis=1), axis=0)

# correlazione mobile fra due serie
corr = r["SPY"].rolling(120).corr(r["TLT"])

# z-score temporale (per mean reversion su un singolo asset)
zt = (px - px.rolling(60).mean()) / px.rolling(60).std()

# winsorize: taglia gli outlier al 1° e 99° percentile (per riga)
lo = sig.quantile(0.01, axis=1); hi = sig.quantile(0.99, axis=1)
sig_w = sig.clip(lo, hi, axis=0)

# distanza dal massimo storico
dd = px / px.cummax() - 1

# spread di una coppia e suo z-score (pairs trading)
spread = np.log(px["A"]) - beta * np.log(px["B"])
zs = (spread - spread.rolling(60).mean()) / spread.rolling(60).std()
```

---

## 6. NaN: gestirli senza inventare dati

```python
df.isna().sum()                    # quanti mancanti per colonna
df.notna().sum()                   # quanti presenti
df.dropna(how="all")               # elimina righe tutte vuote
df.dropna(axis=1, thresh=1000)     # elimina colonne con meno di 1000 dati
df.loc[:, df.notna().mean() > 0.9] # tieni colonne piene almeno al 90%
```

**Non usare `ffill()` sui prezzi senza pensarci**: riempie un buco con il
prezzo di ieri, generando un rendimento zero falso e sottostimando la
volatilità. Se lo fai, dichiaralo.

---

## 7. Regressioni e test statistici

```python
import statsmodels.api as sm

X = sm.add_constant(fattori)                    # aggiunge l'intercetta
m = sm.OLS(y, X, missing="drop").fit()
print(m.summary())
print(m.params, m.tvalues, m.rsquared)

# errori standard robusti a eteroschedasticità e autocorrelazione
# OBBLIGATORIO su serie finanziarie, altrimenti i t-stat sono gonfiati
m_nw = sm.OLS(y, X, missing="drop").fit(cov_type="HAC", cov_kwds={"maxlags": 5})

# stazionarietà: p-value < 0.05 => la serie è stazionaria
from statsmodels.tsa.stattools import adfuller, coint, grangercausalitytests
print(adfuller(serie.dropna())[1])

# cointegrazione (per pairs trading): p-value < 0.05 => cointegrate
print(coint(px["A"].dropna(), px["B"].dropna())[1])

# causalità di Granger (loro la usano nei progetti NASDAQ)
grangercausalitytests(df[["y","x"]].dropna(), maxlag=5)
```

---

## 8. GARCH, regimi, change point

```python
# --- volatilità: GARCH(1,1) ---
from arch import arch_model
am = arch_model(r["SPY"].dropna() * 100, vol="GARCH", p=1, q=1, dist="t")
fit = am.fit(disp="off")
print(fit.summary())
vol_prev = fit.forecast(horizon=5).variance ** 0.5

# --- regimi di mercato: Markov switching (statsmodels, molto solido) ---
from statsmodels.tsa.regime_switching.markov_regression import MarkovRegression
ms = MarkovRegression(r["SPY"].dropna(), k_regimes=2, switching_variance=True).fit()
prob_regime = ms.smoothed_marginal_probabilities   # probabilità per regime

# --- regimi: HMM gaussiano ---
from hmmlearn.hmm import GaussianHMM
X = r[["SPY"]].dropna().to_numpy()
hmm = GaussianHMM(n_components=3, covariance_type="full", n_iter=200).fit(X)
stati = hmm.predict(X)

# --- change point detection ---
import ruptures as rpt
bkps = rpt.Pelt(model="rbf").fit(r["SPY"].dropna().to_numpy()).predict(pen=10)

# --- esponente di Hurst (<0.5 mean reverting, >0.5 trending) ---
from hurst import compute_Hc
H, c, data = compute_Hc(px["SPY"].dropna().to_numpy(), kind="price")
```

---

## 9. Machine learning senza farsi male

```python
from sklearn.ensemble import HistGradientBoostingClassifier   # LightGBM non è disponibile
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
import xgboost as xgb

# MAI train_test_split casuale su serie temporali: fa leak del futuro.
# Usa gli split cronologici del toolkit:
for train_idx, test_idx in walk_forward_splits(X.index, n_splits=5):
    Xtr, ytr = X.loc[train_idx], y.loc[train_idx]
    Xte, yte = X.loc[test_idx],  y.loc[test_idx]
    model = make_pipeline(StandardScaler(), HistGradientBoostingClassifier())
    model.fit(Xtr, ytr)
    print(model.score(Xte, yte))

# se le label guardano avanti di h periodi, servono purging ed embargo:
for train_idx, test_idx in purged_kfold_splits(X.index, n_splits=5,
                                               embargo=0.01, label_horizon=5):
    ...
```

Due regole: **lo scaler si adatta solo sul train** (la pipeline lo fa per te), e
**l'accuratezza non è il tuo obiettivo** — convertila in una strategia e guarda
lo Sharpe netto.

---

## 10. Ottimizzazione di portafoglio

```python
from pypfopt import EfficientFrontier, risk_models, expected_returns

mu = expected_returns.mean_historical_return(px)
S  = risk_models.CovarianceShrinkage(px).ledoit_wolf()   # shrinkage: più stabile
ef = EfficientFrontier(mu, S, weight_bounds=(0, 0.2))    # max 20% per titolo
ef.max_sharpe()
pesi = pd.Series(ef.clean_weights())
```

La matrice di covarianza campionaria su 500 titoli è instabile: usa sempre
**Ledoit-Wolf shrinkage** e dichiaralo. È un dettaglio che un valutatore nota.

---

## 11. Grafici

```python
fig, ax = plt.subplots(figsize=(10, 4))
ax.plot(serie.index, serie.to_numpy(), lw=1.8)
ax.set_title("Titolo"); ax.set_ylabel("Etichetta")
save_fig(fig, "nome_file")

# oppure, già impaginati:
tearsheet(res, title="Strategia", benchmark=bench, save="strategia")
plot_equity({"Strategia": res, "Benchmark": bench})
plot_param_sensitivity(sweep, "lookback")
```

Regole della casa: mai due assi y sullo stesso grafico, mai colormap arcobaleno,
sempre una legenda se ci sono due o più serie.

---

## 12. Leggere un errore Python

| Messaggio | Significato | Cosa guardare |
|---|---|---|
| `KeyError: 'XYZ'` | colonna o etichetta inesistente | `df.columns` |
| `ValueError: shapes not aligned` | dimensioni incompatibili | `a.shape`, `b.shape` |
| `IndexError: single positional indexer out of bounds` | `iloc` fuori range | `len(df)` |
| `SettingWithCopyWarning` | stai scrivendo su una copia | usa `df.loc[riga, col] = x` |
| `TypeError: unsupported operand` | stai sommando testo e numeri | `df.dtypes` |
| `NaN` dappertutto nel risultato | indici non allineati | `a.index.equals(b.index)`, poi `align()` |
| `ImportError: DLL load failed ... criterio di controllo` | Smart App Control blocca la libreria | usa un'alternativa |

Debug rapido: `df.shape`, `df.head()`, `df.dtypes`, `df.index[[0,-1]]`,
`df.describe()`. In quest'ordine, quasi sempre basta.

---

## 13. Le dieci righe che salvano la giornata

```python
print(cache_status())                      # cosa ho in cache
print(available_tickers()[:50])            # quali ticker
px = load_prices(["SPY","QQQ"], start="2010-01-01")
print(px.shape, px.index[0], px.index[-1]) # controlla sempre le date
print(px.isna().sum())                     # e i buchi
res = run_backtest(w, prices=px, cost_bps=5)
print(res)                                 # Sharpe, CAGR, drawdown, turnover
print_report(res, "Mia strategia", benchmark=buy_and_hold(px[["SPY"]]))
print(block_bootstrap_sharpe(res.returns)) # lo Sharpe è distinguibile da zero?
tearsheet(res, title="Mia strategia", save="finale")
```
