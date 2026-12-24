# Phase 1 audit

Baseline: commit `51edb05`, which holds the published Phase 1 results, their configuration and the import checksum.

This audit reads the code and the published Phase 1 numbers. Where a claim needs an experiment, the experiment is named and
the result is reported in the research report, not here.

| # | Question | Finding | Class |
|---|---|---|---|
| 1 | Why does arrivals first beat the optimizer on cost? | Circling is scored at twice a ground minute, and the rule removes most circling at all 50 airports. The Phase 1 optimizer planned one airport and served its queues first come, first served. | Evaluation limitation |
| 2 | Why so many cancellations? | A cancellation costs 240 minutes in both plan and score. Once a hub is several hours behind, that is cheaper than the delay it prevents. The plan also added a convex delay term, so a wait near three hours already cost more than cancelling. | Modeling limitation |
| 3 | Why does perfect information lose to arrivals first? | The oracle knows the capacity profile but still used the hub-only, first come, first served setup. It cannot express the rule's decisions, so it is a benchmark and not a bound. | Expected behavior |
| 4 | Why little gain from scenarios? | Scenarios varied only the end time of one cut. Replanning every two hours corrects most of that error anyway. | Modeling limitation |
| 5 | Why does CVaR cancel more? | It weights long durations, and cancelling is the only irreversible hedge. | Expected behavior |
| 6 | Why does persistence recover its queue fast? | It assumes the cut never ends, so it cancels until the queue is small. The queue recovers because the demand is gone. | Expected behavior |
| 7 | How can excess delay be negative? | It subtracts the reference delay of all flights, including flights the plan cancelled. excess = (delay change on flights flown in both runs) - (reference delay of cancelled flights). The second part can exceed the first. | Evaluation limitation |
| 8 | Are plan and score aligned? | No. The plan used d + d^2 / 480. The score is linear. | Implementation defect, now optional and tested |
| 9 | Are cancellations priced through the rotation? | Only for later legs inside the planning window. Legs beyond it were cancelled in the simulator without being priced. | Implementation defect, fixed |
| 10 | Do aircraft held elsewhere leave the recovery metric? | Yes. The hub queue counts only aircraft at the hub. | Evaluation limitation, new backlog metric added |
| 11 | Are unfinished flights handled? | They are counted and reported. Published runs had none. | No defect |
| 12 | Does the optimizer have a smaller scope? | Yes: one airport, against 50 for the dispatch rules. | Evaluation limitation, matched groups added |
| 13 | Same information and constraints? | Same flights, draws and constraints. Different scope and dispatch rule. | Evaluation limitation |
| 14 | Were learned forecasts used? | No. Phase 1 used the mean past duration. | Modeling limitation, now connected |
| 15 | Are scenarios calibrated? | Durations came from history. Cut sizes were assumed. | Modeling limitation, replays now use measured throughput |
| 16 | Does the horizon affect recovery? | Observation runs 12 hours past the last departure. A run still congested then was reported as recovered. | Evaluation limitation, censoring now flagged |
| 17 | Are downstream effects included? | Through aircraft rotations, yes. Crews, passengers and swaps are not modeled. | Modeling limitation |
| 18 | Is congestion pushed elsewhere? | It can be, through gate holds at other airports. | Evaluation limitation, network recovery added |

## A defect found during Phase 2 development

The emergency slack that keeps a capped plan feasible let a few cancellations through a zero limit. Limits are now enforced when
decisions are committed, and any plan that needed slack is reported.
