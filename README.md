# LocalAIOps-Qwen4-Harness2

Autonomous Local AIOps / SRE / DBA Engineer powered by:
- **Model**: `Qwen4-35B-A3B-Compact.strata` (`https://huggingface.co/strata-engine/Qwen4-35B-A3B-Strata`)
- **Inference Engine**: `Strata` (`0.2.35`, CUDA 12 engine `0.1.84`, Dual GPU `1=helper,0=main`: Quadro P5000 + RTX 2070 SUPER + Dual Xeon + RAM)
- **Self-Improvement & Harness Framework**: `google-research/harness2` (`c1..c8` tree, `Library`, `Propose-Probe-Compose`)
- **Runtime & Web UI**: Direct Python 3.12 tool-calling runtime (`runtime/`) + Vietnamese SSE Web UI (`web/`, port `18000`)
- **Operational Labs**: `lab-infra`, `lab-mssql`, `lab-pg` (`/data/operational-lab/`)
