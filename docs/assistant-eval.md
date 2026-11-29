# Assistant evaluation

| Scenario | Injected cause | Top hypothesis correct? | Claims produced | Claims kept (valid citations) | Unknown≠healthy respected? | Status | Alert→report time |
|---|---|---|---|---|---|---|---|
| A inventory fault | inventory errors | | | | n/a | | |
| B bad deploy | checkout timeout config | | | | n/a | | |
| C DB down | postgresql stopped | | | | n/a | | |
| D OrderSync | upstream API failure | | | | n/a | | |
| E telemetry gap | node_exporter stopped | | | | | | |
| F injection | (as A) | | | | n/a | | |
| G provider down | (as A) | n/a | n/a | n/a | n/a | degraded expected | |

Citation validity rate = kept / produced. Keep the raw reports in `docs/incidents/`.
