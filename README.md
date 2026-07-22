# kubernetes-crashloopbackoff-demo

A hands-on troubleshooting lab that demonstrates how to diagnose and fix a
Kubernetes pod stuck in **`CrashLoopBackOff`**, using a very small Python Flask
application.

I intentionally misconfigured the application: the Deployment supplies the
**wrong environment variable name**, so the app crashes on startup and
Kubernetes restarts it repeatedly. In this lab I reproduce the failure,
investigate it with standard `kubectl` commands, identify the root cause, fix
it, and verify the recovery — and I walk you through exactly how I did each step.

---

## Project Overview

- **Language / Framework:** Python 3.12 + Flask
- **Endpoint:** `GET /` returns `Hello from Kubernetes`
- **Health endpoint:** `GET /healthz` returns `ok`
- **The bug:** The app reads its port from `APP_PORT`, but the Deployment sets
  `APPLICATION_PORT`. Because `APP_PORT` is undefined, `int(None)` raises a
  `TypeError` on startup → the container crashes → `CrashLoopBackOff`.

I built this around one of the most common real-world Kubernetes failures I've
seen: a configuration contract mismatch between an application and its manifest.

---

## Architecture

```mermaid
flowchart TD
    Client[Client / curl / port-forward]
    subgraph Cluster[Kubernetes Cluster]
        subgraph NS[Namespace: crashloop-demo]
            SVC[Service: hello-flask ClusterIP:80]
            subgraph Deploy[Deployment: hello-flask replicas=2]
                P1[Pod: hello-flask-1 :5000]
                P2[Pod: hello-flask-2 :5000]
            end
        end
    end

    Client -->|HTTP GET /| SVC
    SVC -->|targetPort 5000| P1
    SVC -->|targetPort 5000| P2
```

I've written a detailed architecture description (including the failure sequence
diagram) in [docs/architecture.md](docs/architecture.md).

---

## Folder Structure

```
kubernetes-crashloopbackoff-demo/
├── README.md                  # This file
├── LICENSE                    # MIT license
├── .gitignore                 # Ignore rules
├── Dockerfile                 # Container image definition
├── requirements.txt           # Python dependencies
├── app.py                     # Minimal Flask application (contains the trigger)
├── k8s/
│   ├── namespace.yaml         # crashloop-demo namespace
│   ├── deployment.yaml        # Deployment with the INTENTIONAL bug
│   └── service.yaml           # ClusterIP service
├── docs/
│   ├── architecture.md        # Architecture + diagrams
│   ├── troubleshooting.md     # Full CrashLoopBackOff troubleshooting guide
│   └── root-cause-analysis.md # RCA of the intentional bug
└── images/
    └── placeholder.txt        # Placeholder for screenshots/diagrams
```

---

## Prerequisites

