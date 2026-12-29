---
title: "AeroFlow: forecasting, simulating and optimizing recovery from aviation network disruptions"
geometry: margin=1in
fontsize: 11pt
colorlinks: true
abstract: |
  When a large airport loses runway capacity, queues form there and delay travels onward with the aircraft. AeroFlow studies how to respond. It turns 13.9 million United States flight records from 2023 and 2024 into airport congestion forecasts, a discrete-event simulation of 50 capacity-limited airports, and an integer program that holds, moves or cancels flights. In a simulated four-hour capacity cut at Atlanta, the optimized plan reduced extra arrival delay from 1,473 to 664 hours and the longest runway queue from 179 to 54 aircraft, at the price of 157 cancellations. It is not always the right tool: in a 90-minute closure at Denver it cost more than doing nothing, because it planned for a longer closure and cancelled 348 flights that could not be restored. Across 24 held-out disruptions the optimized plan cut extra delay by 63% and total cost by 7.1%. A simple rule, landing aircraft before letting others take off at every airport, cut total cost by 12.5%, because we charge circling at twice the price of waiting on the ground. Those disruptions were assumed. We then replayed 222 real capacity losses at 41 airports between July 2024 and December 2024. An optimizer that keeps the landing rule and plans with learned capacity forecasts cost 13.8% less than the rule alone (95% interval 9.5% to 16.6%) and won 83% of events, while cancelling 90 flights per event. With no cancellations allowed, it still cost 3.0% less (2.3% to 3.7%), an estimated \$0.68 million of passenger time per event in 2023 dollars (\$0.44 million to \$0.88 million). In forecasting, a graph network had the lowest or nearly the lowest delay error at every horizon, and removing its edges made it measurably worse.
---

All results below come from finished runs.

# Introduction

A runway can serve only so many aircraft an hour. When weather, equipment or staffing reduces that number, aircraft wait on the ground and in the air. Each late aircraft then makes its next departure late, so a local problem becomes a network problem.

We ask whether graph-informed congestion forecasts combined with uncertainty-aware, rolling optimization can reduce network-wide disruption when airport capacity is limited. The work tests seven hypotheses:

- **H1.** Network features improve congestion forecasts over temporal and weather features.
- **H2.** Graph-based models improve estimates of downstream disruption.
- **H3.** Forecast-informed optimization outperforms conventional recovery rules.
- **H4.** Planning for uncertainty makes recovery more robust.
- **H5.** Decomposing the network reduces solve time at acceptable quality.
- **H6.** Better prediction does not bring proportional operational gains.
- **H7.** Queue-aware optimization reduces extreme waits.

The experiments come in two rounds. The first uses assumed disruptions and a planner that expects a typical disruption length. The second replays real capacity losses and gives the planner learned forecasts. Its main benchmark has 222 events. An earlier benchmark of 100 events is kept for reference. H5 is tested only in a preliminary way.

# Related work

Assigning ground delay to flights so that they do not wait in the air is a classic integer programming problem. Bertsimas and Stock Patterson [1] gave a strong formulation for a network of airports and airspace sectors. Ball and others [2] treated uncertain arrival capacity with scenarios. Our formulation uses the same ideas in a simpler, airport-only setting.

Pyrgiotis, Malone and Odoni [3] combined queueing models with aircraft itineraries to study how delay spreads between airports, and Fleurquin, Ramasco and Eguiluz [4] modeled systemic delay in the United States network. Elmachtoub and Grigas [5] showed why a prediction model should be judged by the decisions it leads to, which motivates H6.

The individual methods here are established. The contribution is an open, reproducible pipeline that joins them on public data, applies every policy to identical conditions, and reports where optimization fails.

# Data

Flight records come from the Bureau of Transportation Statistics On-Time Performance database, January 2023 to December 2024. Of 13,926,960 records, 13,926,946 were kept. The 14 removed records had an impossible or missing schedule time, or an arrival before departure. The data cover 355 airports. We model the 50 busiest, ranked on training data only.

Local schedule times were converted to UTC with each airport's time zone, including daylight saving changes. Scheduled arrival is scheduled departure plus scheduled elapsed time, which handles flights that cross midnight. Weather comes from the NOAA Integrated Surface Database.

**Coverage.** The records contain domestic flights of reporting airlines. International, cargo and private flights are missing, so traffic and capacity figures are lower bounds. 

**Passengers and cargo.** The BTS T-100 segment tables give monthly passengers, freight and mail for each airline and route. We divide by departures to estimate the load of each flight. 99.98% of flights matched at airline, route and month level. The mean is 117 passengers. Cargo on these flights is thin, with a median of 14 pounds. These are averages, not counts for each flight, and they are used only in the replays.

# What the data show

Most flights are punctual and a few are extremely late. The median departure left 2 minutes early, the mean delay was 12.5 minutes, and one flight in a hundred left at least 211 minutes late. 20.7% of all scheduled flights arrived 15 or more minutes late and 1.32% were cancelled (184,252 flights).

Lateness is inherited. Across 9.8 million aircraft turns with 20 to 180 scheduled minutes on the ground, an aircraft that landed 60 to 120 minutes late left 76 minutes late on its next flight on average. Flights recovered 5.5 minutes on average between departure and arrival. These are associations, since a storm can delay both legs directly.

![Left: share of flights arriving at least 15 minutes late, by month. Right: mean departure delay by how late the same aircraft had just arrived.](figures/eda.pdf)

# The network

Airports are nodes and directed edges carry training-period flight counts. The 50-airport graph has 1,975 edges and a global efficiency of 0.903, so almost every pair has a direct flight. Louvain community detection on traffic finds 3 groups that broadly follow geography.

