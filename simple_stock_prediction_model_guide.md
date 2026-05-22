# Building a Simple Stock Price Prediction Model

This guide explains how to build a simple stock prediction model using Python. The goal is educational: you will learn how to collect stock data, prepare it, train a basic machine learning model, evaluate it, and understand its limitations.

> **Important note:** Stock prediction is uncertain. This model is not financial advice and should not be used alone for real trading decisions.

---

## 1. What Are We Trying to Predict?

A stock prediction model tries to estimate a future value based on past data.

For a simple beginner project, we can predict:

```text
Tomorrow's closing price
```

using recent information such as:

- Previous closing prices
- Moving averages
- Daily returns
- Trading volume

Example:

```text
Input:
- Today's close
- Yesterday's close
- 5-day moving average
- 10-day moving average
- Volume

Output:
- Tomorrow's close
```

---

## 2. Tools We Need

Install the required Python libraries:

```bash
pip install pandas numpy yfinance scikit-learn matplotlib
```

Libraries used:

| Library | Purpose |
|---|---|
| `pandas` | Work with tabular data |
| `numpy` | Numerical calculations |
| `yfinance` | Download stock price data |
| `scikit-learn` | Build machine learning models |
| `matplotlib` | Plot results |

---

## 3. Basic Project Structure

Recommended folder structure:

```text
stock_prediction_project/
│
├── stock_prediction.py
├── requirements.txt
└── README.md
```

Example `requirements.txt`:

```text
pandas
numpy
yfinance
scikit-learn
matplotlib
```

---

## 4. Step-by-Step Code

Create a file named:

```text
stock_prediction.py
```

and add the following code.

```python
import yfinance as yf
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt

from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error
```

---

## 5. Download Stock Data

We will download historical stock data using Yahoo Finance.

```python
ticker = "AAPL"

data = yf.download(ticker, start="2018-01-01", end="2025-01-01")

print(data.head())
```

The dataset usually contains:

| Column | Meaning |
|---|---|
| `Open` | Price at market open |
| `High` | Highest price of the day |
| `Low` | Lowest price of the day |
| `Close` | Closing price |
| `Adj Close` | Adjusted closing price |
| `Volume` | Number of shares traded |

For this simple model, we mainly use the closing price.

---

## 6. Create Features

Machine learning models need input features.

We will create:

- Daily return
- 5-day moving average
- 10-day moving average
- Previous day's close

```python
data["Return"] = data["Close"].pct_change()
data["MA_5"] = data["Close"].rolling(window=5).mean()
data["MA_10"] = data["Close"].rolling(window=10).mean()
data["Previous_Close"] = data["Close"].shift(1)
```

### What These Features Mean

#### Daily Return

```text
Return = (Today Close - Yesterday Close) / Yesterday Close
```

This shows how much the stock moved in one day.

#### Moving Average

A moving average smooths price movement.

Example:

```text
5-day moving average = average closing price of the last 5 days
```

Moving averages help the model understand recent trends.

---

## 7. Create the Target Variable

The target is what we want to predict.

Here, we predict tomorrow's closing price.

```python
data["Target"] = data["Close"].shift(-1)
```

This moves the closing price one row upward, so today's row contains tomorrow's close as the target.

Example:

| Date | Close | Target |
|---|---:|---:|
| Monday | 100 | 102 |
| Tuesday | 102 | 101 |
| Wednesday | 101 | 105 |

---

## 8. Clean the Data

Feature engineering creates missing values at the beginning and end of the dataset.

Remove rows with missing values:

```python
data = data.dropna()
```

---

## 9. Select Inputs and Output

```python
features = ["Close", "Return", "MA_5", "MA_10", "Previous_Close"]

X = data[features]
y = data["Target"]
```

`X` contains the input variables.

`y` contains the value we want to predict.

---

## 10. Split Data into Training and Testing Sets

For stock data, do **not** randomly shuffle the data.

Why?

Because time order matters. We train on the past and test on the future.

```python
split_index = int(len(data) * 0.8)

X_train = X.iloc[:split_index]
X_test = X.iloc[split_index:]

y_train = y.iloc[:split_index]
y_test = y.iloc[split_index:]
```

This uses:

```text
80% older data for training
20% newer data for testing
```

---

## 11. Train a Simple Model

We will use Linear Regression.

```python
model = LinearRegression()
model.fit(X_train, y_train)
```

Linear Regression tries to learn a relationship like:

```text
Predicted Price = a1 * Close + a2 * Return + a3 * MA_5 + ...
```

It is simple, fast, and easy to understand.

---

## 12. Make Predictions

```python
predictions = model.predict(X_test)
```

---

## 13. Evaluate the Model

Use common error metrics.

```python
mae = mean_absolute_error(y_test, predictions)
rmse = np.sqrt(mean_squared_error(y_test, predictions))

print("Mean Absolute Error:", mae)
print("Root Mean Squared Error:", rmse)
```

### Mean Absolute Error

MAE tells us the average absolute prediction error.

Example:

```text
MAE = 2.5
```

means the model is off by about `$2.50` on average.

### Root Mean Squared Error

