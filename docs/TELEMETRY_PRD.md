# TELEMETRY PRD

A product requirements document (PRD) for this agent-based Grafana networking dashboard can be structured around a summary view that highlights cluster health, with drill-down by cluster → role → node → NIC → port. The agent should orchestrate dashboard creation and updates using Prometheus metrics from amdgpu-exporter, amdnic-exporter, node-exporter, and sonic-exporter.

***

## 1. Goal and Scope

- Provide a **single** Grafana dashboard (plus sub-dashboards) that summarizes network health for AI clusters, then allows drill-down to per-port detail.
- Cover both:
    - Host-side NICs (from amdnic-exporter, node-exporter, amdgpu-exporter).
    - Fabric-side ports and links (from sonic-exporter).
- Support current scale:
    - 72 NICs, 9 nodes, 10 switches.
- Design for future scale:
    - Up to ~25,000 GPUs or ~3,125 nodes (e.g., 8 GPUs/node), with many switches.
- The agent generates and maintains:
    - Grafana dashboards (via JSON model).
    - Templating and variables (cluster, role, node, switch, interface).
    - Panel queries and layout optimized for high cardinality.

***

## 2. Data Sources and Metrics

### 2.1 Exporters \& Prometheus Jobs

- amdgpu-exporter (GPU metrics per GPU and per node).
- amdnic-exporter (per-NIC and per-port statistics).
- node-exporter (CPU, memory, load, node-level net/FS).
- sonic-exporter (switch/port/link metrics).

The agent must assume Prometheus label conventions are configurable and accept a mapping for label names (e.g., `instance`, `job`, `node`, `hostname`, `ifname`, `asic_id`, `switch`, `role`, `cluster`).

### 2.2 Required Metrics

The agent must support, at minimum:

- Port/link state:
    - `up/down` status.
    - Administrative vs operational state.
- Link characteristics:
    - Link speed (e.g., 100G, 200G, 400G).
    - Duplex, auto-negotiation if available.
- Port statistics (per direction):
    - Bytes, packets, errors, drops, discards.
    - FEC error counters if exposed (corrected/uncorrected).
    - Pause/ECN metrics if available (PFC counters, WRED drops, ECN marks).
- Transceiver/optic telemetry:
    - Temperature.
    - Tx/Rx power if available.
    - Voltage and bias current if available.
- Node-level:
    - Node uptime, CPU load, memory usage.
    - Aggregate node network throughput.
- GPU context:
    - GPUs per node, GPU utilization and temperature per node for correlation.

If some metrics are not present, the agent should conditionally omit the related panels but keep the layout stable.

***

## 3. Dashboard Information Architecture

### 3.1 Top-Level Overview (Cluster Summary)

This page should answer “Is my AI fabric healthy right now?” in one glance:

- Time range default: last 15 minutes.
- Variables:
    - `cluster` (string; default = all).
    - `role` (e.g., `compute`, `storage`, `login`, `switch-role`).
    - `node` (filtered by cluster/role).
    - `switch` (filtered by cluster/role).
- Key summary elements:
    - Single-value panels (stat tiles):
        - Total ports.
        - Ports down (operational down, admin up).
        - Ports with error rate above threshold.
        - Ports with high FEC errors.
        - Ports with high transceiver temperature.
    - Heatmaps / tables:
        - Top N nodes by aggregate RX/TX throughput.
        - Top N switches by aggregate RX/TX throughput.
        - Top N ports by errors/drops.
    - Status map:
        - Matrix view (e.g., node vs NIC count, switch vs port health) for quick anomaly spotting.

The agent must allow thresholds to be parameterized (e.g., “high temp” = >75°C, “high error rate” = >1e-9 over last 5 minutes).

### 3.2 Node-Level Drill-Down

Dashboard: “Node Network Detail”.

- Variables:
    - `cluster`, `node`, `nic`, `ifname`.
- Panels:
    - Node basics:
        - CPU load, memory usage, uptime (from node-exporter).
        - GPU utilization summary (from amdgpu-exporter).
    - NIC overview:
        - For each NIC: link up/down, speed, errors, drops over time.
        - Table of NICs with per-port health indicators.
    - Per-port timeseries:
        - RX/TX bytes (rate).
        - RX/TX packets (rate).
        - Error/drops rate.
        - Link flaps (count of state transitions).
    - Transceiver panels:
        - Temperature vs time.
        - Optional power levels if exposed.

The agent should support templating so selecting a node auto-populates NIC and interfaces.

### 3.3 Switch-Level Drill-Down

Dashboard: “Switch Port Detail”.

- Variables:
    - `cluster`, `switch`, `role` (e.g., spine, leaf, TOR), `ifname`.
