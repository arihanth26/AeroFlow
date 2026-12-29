---
title: "AeroFlow: forecasting, simulating and optimizing recovery from aviation network disruptions"
geometry: margin=1in
fontsize: 11pt
colorlinks: true
abstract: |
  When a large airport loses runway capacity, queues form there and delay travels onward with the aircraft. AeroFlow studies how to respond. It turns {{rows_m}} million United States flight records from 2023 and 2024 into airport congestion forecasts, a discrete-event simulation of 50 capacity-limited airports, and an integer program that holds, moves or cancels flights. In a simulated four-hour capacity cut at Atlanta, the optimized plan reduced extra arrival delay from {{atl_x0}} to {{atl_x1}} hours and the longest runway queue from {{atl_q0}} to {{atl_q1}} aircraft, at the price of {{atl_c}} cancellations. It is not always the right tool: in a 90-minute closure at Denver it cost more than doing nothing, because it planned for a longer closure and cancelled {{den_c}} flights that could not be restored. Across {{eps}} held-out disruptions the optimized plan cut extra delay by {{m_cut}}% and total cost by {{m_pct}}%. A simple rule, landing aircraft before letting others take off at every airport, cut total cost by {{a_pct}}%, because we charge circling at twice the price of waiting on the ground. Those disruptions were assumed. We then replayed {{b_n}} real capacity losses at {{b_air}} airports between {{b_from}} and {{b_to}}. An optimizer that keeps the landing rule and plans with learned capacity forecasts cost {{u_pct}}% less than the rule alone (95% interval {{u_ci}}) and won {{u_win}}% of events, while cancelling {{u_canc}} flights per event. With no cancellations allowed, it still cost {{z_pct}}% less ({{z_ci}}), an estimated {{z_net}} of passenger time per event in {{b_year}} dollars ({{z_netci}}). In forecasting, a graph network had the lowest or nearly the lowest delay error at every horizon, and removing its edges made it measurably worse.
---

{{status}}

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

The experiments come in two rounds. The first uses assumed disruptions and a planner that expects a typical disruption length. The second replays real capacity losses and gives the planner learned forecasts. Its main benchmark has {{b_n}} events. An earlier benchmark of {{rp_n}} events is kept for reference. H5 is tested only in a preliminary way.

# Related work

Assigning ground delay to flights so that they do not wait in the air is a classic integer programming problem. Bertsimas and Stock Patterson [1] gave a strong formulation for a network of airports and airspace sectors. Ball and others [2] treated uncertain arrival capacity with scenarios. Our formulation uses the same ideas in a simpler, airport-only setting.

Pyrgiotis, Malone and Odoni [3] combined queueing models with aircraft itineraries to study how delay spreads between airports, and Fleurquin, Ramasco and Eguiluz [4] modeled systemic delay in the United States network. Elmachtoub and Grigas [5] showed why a prediction model should be judged by the decisions it leads to, which motivates H6.

The individual methods here are established. The contribution is an open, reproducible pipeline that joins them on public data, applies every policy to identical conditions, and reports where optimization fails.

# Data

Flight records come from the Bureau of Transportation Statistics On-Time Performance database, January 2023 to December 2024. Of {{raw}} records, {{rows}} were kept. The {{dropped}} removed records had an impossible or missing schedule time, or an arrival before departure. The data cover {{airports}} airports. We model the 50 busiest, ranked on training data only.

Local schedule times were converted to UTC with each airport's time zone, including daylight saving changes. Scheduled arrival is scheduled departure plus scheduled elapsed time, which handles flights that cross midnight. Weather comes from the NOAA Integrated Surface Database.

**Coverage.** The records contain domestic flights of reporting airlines. International, cargo and private flights are missing, so traffic and capacity figures are lower bounds. 

**Passengers and cargo.** The BTS T-100 segment tables give monthly passengers, freight and mail for each airline and route. We divide by departures to estimate the load of each flight. {{load_match}}% of flights matched at airline, route and month level. The mean is {{pax_mean}} passengers. Cargo on these flights is thin, with a median of {{cargo_med}} pounds. These are averages, not counts for each flight, and they are used only in the replays.

# What the data show

Most flights are punctual and a few are extremely late. The median departure left {{median}} minutes early, the mean delay was {{mean_delay}} minutes, and one flight in a hundred left at least {{p99}} minutes late. {{late15}}% of all scheduled flights arrived 15 or more minutes late and {{cancel_pct}}% were cancelled ({{cancelled}} flights).

