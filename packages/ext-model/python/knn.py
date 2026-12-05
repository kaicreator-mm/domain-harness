"""Bounded professional k-nearest-neighbor regression; environment provisioned by host."""
import json
import math
import sys

def main():
    import sklearn
    from sklearn.neighbors import KNeighborsRegressor
    r = json.load(sys.stdin)
    x, y, q, k = r["features"], r["targets"], r["query"], r["neighbors"]
    if not 1 <= len(q) <= 16 or not 1 <= len(x) <= 256 or len(x) != len(y) or not 1 <= k <= min(8, len(x)):
        raise ValueError("KNN_LIMIT")
    width = len(q[0])
    if not 1 <= width <= 8 or any(len(row) != width for row in x + q):
        raise ValueError("KNN_SHAPE")
    if any(not math.isfinite(v) for row in x+q for v in row) or any(not math.isfinite(v) for v in y):
        raise ValueError("KNN_VALUE")
    estimator = KNeighborsRegressor(n_neighbors=k, weights="uniform", algorithm="brute", n_jobs=1)
    estimator.fit(x, y)
    result = estimator.predict(q).tolist()
    print(json.dumps({"implementation": "sklearn-knn-regression", "version": sklearn.__version__, "predictions": result}, allow_nan=False))

if __name__ == "__main__":
    main()