RMSE penalizes large errors more heavily.

A lower RMSE is better.

---

## 14. Plot Actual vs Predicted Prices

```python
plt.figure(figsize=(12, 6))
plt.plot(y_test.index, y_test.values, label="Actual Price")
plt.plot(y_test.index, predictions, label="Predicted Price")
plt.title(f"{ticker} Actual vs Predicted Closing Price")
plt.xlabel("Date")
plt.ylabel("Price")
plt.legend()
plt.show()
```

This helps you visually compare model predictions with real prices.

---

## 15. Full Code

```python
import yfinance as yf
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt

from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error

# 1. Download data
ticker = "AAPL"
data = yf.download(ticker, start="2018-01-01", end="2025-01-01")

# 2. Create features
data["Return"] = data["Close"].pct_change()
data["MA_5"] = data["Close"].rolling(window=5).mean()
data["MA_10"] = data["Close"].rolling(window=10).mean()
data["Previous_Close"] = data["Close"].shift(1)

# 3. Create target: tomorrow's close
data["Target"] = data["Close"].shift(-1)

# 4. Remove missing values
data = data.dropna()

# 5. Select features and target
features = ["Close", "Return", "MA_5", "MA_10", "Previous_Close"]

X = data[features]
y = data["Target"]

# 6. Split data by time
split_index = int(len(data) * 0.8)

X_train = X.iloc[:split_index]
X_test = X.iloc[split_index:]

y_train = y.iloc[:split_index]
y_test = y.iloc[split_index:]

# 7. Train model
model = LinearRegression()
model.fit(X_train, y_train)

# 8. Predict
predictions = model.predict(X_test)

# 9. Evaluate
mae = mean_absolute_error(y_test, predictions)
rmse = np.sqrt(mean_squared_error(y_test, predictions))

print("Mean Absolute Error:", mae)
print("Root Mean Squared Error:", rmse)

# 10. Plot results
plt.figure(figsize=(12, 6))
plt.plot(y_test.index, y_test.values, label="Actual Price")
plt.plot(y_test.index, predictions, label="Predicted Price")
plt.title(f"{ticker} Actual vs Predicted Closing Price")
plt.xlabel("Date")
plt.ylabel("Price")
plt.legend()
plt.show()
```

---

## 16. Improving the Model

The model above is intentionally simple. You can improve it by adding better features.

Possible improvements:

### Add More Technical Indicators

Examples:

- RSI
- MACD
- Bollinger Bands
- Exponential moving averages
- Volatility

### Predict Direction Instead of Price

Instead of predicting exact price, predict whether the stock goes up or down.

Example target:

```text
1 = tomorrow's price is higher
0 = tomorrow's price is lower
```

This becomes a classification problem.

### Try Other Models

You can test:

- Random Forest
- Gradient Boosting
- XGBoost
- LSTM neural networks
- Prophet
- ARIMA

For beginners, try Random Forest after Linear Regression.

---

## 17. Common Mistakes to Avoid

### 1. Randomly Shuffling Time-Series Data

Do not use random train-test split for stock prices.

Bad:

```python
train_test_split(X, y, shuffle=True)
```

Good:

```python
train on older data
test on newer data
```

---

### 2. Using Future Data Accidentally

This is called data leakage.

Example mistake:

```python
data["Tomorrow_Return"] = data["Return"].shift(-1)
```

Using future information as an input will make the model look better than it really is.

---

### 3. Only Checking Accuracy Visually

Always use numerical metrics such as:

- MAE
- RMSE
- Directional accuracy

---

### 4. Assuming Good Backtest Means Future Profit

Markets change. A model that worked in the past may fail in the future.

---

## 18. Optional: Predict Up or Down

Sometimes predicting direction is more useful than predicting exact price.

```python
data["Direction"] = np.where(data["Target"] > data["Close"], 1, 0)
```

Then use a classification model:

```python
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score

X = data[features]
y = data["Direction"]

split_index = int(len(data) * 0.8)

X_train = X.iloc[:split_index]
X_test = X.iloc[split_index:]

y_train = y.iloc[:split_index]
y_test = y.iloc[split_index:]

clf = RandomForestClassifier(n_estimators=100, random_state=42)
clf.fit(X_train, y_train)

direction_predictions = clf.predict(X_test)

accuracy = accuracy_score(y_test, direction_predictions)

print("Directional Accuracy:", accuracy)
```

---

## 19. Key Takeaways

- Stock prediction is a time-series problem.
- Always train on past data and test on future data.
- Start with a simple model before using complex models.
- Feature engineering matters a lot.
- Avoid data leakage.
- Evaluation should include both plots and metrics.
- A prediction model is not automatically a profitable trading strategy.

---

## 20. Next Steps

After building this simple model, try:

1. Testing different stocks.
2. Adding more technical indicators.
3. Predicting returns instead of prices.
4. Predicting direction instead of price.
5. Comparing multiple models.
6. Creating a simple backtesting system.

---

## Disclaimer

This project is for learning purposes only. Financial markets are risky and unpredictable. Do not use this model as the sole basis for investment or trading decisions.