By traffic the leading airports are ATL, DEN, ORD, LAX, LAS. By betweenness on flight-frequency paths they are ATL, DEN, LAX, LAS, ORD. Traffic and structural importance agree at the top and diverge further down. The website lets readers remove airports and thin routes to see how connectivity responds.

# Forecasting

At each half hour $t$ and horizon $h$ (30 minutes, 1, 3 and 6 hours) we predict two quantities for each airport. *Delay* is the mean departure delay, capped at 240 minutes, of flights scheduled in the hour starting at $t+h$. *Congestion* is whether the number of flights past schedule and not yet departed reaches the airport's own training 90th percentile, and at least three, at the end of that hour.

**Information available.** Features use only events strictly before $t$, plus published schedules. An automated test changes every later outcome and checks that features at $t$ do not move. The records have no cancellation time, so a cancellation counts as known only from its scheduled departure.

**Splits.** Training ends on 1 March 2024, validation runs to 1 July 2024 and testing covers the rest of 2024. Rows whose target window crosses a boundary are removed. Tuning uses the first half of validation and model choice the second half.

**Models.** We compare a historical average, persistence, ridge or logistic regression, LightGBM [6] with three nested feature groups, and a spatiotemporal graph network. The graph network encodes each airport's recent history with a gated recurrent unit, then exchanges messages along inbound and outbound traffic in the spirit of GraphSAGE [7]. An identical network without edges isolates the value of the graph. Prediction intervals use conformalized quantile regression [8].

**Mean absolute error of delay on the test period, minutes**

| Model | 30 min | 1 h | 3 h | 6 h |
|:--|--:|--:|--:|--:|
| Historical average | 10.94 | 10.93 | 10.93 | 10.93 |
| Persistence | 10.42 | 10.68 | 13.30 | 19.15 |
| Linear | 8.49 | 8.66 | 9.04 | 9.54 |
| LightGBM, time | 7.22 | 7.53 | 7.99 | 8.41 |
| LightGBM, time and weather | 7.22 | 7.53 | 7.97 | 8.39 |
| LightGBM, with network | 7.11 | 7.38 | 7.79 | **8.22** |
| Graph network | **7.08** | **7.35** | **7.73** | 8.23 |
| Graph network, no edges | 7.20 | 7.50 | 7.97 | 8.44 |

**Brier score of congestion on the test period**

| Model | 30 min | 1 h | 3 h | 6 h |
|:--|--:|--:|--:|--:|
| Historical average | 0.1094 | 0.1094 | 0.1092 | 0.1092 |
| Persistence | 0.1121 | 0.1176 | 0.1299 | 0.1468 |
| Linear | 0.0669 | 0.0712 | 0.0794 | 0.0877 |
| LightGBM, time | 0.0561 | 0.0616 | 0.0713 | 0.0801 |
| LightGBM, time and weather | 0.0561 | 0.0613 | 0.0708 | 0.0793 |
| LightGBM, with network | 0.0547 | 0.0595 | 0.0678 | 0.0760 |
| Graph network | **0.0545** | **0.0591** | **0.0673** | **0.0753** |
| Graph network, no edges | 0.0554 | 0.0609 | 0.0706 | 0.0787 |

**Paired difference in absolute error, minutes, with 95% weekly block bootstrap intervals (negative favors the first model)**

| Comparison | 30 min | 1 h | 3 h | 6 h |
|:--|--:|--:|--:|--:|
| LightGBM, with network vs LightGBM, time and weather | -0.10 [-0.13, -0.07] | -0.15 [-0.18, -0.11] | -0.18 [-0.23, -0.13] | -0.17 [-0.23, -0.10] |
| LightGBM, with network vs LightGBM, time | -0.11 [-0.13, -0.08] | -0.15 [-0.19, -0.11] | -0.19 [-0.25, -0.13] | -0.19 [-0.26, -0.12] |
| Graph network vs Graph network, no edges | -0.11 [-0.14, -0.09] | -0.15 [-0.17, -0.12] | -0.23 [-0.29, -0.17] | -0.22 [-0.29, -0.12] |
| Graph network vs LightGBM, with network | -0.03 [-0.04, -0.01] | -0.02 [-0.04, -0.00] | -0.06 [-0.08, -0.02] | +0.00 [-0.05, +0.07] |
| LightGBM, time vs Historical average | -3.72 [-4.29, -3.34] | -3.40 [-3.94, -3.05] | -2.94 [-3.45, -2.59] | -2.52 [-3.04, -2.14] |

**Paired difference in Brier score**

| Comparison | 30 min | 1 h | 3 h | 6 h |
|:--|--:|--:|--:|--:|
| LightGBM, with network vs LightGBM, time and weather | -0.0013 [-0.0018, -0.0009] | -0.0018 [-0.0025, -0.0011] | -0.0030 [-0.0043, -0.0018] | -0.0033 [-0.0048, -0.0018] |
| LightGBM, with network vs LightGBM, time | -0.0014 [-0.0019, -0.0009] | -0.0020 [-0.0027, -0.0013] | -0.0035 [-0.0048, -0.0023] | -0.0041 [-0.0058, -0.0025] |
| Graph network vs Graph network, no edges | -0.0009 [-0.0013, -0.0006] | -0.0018 [-0.0022, -0.0013] | -0.0033 [-0.0042, -0.0022] | -0.0034 [-0.0044, -0.0019] |
| Graph network vs LightGBM, with network | -0.0003 [-0.0006, +0.0001] | -0.0005 [-0.0008, -0.0001] | -0.0005 [-0.0009, -0.0001] | -0.0007 [-0.0014, +0.0001] |
| LightGBM, time vs Historical average | -0.0533 [-0.0750, -0.0364] | -0.0478 [-0.0684, -0.0322] | -0.0379 [-0.0570, -0.0238] | -0.0291 [-0.0466, -0.0164] |