Lateness is inherited. Across {{turns_m}} million aircraft turns with 20 to 180 scheduled minutes on the ground, an aircraft that landed 60 to 120 minutes late left {{prop60}} minutes late on its next flight on average. Flights recovered {{recover}} minutes on average between departure and arrival. These are associations, since a storm can delay both legs directly.

![Left: share of flights arriving at least 15 minutes late, by month. Right: mean departure delay by how late the same aircraft had just arrived.](figures/eda.pdf)

# The network

Airports are nodes and directed edges carry training-period flight counts. The 50-airport graph has {{edges}} edges and a global efficiency of {{eff}}, so almost every pair has a direct flight. Louvain community detection on traffic finds {{ncom}} groups that broadly follow geography.

By traffic the leading airports are {{top_traffic}}. By betweenness on flight-frequency paths they are {{top_between}}. Traffic and structural importance agree at the top and diverge further down. The website lets readers remove airports and thin routes to see how connectivity responds.

# Forecasting

At each half hour $t$ and horizon $h$ (30 minutes, 1, 3 and 6 hours) we predict two quantities for each airport. *Delay* is the mean departure delay, capped at 240 minutes, of flights scheduled in the hour starting at $t+h$. *Congestion* is whether the number of flights past schedule and not yet departed reaches the airport's own training 90th percentile, and at least three, at the end of that hour.

**Information available.** Features use only events strictly before $t$, plus published schedules. An automated test changes every later outcome and checks that features at $t$ do not move. The records have no cancellation time, so a cancellation counts as known only from its scheduled departure.

**Splits.** Training ends on 1 March 2024, validation runs to 1 July 2024 and testing covers the rest of 2024. Rows whose target window crosses a boundary are removed. Tuning uses the first half of validation and model choice the second half.

**Models.** We compare a historical average, persistence, ridge or logistic regression, LightGBM [6] with three nested feature groups, and a spatiotemporal graph network. The graph network encodes each airport's recent history with a gated recurrent unit, then exchanges messages along inbound and outbound traffic in the spirit of GraphSAGE [7]. An identical network without edges isolates the value of the graph. Prediction intervals use conformalized quantile regression [8].

**Mean absolute error of delay on the test period, minutes**

{{mae_table}}

**Brier score of congestion on the test period**

{{brier_table}}

**Paired difference in absolute error, minutes, with 95% weekly block bootstrap intervals (negative favors the first model)**

{{paired_delay}}

**Paired difference in Brier score**

{{paired_cong}}

Network information helps at every horizon. Adding upstream airports to LightGBM lowered both errors, and the graph network beat its own edge-free copy by {{edge_lo}} minutes at 30 minutes and {{edge_hi}} at three hours, about {{edge_pct}}%. All of these intervals exclude zero, which supports H1 and H2 as tested here. The effect is consistent but small. Most of the improvement over a historical average ({{hist1}} against {{gnn1}} minutes at one hour) comes from an airport's own recent state. Weather features added little beyond that state.

{{interval}}

# Queueing and simulation

**Reference theory.** For Poisson arrivals at rate $\lambda$ and one server with mean service time $1/\mu$ and squared coefficient of variation $c_s^2$, the Pollaczek-Khinchine formula gives the mean wait

$$W_q = \frac{\rho}{1-\rho}\cdot\frac{1+c_s^2}{2}\cdot\frac{1}{\mu},\qquad \rho=\frac{\lambda}{\mu}<1 .$$

Real runways do not meet these assumptions, so the formula serves to test the simulator. At six settings the simulated mean was within {{zmax}} standard errors of theory.

{{queue_table}}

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

The plan is rebuilt every two hours from the simulated state. Cancellations are irreversible, so only those due before the next replan are committed. HiGHS [10] solves each problem. In the Atlanta scenario the largest had {{bin}} binary variables and {{con}} constraints, and no solve took longer than {{secs}} seconds.

**How close to optimal.** The solver may stop once its relative gap is at or below a set tolerance: 1%, or 2% for the plans with a cancellation limit. That test uses the solver's internal objective $\tilde z = z - C\sum_f w_f$, which leaves out the constant cost of cancelling every flight. The plan cost $z$ and lower bound $\underline{z}$ reported here include it. The two relative gaps share a numerator but not a denominator:

$$g_{\text{solver}}=\frac{|z-\underline{z}|}{|\tilde z|},\qquad g=\frac{|z-\underline{z}|}{|z|}.$$

