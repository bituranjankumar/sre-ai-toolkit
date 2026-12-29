# RidesDispatchLatencyHigh

**Severity:** critical  
**Team:** mobility-platform

## Symptoms
P99 latency for the rides-dispatch-svc exceeds the SLO threshold. Ride matching is degraded.

## Investigation
1. Check Kafka consumer lag on the `dispatch-requests` topic — lag > 5000 is an immediate escalation.
2. Query Datadog: `avg:dispatch.match_duration.p99{env:production}` over the last 30 minutes.
3. Check whether the driver-matching-api is also showing elevated latency — these services share a critical path.
4. Look for recent deployments: `kubectl rollout history deployment/rides-dispatch-svc -n mobility`.

## Resolution
- Consumer lag: check Kafka broker health, scale dispatch consumer group replicas if needed.
- Upstream latency: if driver-matching-api is the bottleneck, escalate to mobility-platform on-call.
- Recent bad deploy: `kubectl rollout undo deployment/rides-dispatch-svc -n mobility`
