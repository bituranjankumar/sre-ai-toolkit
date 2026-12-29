# PodCrashLoopBackOff

**Severity:** warning  
**Team:** platform-engineering

## Symptoms
A pod is restarting repeatedly. `kubectl get pods` shows `CrashLoopBackOff` in the STATUS column.

## Investigation
1. Check pod logs: `kubectl logs <pod> -n <namespace> --previous`
2. Describe pod for events: `kubectl describe pod <pod> -n <namespace>`
3. Check if an OOMKill is the cause — look for `OOMKilled` in the describe output.

## Resolution
- OOMKill: adjust resource limits in the deployment manifest.
- Application crash: check app logs for the root cause exception and escalate to the owning team.
- Image pull issue: verify the image tag exists and the node has pull credentials.
