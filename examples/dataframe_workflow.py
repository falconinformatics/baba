"""3. Analyse a pandas DataFrame you already have in memory."""

from sample_data import customers

from baba import BABA

df = customers()
baba = BABA(data=df)

print(baba.overview().summary_frame().to_string(index=False))
print(baba.profile()["annual_income"].numeric)
print(baba.outliers("iqr").to_frame().to_string(index=False))
eda = baba.analyze()
print(eda.missing.to_frame().to_string(index=False))

baba.clean()
assert df.shape == customers().shape  # your DataFrame is never modified
print("cleaned shape:", baba.data.shape)