Network information helps at every horizon. Adding upstream airports to LightGBM lowered both errors, and the graph network beat its own edge-free copy by 0.11 minutes at 30 minutes and 0.23 at three hours, about 2.9%. All of these intervals exclude zero, which supports H1 and H2 as tested here. The effect is consistent but small. Most of the improvement over a historical average (10.93 against 7.35 minutes at one hour) comes from an airport's own recent state. Weather features added little beyond that state.

Coverage of the 90% intervals on the test period: 91.5% at 30 min, 91.2% at 1 h, 91.3% at 3 h, 91.2% at 6 h.

# Queueing and simulation

**Reference theory.** For Poisson arrivals at rate $\lambda$ and one server with mean service time $1/\mu$ and squared coefficient of variation $c_s^2$, the Pollaczek-Khinchine formula gives the mean wait

$$W_q = \frac{\rho}{1-\rho}\cdot\frac{1+c_s^2}{2}\cdot\frac{1}{\mu},\qquad \rho=\frac{\lambda}{\mu}<1 .$$

Real runways do not meet these assumptions, so the formula serves to test the simulator. At six settings the simulated mean was within 1.6 standard errors of theory.

| Utilization | Service variability | Theory, min | Simulated, min | Standard errors apart |
|:--|:--|--:|--:|--:|
| 50% | exponential | 2.00 | 1.99 | 0.4 |
| 70% | exponential | 4.67 | 4.82 | 1.2 |
| 85% | exponential | 11.33 | 11.52 | 0.5 |
| 50% | low | 1.15 | 1.13 | 1.2 |
| 70% | low | 2.68 | 2.70 | 0.3 |
| 85% | low | 6.52 | 6.70 | 1.6 |

**Simulator.** Each airport is one runway resource serving arrivals and departures at a rate that can change every 15 minutes. A flight joins its origin's queue when it is ready, its aircraft has arrived and turned around (30 minutes minimum), and any hold has ended. It then flies its scheduled block time and joins the destination queue. Unconstrained airports have no queue. Nominal capacity is the 97th percentile of recorded hourly movements in training.

Random ready delays and service times are attached to flights before any policy runs, so all policies face the same luck. After each run, independent checks confirm that no wait is negative, no flight leaves early, each aircraft flies its legs in order and queue flows balance.

**Measures.** *Extra delay* is total arrival delay minus that of the same day with no disruption. *Recovery time* runs from the start of the cut until the hub queue stays within five aircraft of the undisrupted run. *Cost* is arrival delay, plus one extra minute per minute circling, plus 240 minutes per cancellation. These prices are assumptions.

# Optimization

Let $F$ be flights that can still change, $T$ the 15-minute slots, $A$ the disrupted airports and $S$ capacity scenarios with probabilities $p_s$. Binary $x_{ft}$ is one if flight $f$ departs in slot $t$. Continuous $q_{sat}$ is the queue at airport $a$ after slot $t$. The planner solves

$$\min\ \sum_{f\in F} w_f\Big[\sum_{t} D(d_{ft})\,x_{ft} + C\big(1-\sum_t x_{ft}\big)\Big] + (1-\beta)\sum_s p_s Q_s + \beta\,\mathrm{CVaR}_{\alpha}(Q)$$

subject to

$$\sum_t x_{ft}\le 1 \quad \forall f, \qquad \sum_{u\le t} x_{gu} \le \sum_{u\le t-\ell_f} x_{fu}\quad \forall\, f\to g,\ t,$$

$$q_{sat}\ \ge\ q_{sa,t-1} + m_{at}(x) - k_{sat},\qquad q_{sat}\ge 0 \quad \forall s,a,t .$$

Here $d_{ft}$ is delay in minutes, $D(d)=d+d^2/480$ is mildly convex so delay is not piled on a few flights, $C=240$ prices a cancellation, $\ell_f$ is the least number of slots between two legs of one aircraft, $m_{at}(x)$ counts movements, $k_{sat}$ is capacity and $Q_s=c_q\sum q_{sat}$ is queue cost. The rotation constraint also cancels later legs when an aircraft's earlier leg is cancelled. CVaR uses the linear form of Rockafellar and Uryasev [9].

The plan is rebuilt every two hours from the simulated state. Cancellations are irreversible, so only those due before the next replan are committed. HiGHS [10] solves each problem. In the Atlanta scenario the largest had 19,332 binary variables and 12,304 constraints, and no solve took longer than 2.0 seconds.

**How close to optimal.** The solver may stop once its relative gap is at or below a set tolerance: 1%, or 2% for the plans with a cancellation limit. That test uses the solver's internal objective $\tilde z = z - C\sum_f w_f$, which leaves out the constant cost of cancelling every flight. The plan cost $z$ and lower bound $\underline{z}$ reported here include it. The two relative gaps share a numerator but not a denominator:

$$g_{\text{solver}}=\frac{|z-\underline{z}|}{|\tilde z|},\qquad g=\frac{|z-\underline{z}|}{|z|}.$$

So a 1% tolerance does not mean the plan cost is within 1% of its optimum. In the 20 stored solves of the four Disruption Lab scenarios, the solver's own gap never exceeded 0.95%, and every solve stopped by reaching the tolerance, well before its time limit. The gap in plan cost had a median of 4.2% and ranged from 0.4% to 32.4%. The largest values occur late in the day, when little cost is left to divide by: the 32.4% case is a difference of 247 delay minutes. Each value is an upper limit on the distance from the best plan. Earlier versions of this report quoted the solver's internal figure without this distinction. The correction changes how the gap is reported, and does not change any plan or simulated result.