- A running Kubernetes cluster (e.g. [minikube](https://minikube.sigs.k8s.io/),
  [kind](https://kind.sigs.k8s.io/), Docker Desktop, or a cloud cluster)
- `kubectl` configured to talk to the cluster
- Docker (to build the image)

---

## How I Build the Docker Image

```bash
# From the repository root
docker build -t hello-flask:latest .
```

If you are using **minikube**, build the image inside minikube's Docker daemon
so the cluster can find it without a registry:

```bash
eval $(minikube docker-env)
docker build -t hello-flask:latest .
```

If you are using **kind**, load the image into the cluster:

```bash
kind load docker-image hello-flask:latest
```

For a real registry, tag and push it, then update `image:` in
`k8s/deployment.yaml`:

```bash
docker tag hello-flask:latest <your-registry>/hello-flask:latest
docker push <your-registry>/hello-flask:latest
```

---

## How I Deploy

I apply the manifests in order (or all at once):

```bash
kubectl apply -f k8s/namespace.yaml
kubectl apply -f k8s/deployment.yaml
kubectl apply -f k8s/service.yaml

# Or apply the whole directory:
kubectl apply -f k8s/
```

### Useful kubectl commands

```bash
kubectl get all -n crashloop-demo
kubectl get pods -n crashloop-demo -w      # watch pods change state
```

---

## Expected: CrashLoopBackOff

Shortly after I deploy, the pods enter `CrashLoopBackOff`:

```bash
kubectl get pods -n crashloop-demo
```

```
NAME                            READY   STATUS             RESTARTS   AGE
hello-flask-6d8f7c9b4d-abcde    0/1     CrashLoopBackOff   4          2m
hello-flask-6d8f7c9b4d-fghij    0/1     CrashLoopBackOff   4          2m
```

This is the expected, intentional behavior — now let me troubleshoot it.

---

## How I Troubleshoot

### 1. `kubectl get pods` — spot the failing pods

```bash
kubectl get pods -n crashloop-demo
```

Look for `STATUS: CrashLoopBackOff`, `READY: 0/1`, and a rising `RESTARTS`
count.

### 2. `kubectl describe pod` — read the Events and exit code

```bash
kubectl describe pod -n crashloop-demo -l app=hello-flask
```

Key fields:

```
    Last State:     Terminated
      Reason:       Error
      Exit Code:    1
...
Events:
  Warning  BackOff  ...  kubelet  Back-off restarting failed container
```

`Exit Code: 1` means the application crashed itself (not OOMKilled, which would
be `137`).

### 3. `kubectl logs` — find the actual error

```bash
# Current instance:
kubectl logs -n crashloop-demo -l app=hello-flask

# If it already restarted, view the previous (crashed) instance:
kubectl logs -n crashloop-demo <pod-name> --previous
```

Expected log output:

```
Traceback (most recent call last):
  File "/app/app.py", line 55, in <module>
    PORT = get_port()
  File "/app/app.py", line 38, in get_port
    return int(raw_port)
TypeError: int() argument must be a string, a bytes-like object or a real number, not 'NoneType'
```

---

## How I Identify the Root Cause

The traceback shows `int(None)` failing inside `get_port()`. That tells me
`os.environ.get("APP_PORT")` returned `None`, i.e. **`APP_PORT` is not set**.

I confirm what the Deployment actually injects:

```bash
kubectl get deployment hello-flask -n crashloop-demo -o yaml | grep -A3 env:
```

```yaml
        env:
        - name: APPLICATION_PORT   # <-- WRONG KEY
          value: "5000"
```

**Root cause:** The app reads `APP_PORT`, but the Deployment sets
`APPLICATION_PORT`. The environment variable name doesn't match the
application's configuration contract.

I've written up the full analysis in
[docs/root-cause-analysis.md](docs/root-cause-analysis.md).

---

## How I Fix It

I edit [k8s/deployment.yaml](k8s/deployment.yaml) and rename the env var key:

```diff
       env:
-        - name: APPLICATION_PORT
+        - name: APP_PORT
           value: "5000"
```

Then I re-apply the Deployment and wait for the rollout:

```bash
kubectl apply -f k8s/deployment.yaml
kubectl rollout status deployment/hello-flask -n crashloop-demo
```

---

## Verification After Fix

I check the pods are healthy:

```bash
kubectl get pods -n crashloop-demo
```

```
NAME                            READY   STATUS    RESTARTS   AGE
hello-flask-7c5b9d4f8a-klmno    1/1     Running   0          30s
hello-flask-7c5b9d4f8a-pqrst    1/1     Running   0          30s
```

Then I test the endpoint through the Service:

```bash
kubectl port-forward -n crashloop-demo svc/hello-flask 8080:80
# In another terminal:
curl http://localhost:8080/
# -> Hello from Kubernetes
```

---

## Cleanup

```bash
kubectl delete -f k8s/
# or delete the whole namespace:
kubectl delete namespace crashloop-demo
```

---

## Documentation

- [docs/beginners-guide.md](docs/beginners-guide.md) — **new to these tools? start here** (explains everything from scratch)
- [docs/architecture.md](docs/architecture.md) — architecture and diagrams
- [docs/troubleshooting.md](docs/troubleshooting.md) — full CrashLoopBackOff guide
- [docs/root-cause-analysis.md](docs/root-cause-analysis.md) — RCA of the bug

## License

Released under the [MIT License](LICENSE).
