# Building a Simple House Price Prediction Model

This guide explains how to build a simple machine learning project that predicts house prices using Python. It is designed for beginners and follows a clear step-by-step structure.

The goal is to predict a house price based on basic features such as:

- Number of bedrooms
- Number of bathrooms
- House size
- Age of the house

> **Note:** This project is for learning purposes. Real estate prices depend on many complex factors, so this simple model should not be used for real financial decisions.

---

## 1. Project Idea

A house price prediction model estimates the selling price of a house using historical housing data.

Example:

```text
Input:
- House size: 1800 square feet
- Bedrooms: 3
- Bathrooms: 2
- House age: 10 years

Output:
- Predicted price: $350,000
```

This is a **regression problem** because we are predicting a continuous number.

---

## 2. What You Will Learn

By building this project, you will learn how to:

- Load a dataset
- Explore data
- Clean missing values
- Select useful features
- Train a machine learning model
- Evaluate model performance
- Make predictions on new data

---

## 3. Tools Required

Install the required Python libraries:

```bash
pip install pandas numpy scikit-learn matplotlib
```

Libraries used:

| Library | Purpose |
|---|---|
| `pandas` | Work with datasets |
| `numpy` | Numerical operations |
| `scikit-learn` | Build and evaluate ML models |
| `matplotlib` | Create plots |

---

## 4. Project Folder Structure

Create a folder like this:

```text
house_price_prediction/
│
├── house_price_prediction.py
├── housing.csv
├── requirements.txt
└── README.md
```

Example `requirements.txt`:

```text
pandas
numpy
scikit-learn
matplotlib
```

---

## 5. Example Dataset

For this beginner project, we can create a small sample dataset manually.

Create a file named:

```text
housing.csv
```

Add this data:

```csv
size_sqft,bedrooms,bathrooms,age,price
1200,2,1,15,220000
1500,3,2,10,280000
1800,3,2,8,340000
2400,4,3,5,450000
3000,4,3,3,560000
1100,2,1,20,200000
1700,3,2,12,315000
2200,4,2,7,410000
2800,4,3,4,530000
3500,5,4,2,650000
```

In a real project, you would use a larger dataset.

---

## 6. Import Required Libraries

Create a Python file named:

```text
house_price_prediction.py
```

Add the following code:

```python
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt

from sklearn.model_selection import train_test_split
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
```

---

## 7. Load the Dataset

```python
data = pd.read_csv("housing.csv")

print(data.head())
```

This reads the CSV file into a pandas DataFrame.

Example output:

```text
   size_sqft  bedrooms  bathrooms  age   price
0       1200         2          1   15  220000
1       1500         3          2   10  280000
2       1800         3          2    8  340000
```

---

## 8. Explore the Dataset

Check the basic information:

```python
print(data.info())
print(data.describe())
```

This helps you understand:

- Number of rows
- Number of columns
- Missing values
- Average price
- Minimum and maximum values

---

## 9. Check for Missing Values

```python
print(data.isnull().sum())
```

If there are missing values, you can remove them:

```python
data = data.dropna()
```

For larger real-world datasets, you may choose to fill missing values instead.

Example:

```python
data["bedrooms"] = data["bedrooms"].fillna(data["bedrooms"].median())
```

---

## 10. Select Features and Target

Features are the input values.

Target is the value we want to predict.

```python
X = data[["size_sqft", "bedrooms", "bathrooms", "age"]]
y = data["price"]
```

Here:

```text
X = house information
y = house price
```

---

## 11. Split the Dataset

Split the data into training and testing sets.

```python
X_train, X_test, y_train, y_test = train_test_split(
    X,
    y,
    test_size=0.2,
    random_state=42
)
```

This means:

```text
80% data = training
20% data = testing
```

The model learns from the training data and is evaluated on the testing data.

---

## 12. Train the Model

We will use Linear Regression.

```python
model = LinearRegression()
model.fit(X_train, y_train)
```

Linear Regression tries to find a relationship between house features and price.

Example relationship:

```text
Price = a * size + b * bedrooms + c * bathrooms + d * age + constant
```

---

## 13. Make Predictions

```python
predictions = model.predict(X_test)

print(predictions)
```

The model now predicts prices for houses it has not seen during training.

---

## 14. Evaluate the Model

Use these metrics:

```python
mae = mean_absolute_error(y_test, predictions)
rmse = np.sqrt(mean_squared_error(y_test, predictions))
r2 = r2_score(y_test, predictions)

print("Mean Absolute Error:", mae)
print("Root Mean Squared Error:", rmse)
print("R2 Score:", r2)
```

### Mean Absolute Error

MAE tells us the average error in dollars.

Example:

```text
MAE = 15000
```

means the model is off by about `$15,000` on average.

### Root Mean Squared Error

RMSE gives higher penalty to large errors.

Lower RMSE is better.

### R2 Score

R2 shows how well the model explains the variation in house prices.

```text
R2 close to 1 = better model
R2 close to 0 = weak model
```

---

## 15. Compare Actual vs Predicted Prices

```python
results = pd.DataFrame({
    "Actual Price": y_test,
    "Predicted Price": predictions
})

print(results)
```

