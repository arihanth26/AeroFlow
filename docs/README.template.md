# AeroFlow

**Predictive and prescriptive intelligence for aviation network disruption recovery**

![Disruption Lab: the same disrupted afternoon under two responses](docs/images/lab-queues.jpg)

A single disruption can ripple across an entire aviation network. AeroFlow uses {{rows_m}} million real US flight records to forecast airport congestion, simulate how delay spreads, and compare ways to recover.

- **Website:** <https://arihanth26.github.io/AeroFlow/>
- **System design:** <https://arihanth26.github.io/AeroFlow/#/system-design>
- **Report:** [report/report.pdf](report/report.pdf)

{{status}}

## What it found

- **Lateness is inherited.** An aircraft that lands 60 to 120 minutes late leaves {{prop60}} minutes late on its next flight, on average.
- **Network information improves forecasts, slightly but consistently.** A graph network beats the same model without its edges at every horizon, by {{edge_lo}} to {{edge_hi}} minutes of average error.
- **Optimization cuts delay sharply.** Across {{eps}} held-out disruptions it removed {{m_cut}}% of the extra delay, at the price of {{m_canc}} cancelled flights on average.
- **A simple rule still scored better on total cost.** Landing aircraft before takeoffs, at every airport, cut cost by {{a_pct}}% against {{m_pct}}% for the optimizer. This depends on the assumed price of circling: below about {{even}} ground minutes per minute, the optimizer wins.
- **Together they do better.** On {{rp_n}} real capacity losses, an optimizer that keeps the landing rule and uses learned forecasts cost {{rp_pct}}% less than the rule alone (95% interval {{rp_lo}}% to {{rp_hi}}%). It cancelled {{rp_canc}} flights per event, and the rule alone still won in more than a quarter of events.
- **Estimated economic impact.** Compared with arrivals-first recovery, the forecast-informed optimizer produced an estimated {{ec_net}} passenger time {{ec_kind}} per disruption, in {{ec_year}} dollars, at the [FAA value]({{ec_url}}) of {{ec_v}} per passenger-hour and an assumed {{ec_t}} hours lost per cancelled passenger. The result reaches zero at {{ec_even}} hours, and [published estimates](https://nextor.umd.edu/files/2019/03/2009_NAS_Sherry-15dzesu.pdf) for cancelled passengers are longer than that. This is modeled passenger time, not money anyone saved.
- **Better forecasts help decisions, up to a point.** The graph network's error was {{rp_rmse}}% lower than a typical-recovery forecast, but its plans cost only {{rp_cpct}}% less.
- **Planning for uncertainty did not help here.** Scenario and risk-averse versions did no better than planning for the average disruption.
- **One example.** In a simulated 60% capacity cut at Atlanta, extra delay fell from {{atl_x0}} to {{atl_x1}} hours and the longest runway queue from {{atl_q0}} to {{atl_q1}} aircraft. The price was {{atl_c}} cancelled flights.
- **It can also backfire.** When Denver closed for only 90 minutes, the optimizer planned for a longer closure, cancelled {{den_c}} flights and cost more than doing nothing.

## Four scenarios

Real timetable of 14 June 2024, assumed capacity cuts, one simulated day each.

{{scenario_table}}

## Eleven policies on held-out disruptions

{{recovery_table}}

## Real capacity losses, replayed

Costs are passenger-weighted delay minutes per event. Intervals resample whole days. All plans except the one marked keep the arrivals-first rule.

{{rp_table}}

## Forecasting

Mean absolute error of airport delay on July to December 2024, in minutes.

{{mae_table}}

## How it works

```
BTS flights + NOAA weather
  -> half-hour airport panel, past information only
  -> forecasts: baselines, LightGBM, graph network
  -> discrete-event simulation of 50 runway-limited airports
  -> rolling integer program: hold, move or cancel
  -> every policy scored on identical flights and random draws
  -> website, report and this README, from one set of result files
```

| Part | Where |
|---|---|
| Data and features | `aeroflow/data`, `aeroflow/features` |
| Network analysis | `aeroflow/graphs` |
| Forecasting | `aeroflow/forecasting` |
| Queueing theory and simulator | `aeroflow/queueing`, `aeroflow/simulation` |
| Optimization and policies | `aeroflow/optimization` |
| Resumable runs and Slurm jobs | `aeroflow/orchestration`, `slurm` |
| Website | `web` |

## Run it

```
make setup        # Python packages
make test         # unit and invariant tests
make fixture      # small synthetic run, for checking the code only
make reproduce    # full run on real data, resumes where it stopped
make site         # refresh website data, report and README from results
make website      # build the website (needs Node 22 or newer)
make publish      # build and publish to GitHub Pages
```

On a Slurm cluster, `bash slurm/preflight.sh` shows limits, `bash slurm/submit.sh` submits four jobs (one uses a GPU), and `bash slurm/cleanup.sh` deletes the data afterwards.

## Limits worth knowing

- Records cover domestic flights of reporting airlines. Traffic and capacity are lower bounds.
- Queues are simulated. Disruption size, length and prices are assumptions.
- Passenger and cargo loads are monthly averages for each airline and route, not counts for each flight.
- Cancellations are priced at 240 delay minutes. This is an assumption, and the ranking depends on it.

## Sources

Flights: [Bureau of Transportation Statistics](https://transtats.bts.gov/) (On-Time Performance and T-100). Weather: [NOAA Integrated Surface Database](https://registry.opendata.aws/noaa-isd/). Airport coordinates: [airportsdata](https://pypi.org/project/airportsdata/). Methods and references are in the report.