So a 1% tolerance does not mean the plan cost is within 1% of its optimum. In the {{gap_n}} stored solves of the four Disruption Lab scenarios, the solver's own gap never exceeded {{gap_raw}}%, and every solve stopped by reaching the tolerance, well before its time limit. The gap in plan cost had a median of {{gap_med}}% and ranged from {{gap_min}}% to {{gap_max}}%. The largest values occur late in the day, when little cost is left to divide by: the {{gap_max}}% case is a difference of {{gap_abs}} delay minutes. Each value is an upper limit on the distance from the best plan. Earlier versions of this report quoted the solver's internal figure without this distinction. The correction changes how the gap is reported, and does not change any plan or simulated result.

**Known approximation.** Queueing is priced as a cost, and does not push back later legs inside the plan. The simulator does model that effect, so plans are scored on it.

# Results

## Four scenarios in detail

Each scenario uses the real timetable of 14 June 2024 with an assumed capacity cut. Atlanta falls from {{atl_cap}} to {{atl_low}} movements an hour for four hours, with {{atl_n}} flights in the simulated window. Every scenario is one random draw, so differences are illustrations and carry no confidence interval.

![Aircraft waiting for the hub runway. The shaded band is the capacity cut.](figures/queues.pdf)

{{scenario_table}}

The optimized plan had the lowest cost in {{wins}} of the four scenarios. Denver is the exception. The planner expected a closure of typical length, about four hours. Capacity returned after 90 minutes, and total cost was {{den_m}} against {{den_o}} for the original schedule. Extra delay did fall sharply, but {{den_c}} cancellations outweighed it at the assumed price. The value of the optimizer depends on knowing how long a disruption will last, which is where forecasting should help most.

## The price of recovery

Solving the Atlanta scenario 21 times with different prices on cancellations and queueing traces the trade-off between them.

![Each point is a feasible plan evaluated in the simulator. Efficiency is judged on delay, cancellations and circling together.](figures/pareto.pdf){width=68%}

## Eleven policies on held-out disruptions

Change in total cost against the original schedule, averaged over held-out disruptions, with 95% intervals that resample whole disruptions:

{{recovery_table}}

There were {{eps}} disruptions with {{reps}} shared random draws each. Three findings stand out.

**The optimizer works, but a simple rule costs less (H3 is not supported as stated).** The optimized plan cut extra delay from {{o_delay}} to {{m_delay}} hours and total cost by {{m_cost}} minutes, with {{m_canc}} cancellations on average. Serving arrivals first cut cost by {{a_cost}} minutes with no cancellations, even though it *added* {{a_delay}} hours of delay, because it nearly removes circling. The comparison is uneven in one respect: the rule acts at all 50 airports, while the optimizer plans only for the disrupted hub and leaves first come, first served in place elsewhere. The ranking also rests on a price. If a minute of circling costs less than about {{even}} minutes on the ground, the optimized plan becomes cheaper. The replays below combine the two ideas.

**Planning for uncertainty did not help (H4 is not supported).** Planning against sampled end times saved {{s_cost}} minutes, about the same as planning for the mean. The risk-averse version saved {{c_cost}}, with an interval that includes zero, because it cancelled {{c_canc}} flights on average.

**Knowing the end time is valuable.** The same optimizer with perfect information saved a further {{voi}} minutes per disruption. That further saving is an upper bound on what a better forecast of disruption length could add to this planner. With no forecast at all it saved only {{nf_cost}}.

Extreme waits fell. The 95th percentile runway wait dropped by {{p95a}} minutes from {{p95o}} (interval {{p95lo}} to {{p95hi}}), which is consistent with H7, although this compares against the original schedule and not against a plan that ignores queues.

## Main benchmark: {{b_n}} real capacity losses

**Experimental timeline.** Training, validation and evaluation use separate periods of the historical data:

{{b_time}}

**Setup.** When a queue is present, recorded movements show what an airport can actually handle. An event is a day on which a modeled airport stayed at or below 60% of its nominal rate for at least two hours while demand was high. The simulator uses the measured capacity, and the planner sees only a forecast of it. Settings were chosen on validation events, and the list of plans was fixed before any test event was scored. Every plan and the arrivals-first rule face the same {{b_reps}} random draws per event. Cost is weighted by estimated passengers.

