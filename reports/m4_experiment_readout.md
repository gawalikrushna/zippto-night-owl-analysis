# Zippto Night Owl - M4 Experiment Readout

## Experiment scope

- Intervention: free delivery
- Control: standard delivery pricing
- Assignment date: 2026-09-28
- Primary population: test orders, exact duplicates, unresolved repeated IDs,
  and refund records excluded from customer-order counts.
- Analysis window: from the assignment date through 2026-11-23.
- Unknown night classification is preserved as `unknown`; it is never forced
  to non-night.

## Randomisation and balance

- Assigned users: **42,000** — control **20,902**,
  treatment **21,098**.
- Chi-square SRM p-value: **0.338879**
- Exact binomial SRM p-value: **0.341349**

- **sample_ratio_mismatch_chi_square**: value=0.9146666666666666, p=0.338879, status=PASS.
- **sample_ratio_mismatch_binomial**: value=nan, p=0.341349, status=PASS.
- **assignment_duplicates**: value=0.0, p=N/A, status=PASS.
- **missing_assignments**: value=0.0, p=N/A, status=PASS.
- **unknown_or_missing_assignment_group**: value=0.0, p=N/A, status=PASS.
- **post_period_orders_missing_assignment**: value=0.0, p=N/A, status=PASS.
- **post_period_assignment_contamination**: value=0.0, p=N/A, status=PASS.

### Covariate balance

- **city_distribution** (city): control={"Bengaluru": 7119, "Gurugram": 3798, "Hyderabad": 3731, "Mumbai": 6254}; treatment={"Bengaluru": 7255, "Gurugram": 3729, "Hyderabad": 3727, "Mumbai": 6387}; p=0.4924894781041237; status=PASS.
- **signup_tenure** (tenure_days_at_assignment): control=256.5688; treatment=253.6172; p=0.0088; status=WARN.
- **pre_period_non_night_baseline** (pre_period_non_night_orders_per_user): control=3.4745; treatment=3.4711; p=0.9112; status=PASS.

A balance p-value below 0.05 is a warning, not proof of bias. It should be
interpreted alongside effect size and sample size.

## Primary and secondary effects

### Overall

| Metric | Control | Treatment | Absolute lift | Relative lift | 95% CI | p-value |
|---|---:|---:|---:|---:|---:|---:|
| order_frequency_per_user | 4.1568 | 4.2859 | 0.1290 | 3.10% | 0.0622 to 0.1958 | 0.000153 |
| conversion | 0.8938 | 0.8940 | 0.0002 | 0.03% | -0.0057 to 0.0061 | 0.939443 |
| aov | 560.6379 | 563.1922 | 2.5544 | 0.46% | -0.8415 to 5.9502 | 0.140406 |
| net_revenue_per_order | 137.0610 | 134.3154 | -2.7455 | -2.00% | -3.4969 to -1.9942 | 0.000000 |
| contribution_margin_per_order | 92.2693 | 89.3678 | -2.9015 | -3.14% | -3.6860 to -2.1169 | 0.000000 |

