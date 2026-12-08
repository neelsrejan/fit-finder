# Eval report

Held-out fit metrics come from the public UCSD reviews.
The warning readout is a design mock on those same test rows. It is not live traffic.
Rates in that mock are the proxy return rate (bad-fit reviews: small or large).

## Held-out fit model

Chosen model `logistic` test log loss 0.6923, accuracy 0.7286, macro F1 0.3822, ECE 0.0147.
Majority baseline test log loss 0.7904 and accuracy 0.7180.

## Design mock

Design mock, not live traffic.

Threshold: 0.50.
Group A proxy return rate (bad-fit reviews: small or large): 0.2820 (Wilson 95% 0.2776 to 0.2865).
Group B proxy return rate (bad-fit reviews: small or large): 0.2534 (Wilson 95% 0.2491 to 0.2578).
Group C proxy return rate (bad-fit reviews: small or large): 0.2702 (Wilson 95% 0.2659 to 0.2747).
Group B net savings at the default assumptions: 14257.93.
Group C net savings at the default assumptions: 4173.49.
Shoppers per arm to detect 2 points: 7768.
savings = orders × (proxy rate A − proxy rate arm) × follow rate × cost per return − orders × false-alarm share × follow rate × lost-sale share × average item price

## Satisfaction

Satisfaction uses only the Rent the Runway rating gap between fit and bad-fit reviews.
Fit mean 9.308, bad-fit mean 8.484, gap 0.824.