**Known approximation.** Queueing is priced as a cost, and does not push back later legs inside the plan. The simulator does model that effect, so plans are scored on it.

# Results

## Four scenarios in detail

Each scenario uses the real timetable of 14 June 2024 with an assumed capacity cut. Atlanta falls from 141 to 56 movements an hour for four hours, with 16,150 flights in the simulated window. Every scenario is one random draw, so differences are illustrations and carry no confidence interval.

![Aircraft waiting for the hub runway. The shaded band is the capacity cut.](figures/queues.pdf)

| Hub | Response | Extra delay, h | Cancelled, flights | Circling, h | Peak queue, aircraft | Recovery, h | Cost, k min |
|:--|:--|--:|--:|--:|--:|--:|--:|
| ATL | Original | 1,473 | 0 | 1,059 | 179 | 10.6 | 286.5 |
| ATL | Ration | 1,524 | 0 | 794 | 57 | 11.2 | 273.7 |
| ATL | Optimized | 664 | 157 | 709 | 54 | 10.3 | 254.7 |
| ORD | Original | 858 | 0 | 997 | 137 | 10.8 | 259.2 |
| ORD | Ration | 909 | 0 | 821 | 48 | 11.0 | 251.6 |
| ORD | Optimized | 349 | 99 | 747 | 43 | 6.1 | 237.4 |
| DFW | Original | 1,944 | 0 | 1,291 | 152 | 13.8 | 356.5 |
| DFW | Ration | 1,923 | 0 | 977 | 82 | 14.2 | 336.4 |
| DFW | Optimized | 419 | 156 | 792 | 45 | 12.7 | 272.5 |
| DEN | Original | 653 | 0 | 844 | 121 | 5.4 | 216.1 |
| DEN | Ration | 928 | 0 | 775 | 75 | 9.7 | 228.4 |
| DEN | Optimized | 108 | 348 | 693 | 90 | 2.6 | 257.9 |

The optimized plan had the lowest cost in 3 of the four scenarios. Denver is the exception. The planner expected a closure of typical length, about four hours. Capacity returned after 90 minutes, and total cost was 257,892 against 216,116 for the original schedule. Extra delay did fall sharply, but 348 cancellations outweighed it at the assumed price. The value of the optimizer depends on knowing how long a disruption will last, which is where forecasting should help most.

## The price of recovery

Solving the Atlanta scenario 21 times with different prices on cancellations and queueing traces the trade-off between them.

![Each point is a feasible plan evaluated in the simulator. Efficiency is judged on delay, cancellations and circling together.](figures/pareto.pdf){width=68%}

## Eleven policies on held-out disruptions

Change in total cost against the original schedule, averaged over held-out disruptions, with 95% intervals that resample whole disruptions:

| Policy | Cost change, min | 95% interval, min | Cancelled, flights | Recovery, h | Solve, s |
|:--|--:|--:|--:|--:|--:|
| Arrivals first | -33,594 | [-37,967, -29,241] | 0 | 10.7 | none |
| Perfect information | -29,176 | [-41,167, -18,536] | 101 | 7.6 | 1.62 |
| Greedy by later legs | -20,084 | [-23,240, -17,096] | 0 | 10.6 | none |
| Optimized, mean duration | -19,168 | [-29,018, -10,031] | 120 | 7.1 | 1.71 |
| Optimized, scenarios | -18,785 | [-27,484, -10,620] | 127 | 6.1 | 2.06 |
| Optimized once | -15,736 | [-24,270, -7,567] | 86 | 8.3 | 2.54 |
| Optimized, CVaR | -10,384 | [-22,978, 590] | 243 | 4.7 | 1.77 |
| Optimized, no forecast | -9,914 | [-14,736, -5,841] | 43 | 9.3 | 1.63 |
| Ration by schedule | -5,891 | [-9,861, -2,196] | 0 | 11.4 | none |
| Original schedule | 0 | [0, 0] | 0 | 10.5 | none |
| Optimized, persistence | 534 | [-14,672, 13,306] | 319 | 3.3 | 1.36 |

There were 24 disruptions with 4 shared random draws each. Three findings stand out.

**The optimizer works, but a simple rule costs less (H3 is not supported as stated).** The optimized plan cut extra delay from 907 to 332 hours and total cost by 19,168 minutes, with 120 cancellations on average. Serving arrivals first cut cost by 33,594 minutes with no cancellations, even though it *added* 214 hours of delay, because it nearly removes circling. The comparison is uneven in one respect: the rule acts at all 50 airports, while the optimizer plans only for the disrupted hub and leaves first come, first served in place elsewhere. The ranking also rests on a price. If a minute of circling costs less than about 1.6 minutes on the ground, the optimized plan becomes cheaper. The replays below combine the two ideas.

**Planning for uncertainty did not help (H4 is not supported).** Planning against sampled end times saved 18,785 minutes, about the same as planning for the mean. The risk-averse version saved 10,384, with an interval that includes zero, because it cancelled 243 flights on average.

**Knowing the end time is valuable.** The same optimizer with perfect information saved a further 10,008 minutes per disruption. That further saving is an upper bound on what a better forecast of disruption length could add to this planner. With no forecast at all it saved only 9,914.

Extreme waits fell. The 95th percentile runway wait dropped by 4.7 minutes from 20.0 (interval 2.9 to 6.9), which is consistent with H7, although this compares against the original schedule and not against a plan that ignores queues.

## Main benchmark: 222 real capacity losses

