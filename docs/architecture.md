# Architecture

This document describes the architecture of the `kubernetes-crashloopbackoff-demo`
troubleshooting lab I built.

## Overview

The lab runs a minimal Python **Flask** web application inside a Kubernetes
cluster. I deliberately misconfigured the application so that it enters a
`CrashLoopBackOff` state, which lets me (and anyone following along) practice a
realistic troubleshooting workflow.

## Components

| Component        | Kubernetes Object | Purpose                                                   |
| ---------------- | ----------------- | --------------------------------------------------------- |
| Namespace        | `Namespace`       | Isolates all demo resources under `crashloop-demo`.       |
| Application Pods | `Deployment`      | Runs 2 replicas of the Flask container.                   |
| Networking       | `Service`         | Exposes the pods internally via a `ClusterIP` on port 80. |

## Request Flow (when healthy)

1. A client (or another pod) sends an HTTP request to the `hello-flask` Service.
2. The Service load-balances the request to a healthy `hello-flask` pod.
3. The Flask app handles `GET /` and responds with `Hello from Kubernetes`.
4. Kubernetes uses the `/healthz` endpoint for readiness and liveness probes.

## Architecture Diagram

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

## Failure Mode (the intentional bug)

```mermaid
sequenceDiagram
    participant K as Kubelet
    participant C as Container (Flask)
    K->>C: Start container
    C->>C: Read APP_PORT from env
    Note over C: APP_PORT is missing<br/>(deployment sets APPLICATION_PORT)
    C->>C: int(None) raises TypeError
    C-->>K: Exit code 1
    K->>C: Restart (backoff increases)
    Note over K,C: Repeated restarts => CrashLoopBackOff
```

## Configuration Contract

The application expects the following environment variable:

| Variable   | Required | Description                        |
| ---------- | -------- | ---------------------------------- |
| `APP_PORT` | Yes      | TCP port the Flask app listens on. |

I intentionally made the Deployment manifest provide `APPLICATION_PORT` instead
of `APP_PORT`, which breaks this contract. See
[root-cause-analysis.md](root-cause-analysis.md) for the details of how I traced
and fixed it.
