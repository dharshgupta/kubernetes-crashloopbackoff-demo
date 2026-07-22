# Beginner's Guide: Understanding This Project From Start to Finish

Welcome! I wrote this guide for someone who is **completely new** to the tools
and technologies I used in this project. I assume no prior experience with
Docker, Kubernetes, or Flask. By the end, you will understand *what* each piece
is, *why* I included it, and *how* they fit together to demonstrate a real
Kubernetes troubleshooting scenario.

Read this from top to bottom — each section builds on the previous one.

---

## Table of Contents

1. [What is this project, in plain English?](#1-what-is-this-project-in-plain-english)
2. [The technologies used (explained simply)](#2-the-technologies-used-explained-simply)
3. [How all the files fit together](#3-how-all-the-files-fit-together)
4. [Walkthrough: the application code (`app.py`)](#4-walkthrough-the-application-code-apppy)
5. [Walkthrough: packaging with Docker (`Dockerfile`)](#5-walkthrough-packaging-with-docker-dockerfile)
6. [Walkthrough: running on Kubernetes (the `k8s/` folder)](#6-walkthrough-running-on-kubernetes-the-k8s-folder)
7. [The intentional bug (and why it matters)](#7-the-intentional-bug-and-why-it-matters)
8. [Doing it yourself: step-by-step](#8-doing-it-yourself-step-by-step)
9. [Glossary of terms](#9-glossary-of-terms)
10. [Where to go next](#10-where-to-go-next)

---

## 1. What is this project, in plain English?

Imagine you built a tiny website. You want to run it on a cluster of computers
(a "Kubernetes cluster") so it's reliable and can scale. But when you deploy it,
**the website keeps crashing and restarting over and over**. Kubernetes calls
this state `CrashLoopBackOff`.

I built this project as a **practice lab**. I deliberately put a small mistake in
it that causes this crash, so you can learn the exact steps I use to find and fix
the problem. Think of it like a "broken car in a mechanic school" — I broke it on
purpose so you can learn to repair it.

The website itself is intentionally trivial: visit its home page and it replies
with the text `Hello from Kubernetes`. The *point* of the project isn't the
website — it's the **troubleshooting process** I want to show you.

---

## 2. The technologies used (explained simply)

### Python
A popular, beginner-friendly programming language. I use it to write the tiny
website.

### Flask
A lightweight Python "web framework." A web framework is a toolkit that makes it
easy to build websites and APIs. Flask lets me say, in just a few lines, "when
someone visits the `/` page, reply with this text."

### Docker (containers)
A **container** is like a sealed lunchbox that holds your application *and*
everything it needs to run (the correct Python version, Flask, your code, etc.).
This guarantees the app runs the same way on your laptop, a colleague's laptop,
or a server in the cloud. Docker is the tool that builds and runs these
lunchboxes. The recipe for building the lunchbox is called a **Dockerfile**, and
the built result is called an **image**.

### Kubernetes (often shortened to "K8s")
Kubernetes is an **orchestrator** — think of it as an air-traffic controller for
containers. You tell it "I want 2 copies of my app running at all times," and it
makes sure that happens. If a copy crashes, Kubernetes automatically restarts it.
(That auto-restart behavior is exactly what produces the `CrashLoopBackOff` I
study here.)

### kubectl
The command-line tool you use to *talk* to Kubernetes. You type `kubectl ...`
commands to deploy apps, check their status, and read their logs. Pronounced
"cube-control" or "cube-cuttle."

### YAML
A simple text format used to write configuration files. Kubernetes reads YAML
files (the ones in the `k8s/` folder) to know *what* you want it to run. YAML
cares about indentation (spaces), so alignment matters.

---

## 3. How all the files fit together

Here's the big picture, from your code all the way to a running website:

```mermaid
flowchart LR
    A[app.py<br/>your Python code] --> B[Dockerfile<br/>recipe]
    B --> C[Docker image<br/>the lunchbox]
    C --> D[Kubernetes<br/>runs the image]
    E[k8s/*.yaml<br/>instructions] --> D
    D --> F[Running website<br/>Hello from Kubernetes]
```

- **`app.py`** — the actual program (a Flask website).
- **`requirements.txt`** — the list of Python libraries the program needs.
- **`Dockerfile`** — instructions for packaging the program into a container image.
- **`k8s/*.yaml`** — instructions telling Kubernetes how to run the image.
- **`docs/`** — the written guides (including this one).
- **`README.md`** — the main entry point with quick instructions.

---

## 4. Walkthrough: the application code (`app.py`)

The whole program lives in [`../app.py`](../app.py). Let me walk you through the
important parts.

```python
from flask import Flask
app = Flask(__name__)   # create the web application
```

This creates a Flask web app. `app` is the object I attach pages to.

```python
@app.route("/")
def index():
    return "Hello from Kubernetes"
```

This says: **when someone visits the home page (`/`), reply with the text
`Hello from Kubernetes`.** The `@app.route("/")` line is a "decorator" — it
connects the URL `/` to the function below it.

```python
def get_port():
    raw_port = os.environ.get("APP_PORT")  # read a setting from the environment
    return int(raw_port)                    # convert that setting to a number
```

This is the important part for the lab. The app needs to know **which network
port** to listen on. Instead of hard-coding it, I made the app read it from an
**environment variable** called `APP_PORT`.

> **What is an environment variable?** It's a named setting passed into a program
> from the outside — like handing someone a sticky note that says
> `APP_PORT = 5000`. It lets you change behavior without editing the code.

If `APP_PORT` is missing, `os.environ.get("APP_PORT")` returns `None` (Python's
word for "nothing"), and `int(None)` **crashes** the program. Remember this — it's
the heart of the bug.

---

## 5. Walkthrough: packaging with Docker (`Dockerfile`)

The [`../Dockerfile`](../Dockerfile) is the recipe for building the container
image. Reading it top to bottom:

```dockerfile
FROM python:3.12-slim
```
Start from a small, official image that already has Python 3.12 installed.

```dockerfile
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
```
Set a working folder, copy in the dependency list, and install Flask.

```dockerfile
COPY app.py .
```
Copy my program into the image.

```dockerfile
USER appuser
CMD ["python", "app.py"]
```
Switch to a non-administrator user (safer), then define the command that runs
when the container starts: `python app.py`.

To build the image you run (from the project folder):

```bash
docker build -t hello-flask:latest .
```

`-t hello-flask:latest` gives the image a name/tag so you can refer to it later.

---

## 6. Walkthrough: running on Kubernetes (the `k8s/` folder)

Kubernetes needs three YAML files here. Think of them as three instructions.

### `namespace.yaml` — a labeled drawer
A **namespace** is just a way to group related things so they don't get mixed up
with everything else in the cluster. Mine is called `crashloop-demo`.

### `deployment.yaml` — "run my app, and keep it running"
A **Deployment** tells Kubernetes: "Run this image, keep 2 copies alive, and
restart them if they die." Each running copy is called a **Pod** (a pod is the
smallest unit Kubernetes runs — usually one container).

This file also passes settings into the container, including the environment
variable. **This is where I planted the intentional bug** (see the next
section).

### `service.yaml` — a stable address
Pods can come and go (and get new internal addresses each time). A **Service**
gives them one stable address so other things can reliably reach your app. Mine
forwards traffic to the pods on port 5000.

You apply all of these with:

```bash
kubectl apply -f k8s/
```

`apply` means "make the cluster match what's written in these files."

---

## 7. The intentional bug (and why it matters)

Here is the mismatch I introduced that breaks everything:

- **The app** (in `app.py`) reads a setting named **`APP_PORT`**.
- **The Deployment** (in `k8s/deployment.yaml`) provides a setting named
  **`APPLICATION_PORT`** — a different name!

```mermaid
flowchart LR
    D[Deployment sets<br/>APPLICATION_PORT=5000] -. name mismatch .-> A[App looks for<br/>APP_PORT]
    A --> X[APP_PORT is missing → None]
    X --> C[int None → crash]
    C --> R[Kubernetes restarts it]
    R --> C
    R --> L[CrashLoopBackOff]
```

Because the names don't match, the app never finds `APP_PORT`, so it crashes the
instant it starts. Kubernetes restarts it, it crashes again, and after a few
tries Kubernetes reports `CrashLoopBackOff`.

**Why does this matter?** This is one of the most common real-world Kubernetes
failures I've run into. A single typo in a configuration file — a name that
doesn't match what the code expects — takes an entire application offline.
Learning to trace this quickly is a core skill for anyone operating Kubernetes.

**The fix** is simply to rename `APPLICATION_PORT` to `APP_PORT` in the
Deployment, then re-apply it.

---

## 8. Doing it yourself: step-by-step

You'll need a local Kubernetes cluster (like **minikube**, **kind**, or **Docker
Desktop's** built-in Kubernetes) and `kubectl` installed.

### Step 1 — Build the image
```bash
docker build -t hello-flask:latest .
```
> On minikube, first run `eval $(minikube docker-env)` so the cluster can see
> the image. On kind, run `kind load docker-image hello-flask:latest`.

### Step 2 — Deploy everything
```bash
kubectl apply -f k8s/
```

### Step 3 — Watch it fail (this is expected!)
```bash
kubectl get pods -n crashloop-demo
```
You'll see `STATUS: CrashLoopBackOff`. Good — the lab is working.

### Step 4 — Investigate
```bash
# See the events and exit code:
kubectl describe pod -n crashloop-demo -l app=hello-flask

# Read the crash message:
kubectl logs -n crashloop-demo -l app=hello-flask
```
The logs show a `TypeError` from `int(None)` — proof that `APP_PORT` was missing.

### Step 5 — Fix the bug
Open [`../k8s/deployment.yaml`](../k8s/deployment.yaml) and change:
```yaml
- name: APPLICATION_PORT
```
to:
```yaml
- name: APP_PORT
```

### Step 6 — Re-deploy and verify
```bash
kubectl apply -f k8s/deployment.yaml
kubectl get pods -n crashloop-demo
```
The pods should now show `STATUS: Running`.

### Step 7 — See the website work
```bash
kubectl port-forward -n crashloop-demo svc/hello-flask 8080:80
# In another terminal:
curl http://localhost:8080/
# -> Hello from Kubernetes
```

### Step 8 — Clean up
```bash
kubectl delete namespace crashloop-demo
```

Congratulations — you just reproduced and fixed a `CrashLoopBackOff`!

---

## 9. Glossary of terms

| Term                  | Plain-English meaning                                                        |
| --------------------- | --------------------------------------------------------------------------- |
| **Flask**             | A small Python toolkit for building websites/APIs.                          |
| **Container**         | A sealed package holding your app plus everything it needs to run.          |
| **Image**             | The built, saved version of a container (the "lunchbox" itself).            |
| **Dockerfile**        | The recipe used to build an image.                                          |
| **Kubernetes / K8s**  | System that runs and manages containers across machines.                   |
| **kubectl**           | The command-line tool to control Kubernetes.                               |
| **YAML**              | A text format (indentation-sensitive) for configuration files.             |
| **Namespace**         | A labeled group to keep related Kubernetes objects together.               |
| **Pod**               | The smallest runnable unit in Kubernetes (usually one container).          |
| **Deployment**        | Instructions to run and keep a set number of pod copies alive.             |
| **Service**          | A stable network address that routes traffic to your pods.                  |
| **Environment variable** | A named setting passed into a program from outside its code.            |
| **CrashLoopBackOff**  | A status meaning a container keeps crashing and being restarted.           |
| **Exit code**         | A number a program returns when it stops; `0` = success, non-zero = error. |

---

## 10. Where to go next

Once you're comfortable with this lab:

- Read [architecture.md](architecture.md) for the system design and diagrams.
- Read [troubleshooting.md](troubleshooting.md) for a deeper troubleshooting
  playbook (other causes of `CrashLoopBackOff`, exit codes, and more commands).
- Read [root-cause-analysis.md](root-cause-analysis.md) to see how I documented
  this incident (an "RCA").
- Try breaking the app in *other* ways (e.g. a wrong image name, or a failing
  health check) and practice diagnosing those too.

Learning resources:
- Flask: https://flask.palletsprojects.com/
- Docker: https://docs.docker.com/get-started/
- Kubernetes: https://kubernetes.io/docs/tutorials/