**Experimental timeline.** Training, validation and evaluation use separate periods of the historical data:

| Item | Period or value |
|:--|:--|
| Historical flight data | January 2023 to December 2024 |
| Model training | January 2023 to February 2024 |
| Validation | March 2024 to June 2024, 72 events on 49 days |
| Held-out evaluation | July 2024 to December 2024, 222 events on 65 days |
| Airports evaluated | 41: 15 from the earlier benchmark, 26 new |
| Simulated per event | 19 hours of national flights (about 16,103) |
| Planning horizon | 10 hours |
| Dollar price year | 2023 |

**Setup.** When a queue is present, recorded movements show what an airport can actually handle. An event is a day on which a modeled airport stayed at or below 60% of its nominal rate for at least two hours while demand was high. The simulator uses the measured capacity, and the planner sees only a forecast of it. Settings were chosen on validation events, and the list of plans was fixed before any test event was scored. Every plan and the arrivals-first rule face the same 2 random draws per event. Cost is weighted by estimated passengers.

The 222 events include all 100 events of the earlier benchmark described below. The other 122 are at 26 airports that no earlier recovery experiment used. The forecasting models were trained on data from all 50 modeled airports, so the new airports are new to the recovery tests and not to the forecasts.

\needspace{16\baselineskip}

**Three strategies.** The unrestricted plan may cancel any flight at the assumed price. The second may cancel at most 1% of the flights that use the affected airport. The third may cancel none. Changes are against arrivals first, with 95% intervals in brackets. Benefits are averages per event:

| Strategy | Cost change, % | Flights cancelled | Events won, % | Passenger time benefit, million 2023 USD |
|:--|--:|--:|--:|--:|
| Unrestricted | -13.8 [-16.6 to -9.5] | 90 | 83 | 3.52 [1.95 to 4.95] |
| At most 1% cancelled | -4.2 [-4.6 to -3.5] | 3 | 89 | 1.03 [0.70 to 1.36] |
| Zero cancellations | -3.0 [-3.7 to -2.3] | 0 | 73 | 0.68 [0.44 to 0.88] |

**The trade-off.** The lowest cost comes from cancelling about 90 flights and 8,369 passengers per event, which frees the runway for everyone else. Protecting scheduled flights gives up most of that gain. With no cancellations, the plan can only hold and move flights, and it still lowers cost by 3.0%. Both intervals exclude zero, so the gain is statistically distinguishable from none. It won 73% of events.

**Averages and typical events.** Let $J^{\mathrm{rule}}_i$ and $J^{\mathrm{plan}}_i$ be the costs of event $i$. The aggregate change and the mean of the event-level changes are

$$\delta_{\mathrm{agg}}=\frac{\sum_i \left(J^{\mathrm{plan}}_i-J^{\mathrm{rule}}_i\right)}{\sum_i J^{\mathrm{rule}}_i},\qquad \delta_{\mathrm{mean}}=\frac{1}{n}\sum_i \frac{J^{\mathrm{plan}}_i-J^{\mathrm{rule}}_i}{J^{\mathrm{rule}}_i}.$$

The first gives severe events more weight. The second counts every event equally.

| Strategy | Aggregate cost, % | Mean of events, % | Median event, % | Earlier airports, % | New airports, % |
|:--|--:|--:|--:|--:|--:|
| Unrestricted | -13.8 [-16.6 to -9.5] | -8.7 [-10.5 to -6.6] | -5.2 [-7.2 to -2.6] | -18.6 [-23.1 to -12.1] | -9.1 [-11.0 to -6.3] |
| At most 1% cancelled | -4.2 [-4.6 to -3.5] | -3.5 [-4.0 to -2.9] | -2.5 [-3.2 to -1.5] | -4.6 [-5.4 to -3.6] | -3.8 [-4.5 to -2.6] |
| Zero cancellations | -3.0 [-3.7 to -2.3] | -2.6 [-3.1 to -2.1] | -1.6 [-2.3 to -1.1] | -2.9 [-4.3 to -1.8] | -3.1 [-3.9 to -2.0] |

For the unrestricted plan, the costliest tenth of events produced 58% of the saving. Without them the aggregate gain falls to 7.4%. On a typical event the gain is 5.2%.

**New airports.** The unrestricted plan cut cost by 9.1% at the new airports against 18.6% at the earlier ones, and won 84% of the new events. The gain carries over, but it is about half as large. The zero-cancellation gain was similar in both groups.

**Uncertainty.** 196 of the 222 events share a day with another event. Intervals therefore resample whole days, with all events of a day kept together and each plan paired with the rule on the same draws.

**What added little.**

- *Disruption length (H6).* A survival model cut the average error in predicted disruption length by 25%, from 85 to 64 minutes. Plans built on it cost only 1.0% less than plans built on historical averages, and 1.0% more than plans built on the capacity forecasts. Likewise, the graph network's capacity error was 18% lower than a typical-recovery forecast, and its plans cost 2% less.
- *Scenarios (H4).* Planning for several futures changed cost by -573 minutes [-739, -387], or 0.3%. This is measurable but too small to matter. Weighting the worst cases changed it by a further 64 minutes [-97, 255], which is no clear difference. H4 remains unsupported in practice.
- *Five airports at once.* Letting the planner act at five airports raised cost by 3,967 minutes [2,301, 5,719], or 2.1%.

Perfect information about capacity would lower cost by a further 3.8%.

**Limits of the limited plans.** Under the zero-cancellation limit, the solver found no plan within its time limit in 2.6% of its solves, and the plan then follows the rule. In 11% of solves the draft plan exceeded the limit, but the limit is enforced when flights are committed, and no flight was cancelled in any event.

