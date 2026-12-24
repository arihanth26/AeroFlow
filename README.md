# AeroFlow

Predictive and prescriptive intelligence for aviation network disruption recovery.

**Status: under construction. No real-data results exist yet.** The pipeline has only been run on a
synthetic test fixture, which checks that the code works and says nothing about aviation.

## Question

Can graph-informed congestion forecasting combined with uncertainty-aware rolling-horizon optimization
reduce network-wide disruption under constrained airport capacity?

## Pipeline

| Stage | What it does |
|---|---|
| data | BTS On-Time Performance, 2023 to 2024, cleaned and converted to UTC |
| panel | Half-hour airport state built only from events before each timestamp |
| weather | NOAA hourly observations, latest report before each timestamp |
| network | Centrality, communities and airport-removal analysis on training flights |
| tabular | Historical, persistence, linear and LightGBM models over nested feature groups |
| gnn | Spatiotemporal graph network, and the same network with its edges removed |
| queue_check | Simulator compared with M/M/1 and M/G/1 theory |
| recovery | Eleven recovery policies on paired simulated disruptions, validation period |
| select | Model and policy choice from validation only |
| final | Single evaluation on the held-out period |

## Run

```
make setup
make test
make fixture                  # small synthetic run
make reproduce                # full run, resumes where it stopped
bash slurm/preflight.sh       # look at the cluster, submits nothing
bash slurm/submit.sh          # four Slurm jobs, only one uses a GPU
bash slurm/cleanup.sh         # delete the data from cluster scratch afterwards
```

## Assumptions and limits

- BTS covers domestic flights of reporting carriers, so traffic and capacity are lower bounds.
- Disruption strength and length are assumed stress scenarios. Queues are simulated, not observed.
- BTS has no cancellation time. A cancellation counts as known from its scheduled departure.
- The objective charges 240 minutes per cancellation and doubles airborne waiting. Both are assumptions.
- Every flight has equal weight until T-100 passenger and freight data are added.
- A cancelled leg cancels the later legs of that aircraft. Aircraft swaps are not modeled.
- The planner treats queueing as an average cost, so queue delay inside a plan does not reach later legs.
  The simulator does model that effect.
