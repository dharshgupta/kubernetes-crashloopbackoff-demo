# Root Cause Analysis (RCA)

## Summary

| Field            | Detail                                                                 |
| ---------------- | --------------------------------------------------------------------- |
| **Title**        | Flask pods stuck in CrashLoopBackOff due to missing `APP_PORT`         |
| **Severity**     | High (application completely unavailable)                              |
| **Status**       | Resolved                                                               |
| **Component**    | `hello-flask` Deployment in namespace `crashloop-demo`                 |
| **Detection**    | `kubectl get pods` showed `CrashLoopBackOff`                           |

## Impact

All replicas of the `hello-flask` application failed to start. The Service had
no healthy endpoints, so no traffic could be served. Availability was 0%.

## Timeline

1. I ran `kubectl apply -f k8s/`, which created the Namespace, Deployment, and Service.
2. Within seconds, both pods entered `CrashLoopBackOff`.
3. `kubectl describe pod` showed me `Exit Code: 1` and `Back-off restarting failed container`.
4. `kubectl logs --previous` revealed a `TypeError` from `int(None)`.
5. When I inspected the Deployment env vars, I found the misnamed key.

## What happened (technical detail)

The application in [`app.py`](../app.py) resolves its listening port at startup:

```python
raw_port = os.environ.get("APP_PORT")  # returns None if unset
return int(raw_port)                    # int(None) -> TypeError
```

The Deployment in [`k8s/deployment.yaml`](../k8s/deployment.yaml) provided the
environment variable under the **wrong key** (which I set on purpose for this
lab):

```yaml
env:
  - name: APPLICATION_PORT   # <-- wrong; app reads APP_PORT
    value: "5000"
```

Because `APP_PORT` was never set inside the container:

- `os.environ.get("APP_PORT")` returned `None`.
- `int(None)` raised `TypeError`.
- The Python process exited with code `1` during module import.
- The kubelet restarted the container, which crashed again.
- After repeated failures, Kubernetes reported `CrashLoopBackOff`.

## Root Cause

**Configuration contract mismatch.** The environment variable name expected by
the application (`APP_PORT`) did not match the name provided by the Deployment
(`APPLICATION_PORT`). This is a classic naming typo in the deployment manifest.

## Resolution

I renamed the environment variable key in the Deployment from `APPLICATION_PORT`
to `APP_PORT`:

```diff
       env:
-        - name: APPLICATION_PORT
+        - name: APP_PORT
           value: "5000"
```

Then re-applied and verified:

```bash
kubectl apply -f k8s/deployment.yaml
kubectl rollout status deployment/hello-flask -n crashloop-demo
kubectl get pods -n crashloop-demo
```

The pods transitioned to `Running` with `0` restarts, and `GET /` returned
`Hello from Kubernetes`.

## Detection & Diagnosis Commands

These are the commands I used to detect and diagnose the issue:

```bash
kubectl get pods -n crashloop-demo
kubectl describe pod -n crashloop-demo -l app=hello-flask
kubectl logs -n crashloop-demo <pod-name> --previous
kubectl get deployment hello-flask -n crashloop-demo -o yaml | grep -A3 env:
```

## Preventive Actions

- **Validate configuration at startup** with an explicit, human-friendly error
  (e.g. raise `RuntimeError("APP_PORT environment variable is required")`)
  instead of a raw `TypeError`.
- **Add a sensible default** where safe (e.g. default the port to `5000`).
- **Lint / validate manifests** in CI so env var names are checked against a
  known schema.
- **Use a ConfigMap** as a single source of truth for configuration keys to
  reduce copy/paste typos.
- **Add smoke tests** in CI that build the image and run the container to catch
  startup crashes before deployment.

## Lessons Learned

- A `CrashLoopBackOff` almost always has its answer in the container logs —
  especially the logs of the *previous* (crashed) instance. That's where I found
  mine.
- Environment variable names are part of your application's public interface;
  I now treat renames as breaking changes.
- Failing fast on invalid configuration turned what could have been an ambiguous
  outage into a five-minute fix.