## Splitting the problem: a preliminary test

H5 asks whether solving each airport community separately saves time at acceptable quality. We tried it on only 4 events, with a target of 300 seconds per problem, so the result is inconclusive. Splitting was slower for all eight smaller problems. On the two largest it was faster, 52 against 973 seconds at 20 airports and 906 against 1,207 at 50, where solving the whole problem found a plan in only 25% of cases. Plan cost ranged from 26% lower to 16% higher than the whole problem. Four events cannot establish that the method scales.

## Earlier benchmark: 100 real capacity losses

These results are kept unchanged. They compare more forecasting methods, with 3 random draws per event and settings chosen in an earlier search, so they differ slightly from the main benchmark on the same events.

**Setup.** When a queue is present, recorded movements show what an airport can actually handle. We call the ratio of those movements to nominal capacity the realized capacity ratio, and treat an airport without a long queue as unconstrained. An event is a day on which one of the 15 busiest airports stayed at or below 60% for at least two hours while demand was high. This gives 100 events on 47 separate days in the test period, with 3 shared random draws each. The queue price and the forecaster were chosen on 72 validation events. The simulator uses the measured capacity. The planner sees only a forecast of it for the next eight hours, renewed every two hours, and flights are weighted by estimated passengers.

Except where noted, every optimized plan keeps the arrivals-first rule and adds planned holds, moves and cancellations at the affected airport.

| Policy | Cost, k min | Change, k min | 95% interval | Cancelled | Passenger delay, k h | Passengers cancelled |
|:--|--:|--:|--:|--:|--:|--:|
| Perfect information | 188.1 | -104.7 | [-135.1, -73.7] | 163 | 287 | 15,077 |
| Graph network, scenarios | 202.2 | -90.6 | [-116.9, -64.1] | 153 | 316 | 14,308 |
| Graph network | 202.3 | -90.5 | [-117.0, -63.9] | 156 | 315 | 14,629 |
| LightGBM, with network | 202.6 | -90.2 | [-117.7, -62.9] | 157 | 314 | 15,017 |
| LightGBM, own airport | 202.8 | -90.0 | [-117.3, -62.8] | 157 | 314 | 14,926 |
| Graph network, no edges | 202.9 | -89.9 | [-116.5, -63.1] | 162 | 313 | 15,404 |
| Graph network, flights equal | 207.0 | -85.8 | [-111.6, -59.6] | 150 | 314 | 17,159 |
| Typical recovery | 210.6 | -82.2 | [-105.6, -58.3] | 109 | 346 | 10,719 |
| Persistence | 213.7 | -79.0 | [-105.7, -51.7] | 216 | 304 | 22,874 |
| No forecast | 218.6 | -74.2 | [-93.5, -54.4] | 68 | 378 | 6,617 |
| Arrivals first | 241.4 | -51.4 | [-59.2, -43.3] | 0 | 449 | 0 |
| Typical recovery, no landing rule | 246.6 | -46.2 | [-65.8, -26.0] | 111 | 336 | 10,790 |
| Original schedule | 292.8 | 0.0 | [0.0, 0.0] | 0 | 438 | 0 |

**The combination beats the rule.** With the graph network forecast, which had the lowest validation error, cost fell by 16% against arrivals first (8% to 24%) and by 31% against the original schedule. Passenger delay on operated flights fell by 30% against the rule. The price was 156 cancelled flights and about 14,629 cancelled passengers per event. The plan won in 73% of events, so the rule alone was better in more than a quarter. Together with the first round, this gives H3 partial support. Keeping the landing rule matters too: with the same forecast, it changed the optimizer's cost by -36,014 minutes [-40,251, -31,762].

**Forecasts improve decisions.** Against planning with no forecast, the graph network changed cost by -16,291 minutes [-23,934, -8,260], and against a typical recovery by -8,338 minutes [-11,828, -4,511]. Perfect information would save a further 14,162 minutes.

**Accuracy and value are related, but not proportional (H6 is supported).**

| Forecast | Error (RMSE) | Cost above perfect information, min |
|:--|--:|--:|
| Graph network | 0.1234 | 14,162 |
| Graph network, no edges | 0.1246 | 14,808 |
| LightGBM, with network | 0.1249 | 14,464 |
| LightGBM, own airport | 0.1251 | 14,655 |
| Typical recovery | 0.1501 | 22,500 |
| No forecast | 0.1812 | 30,454 |
| Persistence | 0.2176 | 25,637 |

The graph network's error is 18% lower than the typical recovery forecast, but its plans cost only 4% less. Persistence has the largest error of all and still gives better plans than assuming that capacity returns at once, because it errs on the side of caution. The learned models are nearly interchangeable. Removing the graph's edges changed cost by -646 minutes [-1,086, -254] in the graph's favor, which is measurable but very small.

**Scenarios again made no clear difference.** Planning against eight forecast scenarios changed cost by -88 minutes [-326, 109]. This agrees with the main benchmark.

**Counting passengers matters.** Against treating all flights equally, passenger weights changed cost by -4,734 minutes [-5,937, -3,529] and spared about 2,529 passengers per event a cancellation.

The median solve took at most 0.7 seconds for any policy, and the slowest took 49 seconds.

## Estimated economic impact

**Purpose.** This section expresses the replay results as the value of passenger time. It was calculated after the experiments. It did not influence any plan, score or choice of model, and the optimizer's objective is unchanged.

**Value of time.** The FAA's benefit-cost guidance [12] gives \$60.22 per passenger-hour for intercity air and high-speed rail travel, averaged over trip purposes, with a range of \$49.73 to \$74.53 (Appendix F, Table F-2). These are mid-2023 dollars. All amounts below stay in 2023 dollars, with no inflation adjustment.

