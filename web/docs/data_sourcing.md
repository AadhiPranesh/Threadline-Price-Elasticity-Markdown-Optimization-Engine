# Data-sourcing note

## Source
[Visuelle 2.0](https://humaticslab.github.io/forecasting/visuelle), a public fast-fashion benchmark from the Italian
retailer Nuna Lie ([Kaggle copy](https://www.kaggle.com/datasets/dqhdqmcttdqx/visuelle2)).

**Licence:** not yet confirmed. The dataset terms must be checked before any redistribution or commercial use.
Raw files are not included in the repository.

## Size and time span
| Layer | Contents |
|---|---|
| Original | 5,355 styles, 110 shops, 1,282,200 weekly sales observations, six fashion seasons |
| Simulated scenario (used for modelling) | 5,355 styles, 111 stores including online, six seasons SS17 to AW19, 156 weeks (2017 to 2019) |

## Known gaps
- 110 shops against about 180 stores in the brief.
- Only 30 of 73 business fields have verified support in the original data.
- No paid unit prices, costs, stock balances or promotion calendar in the original data.

## How gaps were filled
Prices in rupees, costs, stock, promotions, competitor prices and weekly sales were simulated with a fixed seed (42).
Results therefore describe the simulator and are not evidence about real shoppers.

## Mapping to the Threadline schema
Five dimension tables (season, season week, product, store, promotion) and five fact tables (weekly sales, price
history, inventory, promotion by style, competitor price). Field-by-field mapping: `docs/Stage_03_Attribute_Mapping.md`.
