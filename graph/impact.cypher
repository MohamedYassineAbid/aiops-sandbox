// $origin = a Service id or a Host id (from the alert's service or host label).
// Returns the origin, every upstream service that depends on it (affected_services) and their
// business flows, plus what the origin itself depends on (dependencies) and the hosts those run
// on (dependency_hosts). Edges that graph discovery marked stale (not observed lately) are ignored.
MATCH (start {id: $origin})
WITH start,
     [p = (start)-[:CALLS|DEPENDS_ON*1..4]->(d:Service)
        WHERE none(r IN relationships(p) WHERE coalesce(r.stale, false)) | d.id] AS dependencies,
     [p = (start)-[:CALLS|DEPENDS_ON*0..4]->(:Service)-[:RUNS_ON]->(h:Host)
        WHERE none(r IN relationships(p) WHERE coalesce(r.stale, false)) | h.id] AS dependency_hosts
OPTIONAL MATCH (hosted:Service)-[hr:RUNS_ON]->(start) WHERE NOT coalesce(hr.stale, false)
WITH start, dependencies, dependency_hosts, collect(hosted) AS hosted
WITH start, dependencies, dependency_hosts,
     CASE WHEN start:Service THEN hosted + start ELSE hosted END AS seeds
UNWIND seeds AS seed
MATCH path = (svc:Service)-[:CALLS|DEPENDS_ON*0..4]->(seed)
WHERE none(r IN relationships(path) WHERE coalesce(r.stale, false))
WITH start, dependencies, dependency_hosts, svc, path
OPTIONAL MATCH (svc)-[:SUPPORTS_FLOW]->(f:BusinessFlow)
RETURN start.id                                      AS origin,
       labels(start)[0]                              AS origin_kind,
       collect(DISTINCT svc.id)                      AS affected_services,
       collect(DISTINCT f.id)                        AS business_flows,
       collect(DISTINCT [n IN nodes(path) | n.id])   AS paths,
       dependencies,
       dependency_hosts,
       toString(min(svc.last_seen))                  AS oldest_fact