This helps you see how close the predictions are.

---

## 16. Plot Actual vs Predicted Prices

```python
plt.figure(figsize=(8, 5))
plt.scatter(y_test, predictions)
plt.xlabel("Actual Price")
plt.ylabel("Predicted Price")
plt.title("Actual vs Predicted House Prices")
plt.show()
```

If the model is good, the points should be close to a straight diagonal line.

---

## 17. Predict Price for a New House

Now let us predict the price of a new house.

```python
new_house = pd.DataFrame({
    "size_sqft": [2000],
    "bedrooms": [3],
    "bathrooms": [2],
    "age": [6]
})

predicted_price = model.predict(new_house)

print("Predicted House Price:", predicted_price[0])
```

Example:

```text
Predicted House Price: 385000
```

---

## 18. Full Code

```python
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt

from sklearn.model_selection import train_test_split
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

# 1. Load dataset
data = pd.read_csv("housing.csv")

# 2. Display first rows
print(data.head())

# 3. Check dataset information
print(data.info())
print(data.describe())

# 4. Check missing values
print(data.isnull().sum())

# 5. Remove missing values
data = data.dropna()

# 6. Select features and target
X = data[["size_sqft", "bedrooms", "bathrooms", "age"]]
y = data["price"]

# 7. Split dataset
X_train, X_test, y_train, y_test = train_test_split(
    X,
    y,
    test_size=0.2,
    random_state=42
)

# 8. Train model
model = LinearRegression()
model.fit(X_train, y_train)

# 9. Make predictions
predictions = model.predict(X_test)

# 10. Evaluate model
mae = mean_absolute_error(y_test, predictions)
rmse = np.sqrt(mean_squared_error(y_test, predictions))
r2 = r2_score(y_test, predictions)

print("Mean Absolute Error:", mae)
print("Root Mean Squared Error:", rmse)
print("R2 Score:", r2)

# 11. Compare actual and predicted values
results = pd.DataFrame({
    "Actual Price": y_test,
    "Predicted Price": predictions
})

print(results)

# 12. Plot actual vs predicted prices
plt.figure(figsize=(8, 5))
plt.scatter(y_test, predictions)
plt.xlabel("Actual Price")
plt.ylabel("Predicted Price")
plt.title("Actual vs Predicted House Prices")
plt.show()

# 13. Predict a new house price
new_house = pd.DataFrame({
    "size_sqft": [2000],
    "bedrooms": [3],
    "bathrooms": [2],
    "age": [6]
})

predicted_price = model.predict(new_house)

print("Predicted House Price:", predicted_price[0])
```

---

## 19. How to Run the Project

### Step 1: Create the Project Folder

```bash
mkdir house_price_prediction
cd house_price_prediction
```

### Step 2: Create the Files

Create:

```text
house_price_prediction.py
housing.csv
requirements.txt
```

### Step 3: Install Dependencies

```bash
pip install -r requirements.txt
```

### Step 4: Run the Program

```bash
python house_price_prediction.py
```

---

## 20. Possible Improvements

This project is simple. You can improve it by:

### Adding More Features

Examples:

- Location
- Garage size
- Number of floors
- Nearby schools
- Distance to city center

### Using a Bigger Dataset

A larger dataset usually improves model performance.

Popular datasets:

- Kaggle house price datasets
- California Housing dataset
- Ames Housing dataset

### Trying Other Models

You can try:

- Decision Tree Regressor
- Random Forest Regressor
- Gradient Boosting Regressor
- XGBoost Regressor

### Handling Categorical Data

If you add location, it may contain text values.

Example:

```text
city = "Berlin"
city = "Munich"
city = "Hamburg"
```

Machine learning models need numbers, so you can use one-hot encoding.

```python
data = pd.get_dummies(data, columns=["city"])
```

---

## 21. Common Mistakes to Avoid

### 1. Using Too Little Data

A model trained on very few rows may not generalize well.

The sample dataset in this guide is only for learning.

### 2. Ignoring Missing Values

Missing values can break model training or reduce accuracy.

Always check:

```python
data.isnull().sum()
```

### 3. Not Evaluating the Model

Do not only print predictions.

Always calculate metrics such as:

- MAE
- RMSE
- R2 Score

### 4. Using Unrealistic Features

Only use features that would be available before the house price is known.

---

## 22. Key Takeaways

- House price prediction is a regression problem.
- Linear Regression is a good beginner model.
- Data cleaning is an important step.
- Features strongly affect model quality.
- Evaluation metrics help measure performance.
- A larger and better dataset can improve predictions.

---

## 23. Next Steps

After finishing this project, try:

1. Adding location as a feature.
2. Using a real dataset from Kaggle.
3. Comparing Linear Regression with Random Forest.
4. Creating a simple web app using Streamlit.
5. Saving the trained model using `joblib`.

Example model saving:

```python
import joblib

joblib.dump(model, "house_price_model.pkl")
```

Load the model later:

```python
loaded_model = joblib.load("house_price_model.pkl")
```

---

## Final Note

This project is a great beginner machine learning project because the problem is easy to understand and the workflow is similar to many real-world prediction systems.