The {{b_n}} events include all {{b_old}} events of the earlier benchmark described below. The other {{u_newn}} are at {{u_newair}} airports that no earlier recovery experiment used. The forecasting models were trained on data from all 50 modeled airports, so the new airports are new to the recovery tests and not to the forecasts.

\needspace{16\baselineskip}

**Three strategies.** The unrestricted plan may cancel any flight at the assumed price. The second may cancel at most 1% of the flights that use the affected airport. The third may cancel none. Changes are against arrivals first, with 95% intervals in brackets. Benefits are averages per event:

{{b_table}}

**The trade-off.** The lowest cost comes from cancelling about {{u_canc}} flights and {{u_pax}} passengers per event, which frees the runway for everyone else. Protecting scheduled flights gives up most of that gain. With no cancellations, the plan can only hold and move flights, and it still lowers cost by {{z_pct}}%. {{z_clear}}. It won {{z_win}}% of events.

**Averages and typical events.** Let $J^{\mathrm{rule}}_i$ and $J^{\mathrm{plan}}_i$ be the costs of event $i$. The aggregate change and the mean of the event-level changes are

$$\delta_{\mathrm{agg}}=\frac{\sum_i \left(J^{\mathrm{plan}}_i-J^{\mathrm{rule}}_i\right)}{\sum_i J^{\mathrm{rule}}_i},\qquad \delta_{\mathrm{mean}}=\frac{1}{n}\sum_i \frac{J^{\mathrm{plan}}_i-J^{\mathrm{rule}}_i}{J^{\mathrm{rule}}_i}.$$

The first gives severe events more weight. The second counts every event equally.

{{b_views}}

For the unrestricted plan, the costliest tenth of events produced {{u_sev}}% of the saving. Without them the aggregate gain falls to {{u_rest}}%. On a typical event the gain is {{u_med}}%.

**New airports.** The unrestricted plan cut cost by {{u_new}}% at the new airports against {{u_old}}% at the earlier ones, and won {{u_newwin}}% of the new events. The gain carries over, but it is about half as large. The zero-cancellation gain was similar in both groups.

**Uncertainty.** {{b_share}} of the {{b_n}} events share a day with another event. Intervals therefore resample whole days, with all events of a day kept together and each plan paired with the rule on the same draws.

**What added little.**

- *Disruption length (H6).* A survival model cut the average error in predicted disruption length by {{d_err}}%, from {{d_h}} to {{d_l}} minutes. Plans built on it cost only {{d_plan}}% less than plans built on historical averages, and {{d_worse}}% more than plans built on the capacity forecasts. Likewise, the graph network's capacity error was {{f_err}}% lower than a typical-recovery forecast, and its plans cost {{f_cost}}% less.
- *Scenarios (H4).* Planning for several futures changed cost by {{s_diff}}, or {{s_pct}}%. This is measurable but too small to matter. Weighting the worst cases changed it by a further {{ra_diff}}, which is no clear difference. H4 remains unsupported in practice.
- *Five airports at once.* Letting the planner act at five airports raised cost by {{v_diff}}, or {{v_pct}}%.

Perfect information about capacity would lower cost by a further {{f_or}}%.

**Limits of the limited plans.** Under the zero-cancellation limit, the solver found no plan within its time limit in {{l_none}}% of its solves, and the plan then follows the rule. In {{l_over}}% of solves the draft plan exceeded the limit, but the limit is enforced when flights are committed, and no flight was cancelled in any event.

## Splitting the problem: a preliminary test

H5 asks whether solving each airport community separately saves time at acceptable quality. We tried it on only {{h5_n}} events, with a target of {{h5_lim}} seconds per problem, so the result is inconclusive. Splitting was slower for all eight smaller problems. On the two largest it was faster, {{h5_20}} seconds at 20 airports and {{h5_50}} at 50, where solving the whole problem found a plan in only {{h5_found}}% of cases. Plan cost ranged from {{h5_best}}% lower to {{h5_worst}}% higher than the whole problem. Four events cannot establish that the method scales.

## Earlier benchmark: {{rp_n}} real capacity losses

These results are kept unchanged. They compare more forecasting methods, with {{rp_reps}} random draws per event and settings chosen in an earlier search, so they differ slightly from the main benchmark on the same events.

**Setup.** When a queue is present, recorded movements show what an airport can actually handle. We call the ratio of those movements to nominal capacity the realized capacity ratio, and treat an airport without a long queue as unconstrained. An event is a day on which one of the 15 busiest airports stayed at or below 60% for at least two hours while demand was high. This gives {{rp_n}} events on {{rp_days}} separate days in the test period, with {{rp_reps}} shared random draws each. The queue price and the forecaster were chosen on {{rp_val}} validation events. The simulator uses the measured capacity. The planner sees only a forecast of it for the next eight hours, renewed every two hours, and flights are weighted by estimated passengers.