#### night
| Metric | Control | Treatment | Absolute lift | Relative lift | 95% CI | p-value |
|---|---:|---:|---:|---:|---:|---:|
| order_frequency_per_user | 0.6717 | 0.7739 | 0.1022 | 15.21% | 0.0717 to 0.1327 | 0.000000 |
| conversion | 0.2116 | 0.2151 | 0.0035 | 1.67% | -0.0043 to 0.0114 | 0.376884 |
| aov | 474.2640 | 473.8403 | -0.4237 | -0.09% | -6.4376 to 5.5902 | 0.890163 |
| net_revenue_per_order | 126.9116 | 101.8706 | -25.0411 | -19.73% | -26.3614 to -23.7207 | 0.000000 |
| contribution_margin_per_order | 61.9116 | 36.8706 | -25.0411 | -40.45% | -26.3614 to -23.7207 | 0.000000 |
#### non_night
| Metric | Control | Treatment | Absolute lift | Relative lift | 95% CI | p-value |
|---|---:|---:|---:|---:|---:|---:|
| order_frequency_per_user | 3.4851 | 3.5120 | 0.0269 | 0.77% | -0.0326 to 0.0863 | 0.375788 |
| conversion | 0.8644 | 0.8644 | 0.0000 | 0.00% | -0.0065 to 0.0066 | 0.993495 |
| aov | 573.3806 | 577.0085 | 3.6280 | 0.63% | -0.0483 to 7.3042 | 0.053087 |
| net_revenue_per_order | 138.5630 | 139.3684 | 0.8054 | 0.58% | -0.0022 to 1.6130 | 0.050625 |
| contribution_margin_per_order | 96.7597 | 97.5661 | 0.8064 | 0.83% | -0.0021 to 1.6149 | 0.050602 |

Definitions:
- Conversion: proportion of assigned users with at least one delivered order
  in the segment/window.
- Order frequency: delivered plus cancelled eligible customer orders per user.
- AOV: mean delivered GMV, with user-level means used for inference.
- Net revenue per order: 22% of (GMV - discount) plus delivery fee.
- Contribution margin per order: net revenue minus rider cost minus INR 7
  packaging cost. Night-store cost is excluded.

## Weekly novelty/time-trend check

| Week start | Eligible orders | Delivered orders | Conversion lift | Frequency lift | CM/order lift |
|---|---:|---:|---:|---:|---:|
| 2026-09-28 | 22420 | 21803 | 0.016550 | 0.030352 | -4.696433 |
| 2026-10-05 | 22360 | 21749 | 0.007239 | 0.017698 | -5.814199 |
| 2026-10-12 | 22458 | 21808 | 0.004292 | 0.010819 | -3.475655 |
| 2026-10-19 | 22115 | 21493 | 0.004091 | 0.016372 | -2.971703 |
| 2026-10-26 | 21861 | 21246 | 0.006927 | 0.020428 | -3.288538 |
| 2026-11-02 | 22233 | 21631 | 0.006394 | 0.011393 | -4.334393 |
| 2026-11-09 | 21962 | 21375 | 0.011629 | 0.023692 | -5.031910 |
| 2026-11-16 | 21900 | 21306 | -0.001337 | -0.001724 | -3.283353 |

Trend slopes:
- Conversion-lift slope per week: **-0.001120**
  (p=0.190938)
- Contribution-margin lift slope per week: **0.129880**
  (p=0.449431)

## Refund and reconciliation sensitivity

- Unresolved repeated-ID rows excluded: **5,116**
- Unresolved distinct IDs excluded: **2,558**
- Test-order rows excluded: **911**
- Eligible refund events: **9,924**

Refund events by original delivered-order segment:
- **night**: 1336 refund events, refund GMV -373833.20 INR.
- **non_night**: 8510 refund events, refund GMV -2945661.36 INR.
- **unknown**: 78 refund events, refund GMV -29627.34 INR.

Limitations:
- The INR 2,300 night-store cost cannot be allocated because launch dates and
  a store-night calendar are unavailable.
- Refund net-revenue reversal rules are ambiguous; refund GMV is shown only
  and was not added to customer-order contribution margin.
- Unresolved repeated IDs are sensitivity exclusions, not confirmed extra
  revenue or profit.
- Assignment was at customer level; inference uses user-level samples.

## Key interpretation

The readout reports observed effects only; it does not claim causation beyond
the experimental comparison unless randomisation and balance hold. Use p-values
and confidence intervals together with practical lift and segment sample sizes.

## Validation

- Assignment duplicates: **0**
- Missing assignments: **0**
- Unknown/missing assignment groups: **0**
- Missing rider-cost lookups: **0**
- Exact duplicate/refund/reconciliation exclusions: **enforced**