- Panels:
    - Switch summary:
        - Total ports, ports down, ports erroring.
        - Aggregate RX/TX across all ports.
    - Port table:
        - One row per port, columns:
            - Port name.
            - Link up/down.
            - Speed.
            - Error/drops rate.
            - FEC correction/uncorrected counts.
            - Transceiver temperature.
    - Port timeseries:
        - RX/TX rates.
        - Errors/drops.
        - FEC metrics.
        - Optic temperature.

The agent should generate per-port detail views (using Grafana repeat/templating) to avoid manually defining thousands of panels at scale.

### 3.4 Cluster-Wide Fabric View

Dashboard: “Fabric Health”.

- Focus on large-scale scenarios (25k GPUs / 3k+ nodes).
- Panels:
    - Histograms of:
        - Port utilization (% of line rate).
        - Transceiver temperature distribution.
        - Error/drops per port over last 5 min.
    - Aggregated metrics:
        - Total RX/TX per cluster/role.
        - Per-rack or per-pod aggregates (using labels).
    - Outlier detectors:
        - Panels listing ports with metrics above configurable z-score or threshold (implemented via recording rules).

The agent should rely on Prometheus recording rules (which the agent can propose/configure) to pre-aggregate by cluster, role, node, switch, and interface, reducing per-query overhead.

***

## 4. Agent Functional Requirements

### 4.1 Inputs to the Agent

- Prometheus/metrics configuration:
    - Endpoint URL(s).
    - Job names for:
        - amdgpu-exporter.
        - amdnic-exporter.
        - node-exporter.
        - sonic-exporter.
- Label mappings:
    - E.g., `cluster_label: "cluster"`, `node_label: "instance"`, `if_label: "ifname"`, `switch_label: "switch"`.
- Scale hints:
    - Approximate counts (nodes, switches, ports) so the agent can decide:
        - When to use repeated panels vs tables vs histograms.
- Alerting thresholds:
    - Error rate thresholds.
    - Temperature thresholds.
    - Utilization thresholds.


### 4.2 Core Behaviors

- Discovery:
    - Query Prometheus to infer:
        - Cluster(s) present.
        - Node list and roles.
        - Switch list and roles.
        - NIC and port inventory.
- Dashboard synthesis:
    - Generate Grafana JSON for:
        - Top-level overview.
        - Node Network Detail.
        - Switch Port Detail.
        - Fabric Health.
    - Apply consistent color and threshold schemes (e.g., green/yellow/red).
- Idempotent updates:
    - On repeated runs:
        - Update dashboards if metrics schema (labels, metric names) or cluster size changes.
        - Preserve user-added panels if possible (e.g., via extra row they can add).
- Scale-aware layout:
    - For small clusters (e.g., 9 nodes, 10 switches):
        - Allow more per-port timeseries visualizations.
    - For large clusters:
        - Emphasize aggregated views, histograms, tables.
        - Use Grafana “repeat” and template variables rather than hard-coded panels.


### 4.3 Non-Functional Requirements

- Performance:
    - Dashboards should load in <5 seconds for typical queries in a 3k-node cluster, assuming Prometheus has appropriate recording rules and retention.
- Reliability:
    - Degrade gracefully when some exporters are missing or down (e.g., hide GPU-related panels if amdgpu-exporter not present).
- Security:
    - No dashboard-wide secrets.
    - Assume Grafana’s usual auth; agent only deals with dashboard definitions.

***

## 5. Summary View UX Requirements

The “quick summary of results” must:

- Present a concise **health tile row**:
    - “Healthy ports”.
    - “Ports with issues”.
    - “Hot optics”.
    - “High-utilization ports”.
- Include a **click-through path**:
    - Clicking on a problem count opens:
        - Node Network Detail filtered to affected node(s), or
        - Switch Port Detail filtered to affected switch/port.
- Provide **multi-level filters**:
    - Filter by cluster, role, node/switch to make the 25k GPU scale manageable.
- Offer a **compact table**:
    - Top offenders (nodes/switches/ports) with health indicators color-coded.

***

## 6. Future Extensions (Nice-to-Haves)

- Correlation with AI workload:
    - Show per-job or per-queue labels if available (e.g., from scheduler exporter) to correlate heavy jobs with network hotspots.
- Latency / RDMA metrics:
    - Incorporate RDMA/IB counters (if you later add an exporter).
- Alert rule generation:
    - Agent could propose Prometheus alert rules matching the dashboard’s thresholds, keeping UI and alerts in sync.

This PRD should be implementable as a dashboard-generation agent that talks to Prometheus and Grafana’s HTTP APIs, and that is aware of your four exporters, providing an at-a-glance health view with deep drill-down suitable for both your current 9-node / 10-switch setup and future 3k+ node, 25k GPU fabrics.