Except where noted, every optimized plan keeps the arrivals-first rule and adds planned holds, moves and cancellations at the affected airport.

{{rp_table}}

**The combination beats the rule.** With the graph network forecast, which had the lowest validation error, cost fell by {{rp_pct}}% against arrivals first ({{rp_lo}}% to {{rp_hi}}%) and by {{rp_opct}}% against the original schedule. Passenger delay on operated flights fell by {{rp_pdel}}% against the rule. The price was {{rp_canc}} cancelled flights and about {{rp_pcanc}} cancelled passengers per event. The plan won in {{rp_win}}% of events, so the rule alone was better in more than a quarter. Together with the first round, this gives H3 partial support. Keeping the landing rule matters too: with the same forecast, it changed the optimizer's cost by {{rp_rule}}.

**Forecasts improve decisions.** Against planning with no forecast, the graph network changed cost by {{rp_none}}, and against a typical recovery by {{rp_clim}}. Perfect information would save a further {{rp_voi}} minutes.

**Accuracy and value are related, but not proportional (H6 is supported).**

{{rp_acc}}

The graph network's error is {{rp_rmse}}% lower than the typical recovery forecast, but its plans cost only {{rp_cpct}}% less. Persistence has the largest error of all and still gives better plans than assuming that capacity returns at once, because it errs on the side of caution. The learned models are nearly interchangeable. Removing the graph's edges changed cost by {{rp_edges}} in the graph's favor, which is measurable but very small.

**Scenarios again made no clear difference.** Planning against eight forecast scenarios changed cost by {{rp_scen}}. This agrees with the main benchmark.

**Counting passengers matters.** Against treating all flights equally, passenger weights changed cost by {{rp_w}} and spared about {{rp_wpax}} passengers per event a cancellation.

The median solve took at most {{rp_mids}} seconds for any policy, and the slowest took {{rp_slow}} seconds.

## Estimated economic impact

**Purpose.** This section expresses the replay results as the value of passenger time. It was calculated after the experiments. It did not influence any plan, score or choice of model, and the optimizer's objective is unchanged.

**Value of time.** The FAA's benefit-cost guidance [12] gives {{ec_v}} per passenger-hour for intercity air and high-speed rail travel, averaged over trip purposes, with a range of {{ec_lo}} to {{ec_hi}} (Appendix F, Table F-2). These are mid-{{ec_year}} dollars. All amounts below stay in {{ec_year}} dollars, with no inflation adjustment.

**Method.** Let $H_b$ and $H_o$ be passenger delay hours per event under the baseline and the optimized plan, $N_b$ and $N_o$ the cancelled passenger movements, $V_t$ the value of an hour, and $T_c$ the hours a cancellation is assumed to cost each passenger. Then

$$\Delta H_p = H_b-H_o,\qquad \Delta N_c = N_o-N_b,$$

$$B_{\mathrm{gross}} = V_t\,\Delta H_p,\qquad C_{\mathrm{cancel}} = V_t\,T_c\,\Delta N_c,\qquad B_{\mathrm{net}} = V_t\left(\Delta H_p-T_c\,\Delta N_c\right).$$

Positive values are benefits and negative values are losses. We set $T_c$ to {{b_t}} hours, the same 240 minutes the optimizer uses.

**What the inputs mean.** Passenger delay hours are estimated passengers times hours of late arrival, summed over flights that operated and averaged over draws and events. A cancelled flight adds nothing to them, so its passengers are charged only once, through $T_c$. Plans that cancel therefore serve different sets of flights. Late arrival already includes circling. The combined cost is not converted to dollars, because it mixes lateness, circling and an assumed cancellation price. Counts are passenger movements, not unique people.

**Zero cancellations.** Here $\Delta N_c=0$, so $T_c$ plays no part. The plan avoided {{z_dh}} passenger hours of delay per event, an estimated benefit of {{z_net}} (95% interval {{z_netci}}). The median event gained {{z_netmed}}. This is the firmest estimate, because it rests only on simulated delay and the FAA value of time.

**At most 1% cancelled.** The net benefit was {{o_net}} per event ({{o_netci}}). It would reach zero only if each cancelled passenger lost {{o_even}} hours.

