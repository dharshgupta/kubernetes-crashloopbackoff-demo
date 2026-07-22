# Troubleshooting Guide: CrashLoopBackOff

This guide explains how I diagnose and resolve a Kubernetes pod stuck in
`CrashLoopBackOff`, using this repository as a worked example.

## What does CrashLoopBackOff mean?

`CrashLoopBackOff` is **not** an error in itself — it is a *status* that
Kubernetes reports when a container **starts, crashes, and is restarted
repeatedly**. After each crash, the kubelet waits before restarting the
container, and this wait time grows exponentially (10s, 20s, 40s, ... up to a
cap of 5 minutes). The "back-off" refers to this increasing delay.

In short: the container keeps dying shortly after it starts, and Kubernetes
keeps trying to bring it back.

## Common reasons

| Category            | Examples                                                              |
| ------------------- | -------------------------------------------------------------------- |
| Application error   | Unhandled exception on startup, failed assertion, panic.            |
| Missing config      | Required environment variable / config file / secret not provided.  |
| Wrong config value  | Bad port, malformed connection string, invalid credentials.         |
| Dependency failure  | Database or upstream service unreachable at startup.                 |
| Bad command / entrypoint | Wrong `CMD`/`ENTRYPOINT`, binary not found, permission denied. |
| Resource limits     | Container OOMKilled because memory limit is too low.                |
| Failing probes      | Liveness probe repeatedly fails and Kubernetes restarts the pod.    |

In **this lab**, the cause is a **missing required environment variable**
(`APP_PORT`), because I made the Deployment supply the wrong key
(`APPLICATION_PORT`).

## How I investigate

I follow this order — from broad to specific:

### 1. See the pod status

```bash
kubectl get pods -n crashloop-demo
```

Expected output (abbreviated):

```
NAME                            READY   STATUS             RESTARTS   AGE
hello-flask-6d8f7c9b4d-abcde    0/1     CrashLoopBackOff   4          2m
hello-flask-6d8f7c9b4d-fghij    0/1     CrashLoopBackOff   4          2m
```

Key signals: `READY 0/1`, `STATUS CrashLoopBackOff`, and a climbing
`RESTARTS` count.

### 2. Describe the pod (read the Events)

```bash
kubectl describe pod -n crashloop-demo -l app=hello-flask
```

Look at the `State`, `Last State`, `Exit Code`, and the `Events` section:

```
    Last State:     Terminated
      Reason:       Error
      Exit Code:    1
...
Events:
  Type     Reason     Age                 From     Message
  ----     ------     ----                ----     -------
  Normal   Pulled     ...                 kubelet  Container image "hello-flask:latest" already present on machine
  Normal   Created    ...                 kubelet  Created container hello-flask
  Normal   Started    ...                 kubelet  Started container hello-flask
  Warning  BackOff    ...                 kubelet  Back-off restarting failed container
```

`Exit Code: 1` tells you the process died on its own (application error), rather
than being OOMKilled (`Exit Code: 137`).

### 3. Read the logs (the smoking gun)

```bash
kubectl logs -n crashloop-demo -l app=hello-flask
```

If the pod already restarted, I inspect the **previous** container instance:

```bash
kubectl logs -n crashloop-demo <pod-name> --previous
```

Expected output:

```
Traceback (most recent call last):
  File "/app/app.py", line 55, in <module>
    PORT = get_port()
           ^^^^^^^^^^^
  File "/app/app.py", line 38, in get_port
    return int(raw_port)
           ^^^^^^^^^^^^^
TypeError: int() argument must be a string, a bytes-like object or a real number, not 'NoneType'
```

This clearly shows the application crashed because `APP_PORT` was `None`.

### 4. Confirm the environment inside the pod (optional)

Because the pod crashes immediately, you usually cannot `exec` into it. Instead,
I inspect what the Deployment injects:

```bash
kubectl get deployment hello-flask -n crashloop-demo -o yaml | grep -A3 env:
```

You will see `APPLICATION_PORT` — not `APP_PORT` — confirming the mismatch.

## Root Cause

The application reads its port from the environment variable `APP_PORT`, but the
Deployment sets `APPLICATION_PORT`. Since `APP_PORT` is never defined,
`os.environ.get("APP_PORT")` returns `None`, and `int(None)` raises a
`TypeError`, crashing the process on every start.

## Resolution

I edit `k8s/deployment.yaml` and rename the environment variable key from
`APPLICATION_PORT` to `APP_PORT`:

```yaml
          env:
            - name: APP_PORT     # was: APPLICATION_PORT
              value: "5000"
```

Then I apply the fix and let Kubernetes roll out new pods:

```bash
kubectl apply -f k8s/deployment.yaml
kubectl rollout status deployment/hello-flask -n crashloop-demo
```

Then I verify the pods are now healthy:

```bash
kubectl get pods -n crashloop-demo
```

Expected output:

```
NAME                            READY   STATUS    RESTARTS   AGE
hello-flask-7c5b9d4f8a-klmno    1/1     Running   0          30s
hello-flask-7c5b9d4f8a-pqrst    1/1     Running   0          30s
```

Confirm the app responds:

```bash
kubectl port-forward -n crashloop-demo svc/hello-flask 8080:80
# In another terminal:
curl http://localhost:8080/
# -> Hello from Kubernetes
```

## Lessons Learned

- **`CrashLoopBackOff` is a symptom, not a root cause.** Always read the logs
  (`kubectl logs --previous`) to find the actual error.
- **Exit codes matter.** `1` = application error, `137` = OOMKilled,
  `143` = terminated by SIGTERM.
- **Configuration contracts must match.** The name of an environment variable is
  part of the interface between the app and its deployment. A single typo breaks
  it.
- **Fail loudly and early.** The app crashes immediately on missing config,
  which makes the problem obvious instead of surfacing later in production.
- **Prefer safe defaults or explicit validation.** Validating required
  configuration at startup with a clear error message (e.g. "APP_PORT is
  required") makes diagnosis even faster.
