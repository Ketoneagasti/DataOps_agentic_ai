function median(values) {
  const sorted = values.sort((a,b) => a-b);
  const mid = Math.floor(sorted.length/2);
  return (sorted[mid] + sorted[Math.floor((sorted.length-1)/2)]) / 2;
}

export function predict(observations, now) {
  const warnings = [], history = [];
  for (const task of ["extract_inventory","transform_inventory","load_inventory","validate_inventory"]) {
    const samples = observations.filter(o => o.task === task && !o.run.startsWith("heal__"))
      .map(o => ({...o, at: o.time ? Date.parse(o.time) : o.start}))
      .filter(o => o.at <= now).sort((a,b) => b.at - a.at);
    const recent = samples.filter(o => o.state).slice(0,5);
    const failed = recent.filter(o => o.state === "failed").length;
    const last = samples[0];
    history.push({task, failed, total:recent.length, latest:last?.at});
    if (!last) continue;
    const warn = (kind, evidence, check, source = last) => warnings.push({
      task, run:source.run, at:source.at, kind, evidence, check,
      historical: now-source.at > 86400000
    });
    if (recent.length >= 3 && failed >= 3 && recent[0].state === "failed")
      warn("Repeat failure risk", failed+" of the last "+recent.length+" completed attempts failed across distinct runs.",
        "Check the last failure and verify the fix before the next run.", recent[0]);
    if (Number(last.attempt) >= 3)
      warn("Repeated retries", "Latest attempt number is "+last.attempt+".", "Check dependency availability and retry limits.");
    const prior = samples.slice(1).filter(o => o.state === "success").slice(0,15);
    const volumes = prior.map(o => o.records).filter(Number.isFinite);
    if (volumes.length >= 3 && last.records < median(volumes)*0.7)
      warn("Low inventory volume", last.records+" records vs a median of "+median(volumes)+" across "+volumes.length+" earlier successes.",
        "Verify upstream file completeness before consuming the data.");
    const durations = prior.map(o => o.at-o.start).filter(ms => ms > 0);
    const duration = (last.state ? last.at : now)-last.start;
    if (durations.length >= 3 && duration > Math.max(1000, 2*median(durations)) &&
        (last.state || duration < 3600000))
      warn(last.state ? "Slow execution" : "Possible stall",
        Math.round(duration)+" ms since start vs a median of "+Math.round(median(durations))+" ms across "+durations.length+" earlier successes.",
        "Verify task state in Airflow and check resource contention.");
  }
  return {warnings, history};

}