**Unrestricted.** The gross benefit was {{u_dh}} hours, or {{u_gross}}. The estimated cancellation burden was {{u_pax}} movements, or {{u_burden}}. The net benefit was {{u_net}} per event ({{u_netci}}), with a median of {{u_netmed}}. It depends strongly on $T_c$. In millions of {{ec_year}} dollars per event:

{{b_sens}}

It is zero at

$$T_{\text{break-even}}=\frac{\Delta H_p}{\Delta N_c}={{u_even}}\ \text{hours}.$$

**The assumption matters.** Four hours is not an FAA figure and not an observed delay. Sherry and others [13] estimated {{ec_h07}} hours for passengers on cancelled flights in 2007 and {{ec_h08}} in 2008, with rebooking capped at 15 hours. At those values the unrestricted result would be {{u_n07}} and {{u_n08}} per event. Barnhart and others [14] report {{ec_hd}} hours per disrupted passenger in 2007, which would give {{u_nd}}. These are older national averages, not measurements of the events replayed here. The benefit of cancelling therefore depends on quick rebooking. The zero-cancellation benefit does not.

**No total across events.** We report averages per event only. {{b_share}} of the {{b_n}} events share a day with another, up to {{b_max}} on one day, and each replays {{b_sim}} hours of flights across the country. A sum would count the same flights and passengers many times. The events were also selected because capacity fell sharply, so the averages cannot be scaled to a year or to the country.

**Earlier benchmark.** On the {{rp_n}} earlier events, the unrestricted plan with the graph network forecast had an estimated net benefit of {{ec_net}} per event, from {{ec_dh}} hours avoided and {{ec_dn}} more cancelled movements, and it would reach zero at {{ec_even}} hours. Other comparisons from that benchmark follow, in millions of {{ec_year}} dollars. The rows overlap and must not be added.

{{ec_comp}}

**Scope.** This is a modeled, counterfactual value of passenger time, not money saved by airlines. It leaves out airline operating costs, fuel, crews, maintenance, compensation, rebooking, hotels, missed connections and cargo.

# Observed disruption days

These are recorded outcomes, not simulations. Days run from 09:00 UTC. The FAA traced the first event to a damaged database file [11].

{{cases_table}}

# Negative results and corrections

- A simple arrivals-first rule had lower total cost than every usable optimized plan, under the assumed price of circling, when the disruptions were assumed and the plan did not use the rule.
- Scenario-based and risk-averse planning did not beat planning for the mean duration, and scenarios built from the learned forecast did not help either.
- The graph's edges improved decisions by well under one percent.
- A {{d_err}}% better prediction of disruption length did not bring correspondingly better plans.
- Planning for five airports at once was {{v_pct}}% worse than planning for one.
- Most of the unrestricted gain depends on cancellations. Without them it falls from {{u_pct}}% to {{z_pct}}%.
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

On public data, a modest integer program can shrink queues and delay after a capacity cut, mostly by keeping aircraft at the gate and cancelling a small share of flights. Landing arrivals first everywhere is simpler and scored better once circling is priced at twice the ground rate. Building the optimizer on top of that rule, with learned capacity forecasts, was better than either on real capacity losses, though not in every event and at the cost of cancellations. Network information improves congestion forecasts by a small but consistent amount. The optimizer's gain depends on a good estimate of when capacity returns. Learned forecasts provide part of it, and accuracy beyond a certain point adds little. On {{b_n}} events the combination cut cost by {{u_pct}}%, and by {{u_new}}% at airports that played no part in tuning. Most of that gain comes from cancelling flights. Without any cancellations, better timing alone cut cost by {{z_pct}}%, a small gain that is clearly above zero.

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
12. Federal Aviation Administration. *FAA Airport Benefit-Cost Analysis Guidance*, Appendix F, Table F-2, 2026. <{{ec_url}}>
13. L. Sherry, G. Calderon-Meza, L. Nath and D. Wang. Passenger trip delays: 2008 statistics. Center for Air Transportation Systems Research. <https://nextor.umd.edu/files/2019/03/2009_NAS_Sherry-15dzesu.pdf>
14. C. Barnhart, D. Fearing, S. Vanderboll, V. Vaze and C. Yan. Analysis of passenger delays and the tarmac delay rule. NEXTOR symposium, 2015. <https://nextor.umd.edu/files/2019/02/2015_NRS_Barnhart-2dwakqp.pdf>