**Method.** Let $H_b$ and $H_o$ be passenger delay hours per event under the baseline and the optimized plan, $N_b$ and $N_o$ the cancelled passenger movements, $V_t$ the value of an hour, and $T_c$ the hours a cancellation is assumed to cost each passenger. Then

$$\Delta H_p = H_b-H_o,\qquad \Delta N_c = N_o-N_b,$$

$$B_{\mathrm{gross}} = V_t\,\Delta H_p,\qquad C_{\mathrm{cancel}} = V_t\,T_c\,\Delta N_c,\qquad B_{\mathrm{net}} = V_t\left(\Delta H_p-T_c\,\Delta N_c\right).$$

Positive values are benefits and negative values are losses. We set $T_c$ to 4 hours, the same 240 minutes the optimizer uses.

**What the inputs mean.** Passenger delay hours are estimated passengers times hours of late arrival, summed over flights that operated and averaged over draws and events. A cancelled flight adds nothing to them, so its passengers are charged only once, through $T_c$. Plans that cancel therefore serve different sets of flights. Late arrival already includes circling. The combined cost is not converted to dollars, because it mixes lateness, circling and an assumed cancellation price. Counts are passenger movements, not unique people.

**Zero cancellations.** Here $\Delta N_c=0$, so $T_c$ plays no part. The plan avoided 11,358 passenger hours of delay per event, an estimated benefit of \$0.68 million (95% interval \$0.44 million to \$0.88 million). The median event gained \$0.27 million. This is the firmest estimate, because it rests only on simulated delay and the FAA value of time.

**At most 1% cancelled.** The net benefit was \$1.03 million per event (\$0.70 million to \$1.36 million). It would reach zero only if each cancelled passenger lost 59.9 hours.

**Unrestricted.** The gross benefit was 91,956 hours, or \$5.54 million. The estimated cancellation burden was 8,369 movements, or \$2.02 million. The net benefit was \$3.52 million per event (\$1.95 million to \$4.95 million), with a median of \$0.89 million. It depends strongly on $T_c$. In millions of 2023 dollars per event:

| Assumed hours per cancelled passenger | Lower value, \$49.73 | Central value, \$60.22 | Upper value, \$74.53 |
|:--|--:|--:|--:|
| 2 | 3.74 | 4.53 | 5.61 |
| 4 | 2.91 | 3.52 | 4.36 |
| 6 | 2.08 | 2.51 | 3.11 |
| 8 | 1.24 | 1.51 | 1.86 |
| 10 | 0.41 | 0.50 | 0.62 |
| 12 | -0.42 | -0.51 | -0.63 |

It is zero at

$$T_{\text{break-even}}=\frac{\Delta H_p}{\Delta N_c}=11.0\ \text{hours}.$$

**The assumption matters.** Four hours is not an FAA figure and not an observed delay. Sherry and others [13] estimated 13.7 hours for passengers on cancelled flights in 2007 and 15.0 in 2008, with rebooking capped at 15 hours. At those values the unrestricted result would be -\$1.37 million and -\$2.02 million per event. Barnhart and others [14] report 7.5 hours per disrupted passenger in 2007, which would give \$1.76 million. These are older national averages, not measurements of the events replayed here. The benefit of cancelling therefore depends on quick rebooking. The zero-cancellation benefit does not.

**No total across events.** We report averages per event only. 196 of the 222 events share a day with another, up to 30 on one day, and each replays 19 hours of flights across the country. A sum would count the same flights and passengers many times. The events were also selected because capacity fell sharply, so the averages cannot be scaled to a year or to the country.

**Earlier benchmark.** On the 100 earlier events, the unrestricted plan with the graph network forecast had an estimated net benefit of \$4.56 million per event, from 134,206 hours avoided and 14,629 more cancelled movements, and it would reach zero at 9.2 hours. Other comparisons from that benchmark follow, in millions of 2023 dollars. The rows overlap and must not be added.

| Plan against baseline | Delay avoided, h | Extra cancelled | Gross | Cancellation | Net | Break-even, h |
|:--|--:|--:|--:|--:|--:|--:|
| Graph network vs arrivals first | 134,206 | 14,629 | 8.08 | 3.52 | 4.56 | 9.2 |
| Graph network vs original schedule | 123,366 | 14,629 | 7.43 | 3.52 | 3.91 | 8.4 |
| Graph network vs typical recovery | 31,118 | 3,910 | 1.87 | 0.94 | 0.93 | 8.0 |
| Graph network vs no forecast | 62,698 | 8,012 | 3.78 | 1.93 | 1.85 | 7.8 |
| Graph network, scenarios vs graph network | -1,049 | -321 | -0.06 | -0.08 | 0.01 | none |
| LightGBM, with network vs arrivals first | 135,485 | 15,017 | 8.16 | 3.62 | 4.54 | 9.0 |

**Scope.** This is a modeled, counterfactual value of passenger time, not money saved by airlines. It leaves out airline operating costs, fuel, crews, maintenance, compensation, rebooking, hotels, missed connections and cargo.

# Observed disruption days

These are recorded outcomes, not simulations. Days run from 09:00 UTC. The FAA traced the first event to a damaged database file [11].

| Day | Event | Flights | Cancelled | Share | Mean delay, min |
|:--|:--|--:|--:|--:|--:|
| 2023-01-11 | FAA safety notice outage | 17,267 | 1,207 | 7.0% | 67 |
| 2024-01-12 | Midwest winter storm | 18,589 | 1,937 | 10.4% | 31 |
| 2024-07-19 | CrowdStrike outage | 21,468 | 3,533 | 16.5% | 73 |

