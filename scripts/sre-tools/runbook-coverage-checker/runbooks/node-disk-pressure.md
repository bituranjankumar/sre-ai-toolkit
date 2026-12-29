# NodeDiskPressure

**Severity:** warning  
**Team:** platform-engineering

## Symptoms
A node has crossed the disk pressure eviction threshold. Kubernetes may begin evicting pods.

## Investigation
1. SSH to the node or exec into a debug pod: find large directories with `du -sh /* 2>/dev/null | sort -rh | head -20`
2. Common culprits: container log accumulation (`/var/log/containers`), orphaned container layers, large emptyDir volumes.
3. Check eviction events: `kubectl get events --field-selector reason=Evicted -A`

## Resolution
- Log rotation: verify `logrotate` config is applied and recent.
- Orphaned images: `docker image prune -f` or `crictl rmi --prune` (containerd).
- If over 90% full, cordon the node immediately: `kubectl cordon <node>` and drain non-critical pods.
