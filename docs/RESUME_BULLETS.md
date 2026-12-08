# Resume bullets

Plain wording for a product, program, or analytics resume. These describe a public portfolio prototype. They do not describe a launched product or real shoppers.

- Built a fit-feedback model on the public UCSD Rent the Runway and ModCloth reviews (275,334 reviews in the train, validation, and test splits). Compared a majority baseline, a calibrated logistic regression, and a calibrated LightGBM. On the held-out test split the chosen model (logistic) had log loss 0.692 and accuracy 0.729, against a baseline log loss of 0.790 and accuracy of 0.718.
- Replayed the 39,080 held-out reviews as a three-arm design mock. Group A sends no warning. Group B warns from the logistic model and group C from LightGBM when P(small)+P(large) is at least 0.50. The proxy return rate (bad-fit reviews: small or large) was 0.282 with no warning, 0.253 for logistic warnings, and 0.270 for LightGBM warnings. Dollar figures use assumed knobs, not a cost from the datasets.
- Shipped the model behind a local FastAPI service and a one-page Streamlit readout. The page states the question, the data-quality gaps, the models, the confusion matrices, permutation importance, the assumptions, and the design mock.
- Wrote the Power BI extracts from the held-out scores and the design-mock arms. A free license cannot publish the report, so the public artifact is the CSV extracts.

Do not shorten these into a claim that the prototype served customers or cut returns in production.