# Negative results and corrections

- A simple arrivals-first rule had lower total cost than every usable optimized plan, under the assumed price of circling, when the disruptions were assumed and the plan did not use the rule.
- Scenario-based and risk-averse planning did not beat planning for the mean duration, and scenarios built from the learned forecast did not help either.
- The graph's edges improved decisions by well under one percent.
- A 25% better prediction of disruption length did not bring correspondingly better plans.
- Planning for five airports at once was 2.1% worse than planning for one.
- Most of the unrestricted gain depends on cancellations. Without them it falls from 13.8% to 3.0%.
- The optimizer loses to doing nothing when a disruption ends much sooner than planned.
- An early planner rounded departures up to the next slot. It added so much delay that it lost to first come, first served even with perfect information. Fixing the rounding changed the ranking.
- Recovery time was first defined by an absolute queue length. It reported about ten hours of recovery on a day with no disruption, so it is now measured against the undisrupted run.
- One airport was missing from a reference table, which dropped about 1% of flights in the first month processed. Loading now fails if unknown airports exceed 0.2% of flights.

# Limitations

- In the first round, disruption size, timing and length are assumed. In the replays, capacity is inferred from recorded movements, which also reflect airline decisions and not only the runway. Prices for cancelling and circling are assumed.
- Capacity is estimated from recorded traffic of reporting domestic airlines. It is not the FAA's declared capacity, and weather does not change it in the simulator.
- One runway resource per airport ignores separate arrival and departure rates.
- Airlines swap aircraft and reassign crews. The model does neither, which makes cancellations look costlier downstream.
- Passenger and cargo loads are monthly averages. Connections and crews are not modeled.
- Recovery time follows the queue at the airport. Holding flights elsewhere or cancelling them also shortens it.

# Conclusion

On public data, a modest integer program can shrink queues and delay after a capacity cut, mostly by keeping aircraft at the gate and cancelling a small share of flights. Landing arrivals first everywhere is simpler and scored better once circling is priced at twice the ground rate. Building the optimizer on top of that rule, with learned capacity forecasts, was better than either on real capacity losses, though not in every event and at the cost of cancellations. Network information improves congestion forecasts by a small but consistent amount. The optimizer's gain depends on a good estimate of when capacity returns. Learned forecasts provide part of it, and accuracy beyond a certain point adds little. On 222 events the combination cut cost by 13.8%, and by 9.1% at airports that played no part in tuning. Most of that gain comes from cancelling flights. Without any cancellations, better timing alone cut cost by 3.0%, a small gain that is clearly above zero.

# Reproducibility {.unnumbered}

Code, tests and configuration are at <https://github.com/arihanth26/AeroFlow>. `make reproduce` runs the full pipeline and resumes where it stopped. `make site` rebuilds the website data, this report and the README from the same result files.

# References {.unnumbered}

1. D. Bertsimas and S. Stock Patterson. The air traffic flow management problem with enroute capacities. *Operations Research* 46(3):406-422, 1998. <https://doi.org/10.1287/opre.46.3.406>
2. M. O. Ball, R. Hoffman, A. R. Odoni and R. Rifkin. A stochastic integer program with dual network structure and its application to the ground-holding problem. *Operations Research* 51(1):167-171, 2003. <https://doi.org/10.1287/opre.51.1.167.12795>
3. N. Pyrgiotis, K. M. Malone and A. Odoni. Modelling delay propagation within an airport network. *Transportation Research Part C* 27:60-75, 2013.
4. P. Fleurquin, J. J. Ramasco and V. M. Eguiluz. Systemic delay propagation in the US airport network. *Scientific Reports* 3:1159, 2013. <https://doi.org/10.1038/srep01159>
5. A. N. Elmachtoub and P. Grigas. Smart "predict, then optimize". *Management Science* 68(1):9-26, 2022. <https://doi.org/10.1287/mnsc.2020.3922>
6. G. Ke and others. LightGBM: a highly efficient gradient boosting decision tree. *Advances in Neural Information Processing Systems* 30, 2017.
7. W. Hamilton, R. Ying and J. Leskovec. Inductive representation learning on large graphs. *Advances in Neural Information Processing Systems* 30, 2017.
8. Y. Romano, E. Patterson and E. J. Candès. Conformalized quantile regression. *Advances in Neural Information Processing Systems* 32:3543-3553, 2019.
9. R. T. Rockafellar and S. Uryasev. Optimization of conditional value-at-risk. *Journal of Risk* 2(3):21-42, 2000.
10. Q. Huangfu and J. A. J. Hall. Parallelizing the dual revised simplex method. *Mathematical Programming Computation* 10(1):119-142, 2018.
11. Federal Aviation Administration. FAA NOTAM statement, January 2023. <https://www.faa.gov/newsroom/faa-statement-system-outage>
12. Federal Aviation Administration. *FAA Airport Benefit-Cost Analysis Guidance*, Appendix F, Table F-2, 2026. <https://www.faa.gov/regulations_policies/policy_guidance/benefit_cost/FAA-Airport-Benefit-Cost-Guidance.pdf>
13. L. Sherry, G. Calderon-Meza, L. Nath and D. Wang. Passenger trip delays: 2008 statistics. Center for Air Transportation Systems Research. <https://nextor.umd.edu/files/2019/03/2009_NAS_Sherry-15dzesu.pdf>
14. C. Barnhart, D. Fearing, S. Vanderboll, V. Vaze and C. Yan. Analysis of passenger delays and the tarmac delay rule. NEXTOR symposium, 2015. <https://nextor.umd.edu/files/2019/02/2015_NRS_Barnhart-2dwakqp.pdf>
